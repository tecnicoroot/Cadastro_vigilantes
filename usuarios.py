"""Acesso a dados e regras de negócio da tabela USUARIOS_SISTEMA."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

import oracledb

from auth import PERFIS, gerar_hash, validar_senha, verificar_senha
from database import conectar
from vigilantes import ErroValidacao

_LOGIN_VALIDO = re.compile(r"^[a-z0-9._-]{3,50}$")


@dataclass
class Usuario:
    login: str
    nome: str
    perfil: str
    ativo: bool = True
    id: int | None = None
    bloqueado: bool = False
    ultimo_login: datetime | None = None
    data_criacao: datetime | None = None

    @property
    def situacao(self) -> str:
        if self.bloqueado:
            return "BLOQUEADO"
        return "ATIVO" if self.ativo else "INATIVO"


def _exigir_admin(logado) -> None:
    if not logado.pode_gerenciar_usuarios:
        raise PermissionError("Somente administradores podem gerenciar usuários.")


def listar(logado, filtro: str = "") -> list[Usuario]:
    _exigir_admin(logado)
    sql = """SELECT ID, USUARIO, NOME, PERFIL, ATIVO,
                    CASE WHEN BLOQUEADO_ATE > SYSDATE THEN 1 ELSE 0 END,
                    ULTIMO_LOGIN, DATA_CRIACAO
               FROM USUARIOS_SISTEMA"""
    params = {}
    filtro = (filtro or "").strip()
    if filtro:
        sql += " WHERE UPPER(USUARIO) LIKE :p_f OR UPPER(NOME) LIKE :p_f"
        params["p_f"] = f"%{filtro.upper()}%"
    sql += " ORDER BY USUARIO"

    with conectar() as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
            return [
                Usuario(id=int(r[0]), login=r[1], nome=r[2], perfil=r[3], ativo=(r[4] == "S"),
                        bloqueado=bool(r[5]), ultimo_login=r[6], data_criacao=r[7])
                for r in cur
            ]


def salvar(u: Usuario, senha: str | None, logado) -> int:
    """Cria (u.id None) ou altera um usuário. Na alteração, senha None mantém a atual."""
    _exigir_admin(logado)
    u.login = (u.login or "").strip().lower()
    u.nome = " ".join((u.nome or "").split())

    erros = []
    if not _LOGIN_VALIDO.match(u.login):
        erros.append("Login deve ter de 3 a 50 caracteres: letras minúsculas, números, "
                     "ponto, hífen ou sublinhado (sem espaços).")
    if not u.nome:
        erros.append("Nome é obrigatório.")
    elif len(u.nome) > 255:
        erros.append("Nome deve ter no máximo 255 caracteres.")
    if u.perfil not in PERFIS:
        erros.append("Selecione um perfil válido.")
    if u.id is None and not senha:
        erros.append("Informe a senha do novo usuário.")
    if senha:
        erros.extend(validar_senha(senha))
    if u.id is not None and u.id == logado.id and (u.perfil != "ADMIN" or not u.ativo):
        erros.append("Você não pode inativar a própria conta nem remover seu próprio "
                     "perfil de administrador.")

    with conectar() as con:
        with con.cursor() as cur:
            sql = "SELECT COUNT(*) FROM USUARIOS_SISTEMA WHERE USUARIO = :p_login"
            params = {"p_login": u.login}
            if u.id is not None:
                sql += " AND ID <> :p_id"
                params["p_id"] = u.id
            cur.execute(sql, params)
            if cur.fetchone()[0] > 0:
                erros.append("Já existe um usuário com este login.")
            if erros:
                raise ErroValidacao(erros)

            params = {"p_login": u.login, "p_nome": u.nome, "p_perfil": u.perfil,
                      "p_ativo": "S" if u.ativo else "N"}

            if u.id is None:
                id_var = cur.var(oracledb.DB_TYPE_NUMBER)
                cur.execute(
                    """INSERT INTO USUARIOS_SISTEMA (USUARIO, NOME, SENHA_HASH, PERFIL, ATIVO)
                       VALUES (:p_login, :p_nome, :p_hash, :p_perfil, :p_ativo)
                       RETURNING ID INTO :p_novo_id""",
                    {**params, "p_hash": gerar_hash(senha), "p_novo_id": id_var},
                )
                registro_id = int(id_var.getvalue()[0])
            else:
                campos = "USUARIO = :p_login, NOME = :p_nome, PERFIL = :p_perfil, ATIVO = :p_ativo"
                params["p_id"] = u.id
                if senha:  # trocar a senha também desbloqueia
                    campos += ", SENHA_HASH = :p_hash, TENTATIVAS_FALHAS = 0, BLOQUEADO_ATE = NULL"
                    params["p_hash"] = gerar_hash(senha)
                cur.execute(f"UPDATE USUARIOS_SISTEMA SET {campos} WHERE ID = :p_id", params)
                if cur.rowcount == 0:
                    raise ErroValidacao(["Usuário não encontrado. Ele pode ter sido excluído."])
                registro_id = u.id
        con.commit()
    return registro_id


def desbloquear(id_usuario: int, logado) -> None:
    _exigir_admin(logado)
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute(
                """UPDATE USUARIOS_SISTEMA
                      SET TENTATIVAS_FALHAS = 0, BLOQUEADO_ATE = NULL
                    WHERE ID = :p_id""",
                p_id=id_usuario,
            )
        con.commit()


def excluir(id_usuario: int, logado) -> None:
    _exigir_admin(logado)
    if id_usuario == logado.id:
        raise ErroValidacao(["Você não pode excluir a própria conta."])
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute("DELETE FROM USUARIOS_SISTEMA WHERE ID = :p_id", p_id=id_usuario)
        con.commit()


def alterar_propria_senha(logado, senha_atual: str, nova_senha: str) -> None:
    """Qualquer perfil pode trocar a própria senha, desde que informe a atual."""
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute(
                "SELECT SENHA_HASH FROM USUARIOS_SISTEMA WHERE ID = :p_id AND ATIVO = 'S'",
                p_id=logado.id,
            )
            linha = cur.fetchone()
            if linha is None or not verificar_senha(senha_atual, linha[0]):
                raise ErroValidacao(["Senha atual incorreta."])

            erros = validar_senha(nova_senha)
            if nova_senha == senha_atual:
                erros.append("A nova senha deve ser diferente da atual.")
            if erros:
                raise ErroValidacao(erros)

            cur.execute(
                "UPDATE USUARIOS_SISTEMA SET SENHA_HASH = :p_hash WHERE ID = :p_id",
                p_hash=gerar_hash(nova_senha), p_id=logado.id,
            )
        con.commit()