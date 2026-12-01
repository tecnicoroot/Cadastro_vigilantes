"""Autenticação: hash de senha (PBKDF2), login com bloqueio e criação de usuários."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from dataclasses import dataclass

from database import conectar

PERFIS = ("ADMIN", "OPERADOR", "CONSULTA")
MAX_TENTATIVAS = 5        # tentativas erradas antes de bloquear
MINUTOS_BLOQUEIO = 15     # tempo de bloqueio após exceder as tentativas
_ITERACOES = 600_000      # recomendação OWASP para PBKDF2-SHA256
TAMANHO_MINIMO_SENHA = 8
_MSG_INVALIDO = "Usuário ou senha inválidos."
_hash_ficticio = None


@dataclass(frozen=True)
class UsuarioLogado:
    id: int
    login: str
    nome: str
    perfil: str

    @property
    def pode_editar(self) -> bool:
        return self.perfil in ("ADMIN", "OPERADOR")

    @property
    def pode_excluir(self) -> bool:
        return self.perfil == "ADMIN"

    @property
    def pode_gerenciar_usuarios(self) -> bool:
        return self.perfil == "ADMIN"

    @property
    def pode_gerenciar_emails(self) -> bool:
        return self.perfil == "ADMIN"


@dataclass(frozen=True)
class ResultadoLogin:
    sucesso: bool
    mensagem: str = ""
    usuario: UsuarioLogado | None = None


def validar_senha(senha: str) -> list[str]:
    """Política de senha usada no app e no script criar_usuario.py."""
    erros = []
    if len(senha or "") < TAMANHO_MINIMO_SENHA:
        erros.append(f"A senha deve ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres.")
    if not re.search(r"[A-Za-z]", senha or "") or not re.search(r"\d", senha or ""):
        erros.append("A senha deve conter letras e números.")
    return erros


def gerar_hash(senha: str) -> str:
    sal = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, _ITERACOES)
    return "pbkdf2_sha256${}${}${}".format(
        _ITERACOES, base64.b64encode(sal).decode(), base64.b64encode(dk).decode()
    )


def verificar_senha(senha: str, armazenado: str) -> bool:
    try:
        algoritmo, iteracoes, sal_b64, hash_b64 = armazenado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        sal = base64.b64decode(sal_b64)
        esperado = base64.b64decode(hash_b64)
        iteracoes = int(iteracoes)
    except (ValueError, TypeError, AttributeError):
        return False
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, iteracoes)
    return hmac.compare_digest(dk, esperado)


def _verificacao_ficticia(senha: str) -> None:
    """Gasta o mesmo tempo de uma verificação real, para não revelar se o usuário existe."""
    global _hash_ficticio
    if _hash_ficticio is None:
        _hash_ficticio = gerar_hash("senha-ficticia")
    verificar_senha(senha, _hash_ficticio)


def autenticar(login: str, senha: str) -> ResultadoLogin:
    login = (login or "").strip().lower()
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute(
                """SELECT ID, USUARIO, NOME, SENHA_HASH, PERFIL, ATIVO, TENTATIVAS_FALHAS,
                          CASE WHEN BLOQUEADO_ATE > SYSDATE THEN 1 ELSE 0 END
                     FROM USUARIOS_SISTEMA
                    WHERE USUARIO = :p_login""",
                p_login=login,
            )
            linha = cur.fetchone()

            if linha is None:
                _verificacao_ficticia(senha)
                return ResultadoLogin(False, _MSG_INVALIDO)

            id_, login_db, nome, senha_hash, perfil, ativo, tentativas, bloqueado = linha

            if bloqueado:
                return ResultadoLogin(
                    False,
                    f"Acesso bloqueado temporariamente por excesso de tentativas. "
                    f"Tente novamente em até {MINUTOS_BLOQUEIO} minutos.",
                )

            if not verificar_senha(senha, senha_hash):
                tentativas = (tentativas or 0) + 1
                if tentativas >= MAX_TENTATIVAS:
                    cur.execute(
                        """UPDATE USUARIOS_SISTEMA
                              SET TENTATIVAS_FALHAS = 0,
                                  BLOQUEADO_ATE = SYSDATE + :p_min / 1440
                            WHERE ID = :p_id""",
                        p_min=MINUTOS_BLOQUEIO, p_id=id_,
                    )
                else:
                    cur.execute(
                        "UPDATE USUARIOS_SISTEMA SET TENTATIVAS_FALHAS = :p_t WHERE ID = :p_id",
                        p_t=tentativas, p_id=id_,
                    )
                con.commit()
                return ResultadoLogin(False, _MSG_INVALIDO)

            if ativo != "S":
                return ResultadoLogin(False, "Usuário inativo. Procure o administrador do sistema.")

            cur.execute(
                """UPDATE USUARIOS_SISTEMA
                      SET TENTATIVAS_FALHAS = 0, BLOQUEADO_ATE = NULL, ULTIMO_LOGIN = SYSDATE
                    WHERE ID = :p_id""",
                p_id=id_,
            )
        con.commit()

    return ResultadoLogin(True, usuario=UsuarioLogado(int(id_), login_db, nome, perfil))


def criar_usuario(login: str, nome: str, senha: str, perfil: str) -> None:
    if perfil not in PERFIS:
        raise ValueError(f"Perfil inválido. Use um destes: {', '.join(PERFIS)}")
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute(
                """INSERT INTO USUARIOS_SISTEMA (USUARIO, NOME, SENHA_HASH, PERFIL)
                   VALUES (:p_login, :p_nome, :p_hash, :p_perfil)""",
                p_login=login.strip().lower(), p_nome=nome.strip(),
                p_hash=gerar_hash(senha), p_perfil=perfil,
            )
        con.commit()