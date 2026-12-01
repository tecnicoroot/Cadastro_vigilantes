"""Funções auxiliares de validação e formatação."""
import re
from datetime import date, datetime


def somente_digitos(texto) -> str:
    return re.sub(r"\D", "", texto or "")


def validar_cpf(cpf) -> bool:
    cpf = somente_digitos(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for posicao in (9, 10):
        soma = sum(int(cpf[i]) * (posicao + 1 - i) for i in range(posicao))
        digito = (soma * 10) % 11 % 10
        if digito != int(cpf[posicao]):
            return False
    return True


def formatar_cpf(cpf) -> str:
    c = somente_digitos(cpf)
    return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else (cpf or "")


def parse_data(texto, campo: str):
    """Converte 'DD/MM/AAAA' (ou DDMMAAAA) em date. Vazio retorna None."""
    t = (texto or "").strip()
    if not t:
        return None
    for formato in ("%d/%m/%Y", "%d%m%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(t, formato).date()
        except ValueError:
            continue
    raise ValueError(f"{campo}: data inválida. Use o formato DD/MM/AAAA.")


def formatar_data(valor) -> str:
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%d/%m/%Y")
    return ""


def formatar_data_hora(valor) -> str:
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M")
    return formatar_data(valor)
