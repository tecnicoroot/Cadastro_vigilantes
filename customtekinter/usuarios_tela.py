"""Telas de gerenciamento de usuários (somente ADMIN) e de troca da própria senha."""
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
import oracledb

import usuarios
from auth import PERFIS
from componentes import (COR_TEXTO_SECUNDARIO, TabelaOrdenavel, ajustar_estado, botao_perigo,
                         botao_secundario, campo_somente_leitura, data_ordenavel,
                         fonte_secao, linha_formulario, texto_ordenavel, tornar_modal)
from utils import formatar_data_hora
from vigilantes import ErroValidacao

COLUNAS_TABELA = [
    ("id", "ID", 45, "center", False),
    ("login", "Login", 100, "w", False),
    ("nome", "Nome", 130, "w", True),
    ("perfil", "Perfil", 100, "center", False),
    ("situacao", "Situação", 110, "center", False),
    ("ultimo", "Último login", 135, "center", False),
]
CHAVES_ORDENACAO = {
    "id": lambda u: u.id,
    "login": lambda u: u.login,
    "nome": lambda u: texto_ordenavel(u.nome),
    "perfil": lambda u: u.perfil,
    "situacao": lambda u: u.situacao,
    "ultimo": lambda u: data_ordenavel(u.ultimo_login),
}


def _valores_linha(u):
    return (u.id, u.login, u.nome, u.perfil, u.situacao,
            formatar_data_hora(u.ultimo_login) or "nunca")


