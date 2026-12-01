"""Acesso a dados e regras da tabela EMAIL_ENVIO (destinatários das mensagens)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

import oracledb

from database import conectar
from vigilantes import ErroValidacao

TAMANHO_MAX_EMAIL = 50  # mesmo tamanho da coluna EMAIL; ajuste se alterar a tabela
_EMAIL_VALIDO = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")


@dataclass
class EmailEnvio:
    email: str
    responsavel: str
    id: int | None = None
    data_criacao: datetime | None = None


def _exigir_permissao(logado) -> None:
    if not logado.pode_gerenciar_emails:
        raise PermissionError("Seu perfil não permite gerenciar os e-mails de envio.")


def listar(logado, filtro: str = "") -> list[EmailEnvio]:
    _exigir_permissao(logado)
    sql = "SELECT ID, EMAIL, RESPONSAVEL, DATA_CRIACAO FROM EMAIL_ENVIO"
    params = {}
    filtro = (filtro or "").strip()
    if filtro:
        sql += " WHERE UPPER(EMAIL) LIKE :p_f OR UPPER(RESPONSAVEL) LIKE :p_f"
        params["p_f"] = f"%{filtro.upper()}%"
    sql += " ORDER BY EMAIL"
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
            return [EmailEnvio(id=int(r[0]), email=r[1], responsavel=r[2], data_criacao=r[3])
                    for r in cur]


def listar_destinatarios() -> list[str]:
    """Lista simples de endereços, para usar no código que envia as mensagens."""
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute("SELECT EMAIL FROM EMAIL_ENVIO ORDER BY EMAIL")
            return [r[0] for r in cur]


def validar(e: EmailEnvio) -> list[str]:
    erros = []
    if not e.email:
        erros.append("E-mail é obrigatório.")
    elif len(e.email) > TAMANHO_MAX_EMAIL:
        erros.append(f"E-mail deve ter no máximo {TAMANHO_MAX_EMAIL} caracteres.")
    elif not _EMAIL_VALIDO.match(e.email) or ".." in e.email:
        erros.append("E-mail em formato inválido.")
    if not e.responsavel:
        erros.append("Responsável é obrigatório.")
    elif len(e.responsavel) > 255:
        erros.append("Responsável deve ter no máximo 255 caracteres.")
    return erros


def salvar(e: EmailEnvio, logado) -> int:
    """Insere (e.id None) ou atualiza. Retorna o ID."""
    _exigir_permissao(logado)
    e.email = (e.email or "").strip().lower()
    e.responsavel = " ".join((e.responsavel or "").split())
    erros = validar(e)

    with conectar() as con:
        with con.cursor() as cur:
            sql = "SELECT COUNT(*) FROM EMAIL_ENVIO WHERE LOWER(EMAIL) = :p_email"
            params = {"p_email": e.email}
            if e.id is not None:
                sql += " AND ID <> :p_id"
                params["p_id"] = e.id
            cur.execute(sql, params)
            if cur.fetchone()[0] > 0:
                erros.append("Este e-mail já está cadastrado.")
            if erros:
                raise ErroValidacao(erros)

            params = {"p_email": e.email, "p_resp": e.responsavel}
            if e.id is None:
                id_var = cur.var(oracledb.DB_TYPE_NUMBER)
                cur.execute(
                    """INSERT INTO EMAIL_ENVIO (EMAIL, RESPONSAVEL)
                       VALUES (:p_email, :p_resp)
                       RETURNING ID INTO :p_novo_id""",
                    {**params, "p_novo_id": id_var},
                )
                registro_id = int(id_var.getvalue()[0])
            else:
                cur.execute(
                    "UPDATE EMAIL_ENVIO SET EMAIL = :p_email, RESPONSAVEL = :p_resp WHERE ID = :p_id",
                    {**params, "p_id": e.id},
                )
                if cur.rowcount == 0:
                    raise ErroValidacao(["Registro não encontrado. Ele pode ter sido excluído."])
                registro_id = e.id
        con.commit()
    return registro_id


def excluir(id_email: int, logado) -> None:
    _exigir_permissao(logado)
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute("DELETE FROM EMAIL_ENVIO WHERE ID = :p_id", p_id=id_email)
        con.commit()