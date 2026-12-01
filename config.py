"""Leitura das configurações de conexão (variáveis de ambiente ou arquivo .env)."""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv é opcional
    pass


def _obrigatoria(nome: str) -> str:
    valor = os.getenv(nome)
    if not valor:
        raise RuntimeError(
            f"A variável de configuração {nome} não foi definida. "
            "Crie o arquivo .env a partir do .env.exemplo."
        )
    return valor


def obter_config() -> dict:
    return {
        "user": _obrigatoria("ORACLE_USER"),
        "password": _obrigatoria("ORACLE_PASSWORD"),
        "dsn": _obrigatoria("ORACLE_DSN"),
        "schema": os.getenv("ORACLE_SCHEMA") or None,
        "client_lib": os.getenv("ORACLE_CLIENT_LIB") or None,
    }
