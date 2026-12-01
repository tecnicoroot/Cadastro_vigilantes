"""Acesso a dados e regras de negócio da tabela CADASTRO_VIGILANTES."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import oracledb

from database import conectar
from utils import somente_digitos, validar_cpf

# Ajuste estas listas para os valores que você já usa na tabela
STATUS_VALIDOS = ("ATIVO", "INATIVO", "AFASTADO", "FERIAS", "DESLIGADO")
SEXOS_VALIDOS = ("MASCULINO", "FEMININO", "OUTRO")
IDADE_MINIMA = 21  # idade mínima para exercer a profissão (Lei 7.102/83, art. 16)

_COLUNAS = ("ID, NOME_COMPLETO, DATA_NASCIMENTO, CPF, SEXO, CODIGO_VIGILANTE, "
            "DATA_CADASTRO, DATA_ADMISSAO, DATA_DESLIGAMENTO, STATUS")


class ErroValidacao(Exception):
    def __init__(self, erros):
        super().__init__("\n".join(erros))
        self.erros = list(erros)


@dataclass
class Vigilante:
    nome_completo: str
    cpf: str
    codigo_vigilante: str
    status: str
    data_nascimento: date | None = None
    sexo: str | None = None
    data_admissao: date | None = None
    data_desligamento: date | None = None
    id: int | None = None
    data_cadastro: datetime | None = None


def _como_date(valor):
    return valor.date() if isinstance(valor, datetime) else valor


def _da_linha(r) -> Vigilante:
    return Vigilante(
        id=int(r[0]), nome_completo=r[1], data_nascimento=_como_date(r[2]), cpf=r[3],
        sexo=r[4], codigo_vigilante=r[5], data_cadastro=r[6],
        data_admissao=_como_date(r[7]), data_desligamento=_como_date(r[8]), status=r[9],
    )


def listar(filtro: str = "", status: str | None = None, limite: int = 500) -> list[Vigilante]:
    condicoes, params = [], {}
    filtro = (filtro or "").strip()
    if filtro:
        partes = ["UPPER(NOME_COMPLETO) LIKE :p_texto", "UPPER(CODIGO_VIGILANTE) LIKE :p_texto"]
        params["p_texto"] = f"%{filtro.upper()}%"
        digitos = somente_digitos(filtro)
        if digitos:
            partes.append("CPF LIKE :p_cpf")
            params["p_cpf"] = f"%{digitos}%"
        condicoes.append("(" + " OR ".join(partes) + ")")
    if status:
        condicoes.append("STATUS = :p_status")
        params["p_status"] = status

    where = (" WHERE " + " AND ".join(condicoes)) if condicoes else ""
    sql = (f"SELECT {_COLUNAS} FROM CADASTRO_VIGILANTES{where} "
           f"ORDER BY NOME_COMPLETO FETCH FIRST {int(limite)} ROWS ONLY")

    with conectar() as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
            return [_da_linha(r) for r in cur]


def _idade(nascimento: date, referencia: date) -> int:
    return referencia.year - nascimento.year - (
        (referencia.month, referencia.day) < (nascimento.month, nascimento.day)
    )


def validar(v: Vigilante) -> list[str]:
    erros = []
    hoje = date.today()

    if not v.nome_completo:
        erros.append("Nome completo é obrigatório.")
    elif len(v.nome_completo) > 255:
        erros.append("Nome completo deve ter no máximo 255 caracteres.")

    if not validar_cpf(v.cpf):
        erros.append("CPF inválido.")

    if not v.codigo_vigilante:
        erros.append("Código do vigilante é obrigatório.")
    elif len(v.codigo_vigilante) > 50:
        erros.append("Código do vigilante deve ter no máximo 50 caracteres.")

    if v.status not in STATUS_VALIDOS:
        erros.append("Selecione um status válido.")
    if v.sexo and v.sexo not in SEXOS_VALIDOS:
        erros.append("Sexo inválido.")

    if v.data_nascimento:
        if v.data_nascimento > hoje:
            erros.append("Data de nascimento não pode ser futura.")
        elif _idade(v.data_nascimento, hoje) < IDADE_MINIMA:
            erros.append(f"O vigilante deve ter no mínimo {IDADE_MINIMA} anos.")

    if v.data_admissao and v.data_nascimento and v.data_admissao <= v.data_nascimento:
        erros.append("Data de admissão deve ser posterior à data de nascimento.")

    if v.data_desligamento:
        if not v.data_admissao:
            erros.append("Informe a data de admissão antes da data de desligamento.")
        elif v.data_desligamento < v.data_admissao:
            erros.append("Data de desligamento não pode ser anterior à admissão.")

    if v.status == "DESLIGADO" and not v.data_desligamento:
        erros.append("Informe a data de desligamento para o status DESLIGADO.")

    return erros


def _existe(cur, coluna: str, valor: str, ignorar_id: int | None) -> bool:
    if coluna not in ("CPF", "CODIGO_VIGILANTE"):
        raise ValueError("Coluna não permitida")
    sql = f"SELECT COUNT(*) FROM CADASTRO_VIGILANTES WHERE {coluna} = :p_valor"
    params = {"p_valor": valor}
    if ignorar_id is not None:
        sql += " AND ID <> :p_id"
        params["p_id"] = ignorar_id
    cur.execute(sql, params)
    return cur.fetchone()[0] > 0


def salvar(v: Vigilante, usuario) -> int:
    """Insere (se v.id for None) ou atualiza. Retorna o ID do registro."""
    if not usuario.pode_editar:
        raise PermissionError("Seu perfil não permite cadastrar ou alterar vigilantes.")

    v.nome_completo = " ".join((v.nome_completo or "").split())
    v.cpf = somente_digitos(v.cpf)
    v.codigo_vigilante = (v.codigo_vigilante or "").strip()
    v.sexo = v.sexo or None

    erros = validar(v)

    with conectar() as con:
        with con.cursor() as cur:
            if validar_cpf(v.cpf) and _existe(cur, "CPF", v.cpf, v.id):
                erros.append("Já existe um vigilante cadastrado com este CPF.")
            if v.codigo_vigilante and _existe(cur, "CODIGO_VIGILANTE", v.codigo_vigilante, v.id):
                erros.append("Já existe um vigilante com este código.")
            if erros:
                raise ErroValidacao(erros)

            params = {
                "p_nome": v.nome_completo, "p_nasc": v.data_nascimento, "p_cpf": v.cpf,
                "p_sexo": v.sexo, "p_codigo": v.codigo_vigilante, "p_adm": v.data_admissao,
                "p_desl": v.data_desligamento, "p_status": v.status,
            }

            if v.id is None:
                id_var = cur.var(oracledb.DB_TYPE_NUMBER)
                cur.execute(
                    """INSERT INTO CADASTRO_VIGILANTES
                         (NOME_COMPLETO, DATA_NASCIMENTO, CPF, SEXO, CODIGO_VIGILANTE,
                          DATA_CADASTRO, DATA_ADMISSAO, DATA_DESLIGAMENTO, STATUS)
                       VALUES (:p_nome, :p_nasc, :p_cpf, :p_sexo, :p_codigo,
                               SYSDATE, :p_adm, :p_desl, :p_status)
                       RETURNING ID INTO :p_novo_id""",
                    {**params, "p_novo_id": id_var},
                )
                registro_id = int(id_var.getvalue()[0])
            else:
                cur.execute(
                    """UPDATE CADASTRO_VIGILANTES
                          SET NOME_COMPLETO = :p_nome, DATA_NASCIMENTO = :p_nasc, CPF = :p_cpf,
                              SEXO = :p_sexo, CODIGO_VIGILANTE = :p_codigo,
                              DATA_ADMISSAO = :p_adm, DATA_DESLIGAMENTO = :p_desl,
                              STATUS = :p_status
                        WHERE ID = :p_id""",
                    {**params, "p_id": v.id},
                )
                if cur.rowcount == 0:
                    raise ErroValidacao(["Registro não encontrado. Ele pode ter sido excluído por outro usuário."])
                registro_id = v.id
        con.commit()
    return registro_id


def excluir(id_vigilante: int, usuario) -> None:
    if not usuario.pode_excluir:
        raise PermissionError("Somente administradores podem excluir vigilantes.")
    with conectar() as con:
        with con.cursor() as cur:
            cur.execute("DELETE FROM CADASTRO_VIGILANTES WHERE ID = :p_id", p_id=id_vigilante)
        con.commit()