# ---------------------------------------------------------------------------
# Gerenciamento de usuários
# ---------------------------------------------------------------------------
class JanelaUsuarios(ctk.CTkToplevel):
    def __init__(self, master, logado):
        super().__init__(master)
        self.logado = logado
        self.id_atual = None

        self.title("Usuários do sistema")
        self.geometry("1260x640")
        self.minsize(1150, 580)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._montar_formulario()
        self._montar_lista()
        self.limpar()
        self.carregar_lista()
        tornar_modal(self, foco=self.ent_login)

    # ---------- montagem ----------
    def _montar_formulario(self):
        form = ctk.CTkFrame(self, corner_radius=12)
        form.grid(row=0, column=0, sticky="ns", padx=(16, 8), pady=16)
        form.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(form, text="Dados do usuário", font=fonte_secao()).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=18, pady=(16, 10))

        self.vars = {k: tk.StringVar() for k in (
            "id", "login", "nome", "perfil", "senha", "confirmacao", "situacao", "ultimo_login")}
        self.var_ativo = tk.BooleanVar(value=True)

        self.ent_login = ctk.CTkEntry(form, textvariable=self.vars["login"], width=260)
        self.opt_perfil = ctk.CTkOptionMenu(form, variable=self.vars["perfil"],
                                            values=list(PERFIS), width=260)
        self.chk_ativo = ctk.CTkCheckBox(form, text="Pode acessar o sistema",
                                         variable=self.var_ativo, onvalue=True, offvalue=False)
        campos = [
            ("ID", campo_somente_leitura(form, self.vars["id"], width=260)),
            ("Login *", self.ent_login),
            ("Nome *", ctk.CTkEntry(form, textvariable=self.vars["nome"], width=260)),
            ("Perfil *", self.opt_perfil),
            ("Ativo", self.chk_ativo),
            ("Senha", ctk.CTkEntry(form, textvariable=self.vars["senha"], width=260, show="•")),
            ("Confirmar senha",
             ctk.CTkEntry(form, textvariable=self.vars["confirmacao"], width=260, show="•")),
            ("Situação", campo_somente_leitura(form, self.vars["situacao"], width=260)),
            ("Último login", campo_somente_leitura(form, self.vars["ultimo_login"], width=260)),
        ]
        for i, (rotulo, widget) in enumerate(campos, start=1):
            linha_formulario(form, i, rotulo, widget)

        proxima = len(campos) + 1
        ctk.CTkLabel(
            form, justify="left", anchor="w", text_color=COR_TEXTO_SECUNDARIO,
            text=("ADMIN: acesso total e gestão de usuários\n"
                  "OPERADOR: cadastra e altera vigilantes\n"
                  "CONSULTA: somente leitura\n\n"
                  "Senha: mín. 8 caracteres, com letras e números.\n"
                  "Ao editar, deixe a senha em branco para manter a atual."),
        ).grid(row=proxima, column=0, columnspan=2, sticky="w", padx=18, pady=(8, 12))

        botoes = ctk.CTkFrame(form, fg_color="transparent")
        botoes.grid(row=proxima + 1, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 16))
        botoes.grid_columnconfigure((0, 1), weight=1)
        botao_secundario(botoes, text="Novo", command=self.novo).grid(
            row=0, column=0, sticky="ew", padx=(0, 4), pady=4)
        ctk.CTkButton(botoes, text="Salvar", command=self.salvar).grid(
            row=0, column=1, sticky="ew", padx=(4, 0), pady=4)
        self.btn_desbloquear = botao_secundario(botoes, text="Desbloquear",
                                                command=self.desbloquear)
        self.btn_desbloquear.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=4)
        self.btn_excluir = botao_perigo(botoes, text="Excluir", command=self.excluir)
        self.btn_excluir.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=4)

    def _montar_lista(self):
        area = ctk.CTkFrame(self, corner_radius=12)
        area.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(area, text="Usuários cadastrados", font=fonte_secao()).grid(
            row=0, column=0, sticky="w", padx=16, pady=(16, 10))

        busca = ctk.CTkFrame(area, fg_color="transparent")
        busca.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))
        busca.grid_columnconfigure(0, weight=1)
        self.ent_busca = ctk.CTkEntry(busca, placeholder_text="Buscar por login ou nome")
        self.ent_busca.grid(row=0, column=0, sticky="ew")
        self.ent_busca.bind("<Return>", lambda e: self.carregar_lista())
        ctk.CTkButton(busca, text="Buscar", width=90, command=self.carregar_lista).grid(
            row=0, column=1, padx=(8, 0))

        self.tabela = TabelaOrdenavel(area, COLUNAS_TABELA, CHAVES_ORDENACAO, _valores_linha,
                                      ordem_inicial="login", ao_selecionar=self._preencher)
        self.tabela.grid(row=2, column=0, sticky="nsew", padx=16)

        self.lbl_total = ctk.CTkLabel(area, text="", text_color=COR_TEXTO_SECUNDARIO)
        self.lbl_total.grid(row=3, column=0, sticky="e", padx=16, pady=(6, 12))

    # ---------- dados ----------
    def carregar_lista(self):
        try:
            registros = usuarios.listar(self.logado, self.ent_busca.get())
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        self.tabela.carregar(registros)
        self.lbl_total.configure(text=f"{len(registros)} usuário(s)")

    def _preencher(self, u):
        self.id_atual = u.id
        self.vars["id"].set(u.id)
        self.vars["login"].set(u.login)
        self.vars["nome"].set(u.nome)
        self.vars["perfil"].set(u.perfil)
        self.var_ativo.set(u.ativo)
        self.vars["senha"].set("")
        self.vars["confirmacao"].set("")
        self.vars["situacao"].set(u.situacao)
        self.vars["ultimo_login"].set(formatar_data_hora(u.ultimo_login) or "nunca")

        # O administrador logado não pode rebaixar, inativar nem excluir a si mesmo
        proprio = u.id == self.logado.id
        for w in (self.opt_perfil, self.chk_ativo, self.btn_excluir):
            ajustar_estado(w, not proprio)
        ajustar_estado(self.btn_desbloquear, u.bloqueado)

    def limpar(self):
        self.id_atual = None
        for var in self.vars.values():
            var.set("")
        self.vars["perfil"].set("CONSULTA")  # menor privilégio por padrão
        self.var_ativo.set(True)
        ajustar_estado(self.opt_perfil, True)
        ajustar_estado(self.chk_ativo, True)
        ajustar_estado(self.btn_excluir, False)
        ajustar_estado(self.btn_desbloquear, False)
        self.tabela.limpar_selecao()

    def novo(self):
        self.limpar()
        self.ent_login.focus_set()

    # ---------- ações ----------
    def salvar(self):
        senha = self.vars["senha"].get()
        if senha != self.vars["confirmacao"].get():
            messagebox.showwarning("Senha", "A senha e a confirmação não conferem.", parent=self)
            return
        u = usuarios.Usuario(
            id=self.id_atual,
            login=self.vars["login"].get(),
            nome=self.vars["nome"].get(),
            perfil=self.vars["perfil"].get(),
            ativo=self.var_ativo.get(),
        )
        novo = self.id_atual is None
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            registro_id = usuarios.salvar(u, senha or None, self.logado)
        except ErroValidacao as e:
            messagebox.showwarning("Dados inválidos",
                                   "\n".join(f"• {m}" for m in e.erros), parent=self)
            return
        except oracledb.IntegrityError:
            messagebox.showerror("Login duplicado", "Já existe um usuário com este login.",
                                 parent=self)
            return
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        finally:
            self.configure(cursor="")

        messagebox.showinfo("Sucesso",
                            f"Usuário {'criado' if novo else 'atualizado'} com sucesso.",
                            parent=self)
        self.carregar_lista()
        if not self.tabela.selecionar(registro_id):
            self.limpar()

    def desbloquear(self):
        if self.id_atual is None:
            return
        registro_id = self.id_atual
        try:
            usuarios.desbloquear(registro_id, self.logado)
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        messagebox.showinfo("Desbloqueado", "O usuário já pode tentar entrar novamente.",
                            parent=self)
        self.carregar_lista()
        self.tabela.selecionar(registro_id)

    def excluir(self):
        if self.id_atual is None:
            return
        login = self.vars["login"].get()
        if not messagebox.askyesno(
                "Confirmar exclusão",
                f"Excluir definitivamente o usuário '{login}'?\n\n"
                "Dica: desmarcar \"Ativo\" bloqueia o acesso e mantém o registro.",
                icon="warning", parent=self):
            return
        try:
            usuarios.excluir(self.id_atual, self.logado)
        except ErroValidacao as e:
            messagebox.showwarning("Não permitido", "\n".join(e.erros), parent=self)
            return
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        self.limpar()
        self.carregar_lista()

    def _erro(self, erro):
        titulo = "Sem permissão" if isinstance(erro, PermissionError) else "Erro no banco de dados"
        messagebox.showerror(titulo, str(erro), parent=self)


