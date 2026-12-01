"""Cria usuários de acesso ao sistema (rode no terminal: python criar_usuario.py)."""
import getpass
import sys

import oracledb

from auth import PERFIS, criar_usuario, validar_senha
from database import fechar_pool


def main():
    print("=== Criação de usuário do sistema ===")
    login = input("Login: ").strip().lower()
    nome = input("Nome completo: ").strip()
    perfil = input(f"Perfil {'/'.join(PERFIS)} [ADMIN]: ").strip().upper() or "ADMIN"

    if not login or not nome:
        sys.exit("Login e nome são obrigatórios.")
    if perfil not in PERFIS:
        sys.exit("Perfil inválido.")

    senha = getpass.getpass("Senha (mínimo 8 caracteres, letras e números): ")
    erros = validar_senha(senha)
    if erros:
        sys.exit("\n".join(erros))
    if senha != getpass.getpass("Confirme a senha: "):
        sys.exit("As senhas não conferem.")

    try:
        criar_usuario(login, nome, senha, perfil)
    except oracledb.IntegrityError:
        sys.exit(f"Já existe um usuário com o login '{login}'.")
    finally:
        fechar_pool()
    print(f"Usuário '{login}' criado com perfil {perfil}.")


if __name__ == "__main__":
    main()