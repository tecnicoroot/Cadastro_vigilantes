"""Pool de conexões com o Oracle."""
import oracledb

from config import obter_config

_pool = None


def _obter_pool():
    global _pool
    if _pool is None:
        cfg = obter_config()
        if cfg["client_lib"]:
            oracledb.init_oracle_client(lib_dir=cfg["client_lib"])

        def _iniciar_sessao(conexao, _tag):
            if cfg["schema"]:
                conexao.current_schema = cfg["schema"]

        _pool = oracledb.create_pool(
            user=cfg["user"],
            password=cfg["password"],
            dsn=cfg["dsn"],
            min=1,
            max=4,
            increment=1,
            session_callback=_iniciar_sessao,
        )
    return _pool


def conectar():
    """Retorna uma conexão do pool. Use com 'with conectar() as con:'."""
    return _obter_pool().acquire()


def fechar_pool():
    global _pool
    if _pool is not None:
        try:
            _pool.close(force=True)
        finally:
            _pool = None