# ---------------------------------------------------------------------------
# Troca da própria senha (qualquer perfil)
# ---------------------------------------------------------------------------
class DialogoAlterarSenha(ctk.CTkToplevel):
    def __init__(self, master, logado):
        super().__init__(master)
        self.logado = logado
        self.title("Alterar minha senha")
        self.resizable(False, False)

        quadro = ctk.CTkFrame(self, fg_color="transparent")
        quadro.pack(fill="both", expand=True, padx=28, pady=24)
        ctk.CTkLabel(quadro, text="Alterar minha senha", font=fonte_secao()).pack(
            anchor="w", pady=(0, 14))

        self.entradas = {}
        for chave, texto in [("atual", "Senha atual"), ("nova", "Nova senha"),
                             ("confirmacao", "Confirmar nova senha")]:
            entrada = ctk.CTkEntry(quadro, width=300, height=38, placeholder_text=texto, show="•")
            entrada.pack(pady=(0, 10))
            self.entradas[chave] = entrada
        ctk.CTkLabel(quadro, text="Mínimo 8 caracteres, com letras e números.",
                     text_color=COR_TEXTO_SECUNDARIO).pack(anchor="w", pady=(0, 16))

        botoes = ctk.CTkFrame(quadro, fg_color="transparent")
        botoes.pack(fill="x")
        ctk.CTkButton(botoes, text="Salvar", width=110, command=self.salvar).pack(side="right")
        botao_secundario(botoes, text="Cancelar", width=110, command=self.destroy).pack(
            side="right", padx=(0, 8))
        self.entradas["confirmacao"].bind("<Return>", lambda e: self.salvar())

        tornar_modal(self, foco=self.entradas["atual"])

    def salvar(self):
        atual = self.entradas["atual"].get()
        nova = self.entradas["nova"].get()
        if not atual or not nova:
            messagebox.showwarning("Senha", "Preencha a senha atual e a nova senha.", parent=self)
            return
        if nova != self.entradas["confirmacao"].get():
            messagebox.showwarning("Senha", "A nova senha e a confirmação não conferem.",
                                   parent=self)
            return
        try:
            usuarios.alterar_propria_senha(self.logado, atual, nova)
        except ErroValidacao as e:
            messagebox.showwarning("Senha", "\n".join(e.erros), parent=self)
            return
        except oracledb.Error as e:
            messagebox.showerror("Erro no banco de dados", str(e), parent=self)
            return
        messagebox.showinfo("Senha alterada", "Sua senha foi alterada com sucesso.", parent=self)
        self.destroy()
