"""Tela de cadastro dos e-mails que recebem as mensagens do sistema."""
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
import oracledb

import emails
from componentes import (COR_TEXTO_SECUNDARIO, TabelaOrdenavel, ajustar_estado, botao_perigo,
                         botao_secundario, campo_somente_leitura, data_ordenavel,
                         fonte_secao, linha_formulario, texto_ordenavel, tornar_modal)
from utils import formatar_data_hora
from vigilantes import ErroValidacao

COLUNAS_TABELA = [
    ("id", "ID", 50, "center", False),
    ("email", "E-mail", 180, "w", True),
    ("responsavel", "Responsável", 140, "w", True),
    ("criacao", "Criado em", 135, "center", False),
]
CHAVES_ORDENACAO = {
    "id": lambda e: e.id,
    "email": lambda e: e.email.casefold(),
    "responsavel": lambda e: texto_ordenavel(e.responsavel),
    "criacao": lambda e: data_ordenavel(e.data_criacao),
}


def _valores_linha(e):
    return (e.id, e.email, e.responsavel, formatar_data_hora(e.data_criacao))


class JanelaEmails(ctk.CTkToplevel):
    def __init__(self, master, logado):
        super().__init__(master)
        self.logado = logado
        self.id_atual = None

        self.title("E-mails que recebem mensagens")
        self.geometry("1160x540")
        self.minsize(1080, 480)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._montar_formulario()
        self._montar_lista()
        self.limpar()
        self.carregar_lista()
        tornar_modal(self, foco=self.ent_email)

    # ---------- montagem ----------
    def _montar_formulario(self):
        form = ctk.CTkFrame(self, corner_radius=12)
        form.grid(row=0, column=0, sticky="ns", padx=(16, 8), pady=16)
        form.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(form, text="Dados do destinatário", font=fonte_secao()).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=18, pady=(16, 10))

        self.vars = {k: tk.StringVar() for k in ("id", "email", "responsavel", "criacao")}
        self.ent_email = ctk.CTkEntry(form, textvariable=self.vars["email"], width=260)
        ent_resp = ctk.CTkEntry(form, textvariable=self.vars["responsavel"], width=260)
        ent_resp.bind("<Return>", lambda e: self.salvar())

        campos = [
            ("ID", campo_somente_leitura(form, self.vars["id"], width=260)),
            ("E-mail *", self.ent_email),
            ("Responsável *", ent_resp),
            ("Data de criação", campo_somente_leitura(form, self.vars["criacao"], width=260)),
        ]
        for i, (rotulo, widget) in enumerate(campos, start=1):
            linha_formulario(form, i, rotulo, widget)

        proxima = len(campos) + 1
        ctk.CTkLabel(form, justify="left", anchor="w", text_color=COR_TEXTO_SECUNDARIO,
                     text=f"E-mail com até {emails.TAMANHO_MAX_EMAIL} caracteres.\n"
                          "É gravado sempre em letras minúsculas.").grid(
            row=proxima, column=0, columnspan=2, sticky="w", padx=18, pady=(8, 12))

        botoes = ctk.CTkFrame(form, fg_color="transparent")
        botoes.grid(row=proxima + 1, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 16))
        botoes.grid_columnconfigure((0, 1, 2), weight=1)
        botao_secundario(botoes, text="Novo", command=self.novo).grid(
            row=0, column=0, sticky="ew", padx=(0, 4))
        ctk.CTkButton(botoes, text="Salvar", command=self.salvar).grid(
            row=0, column=1, sticky="ew", padx=4)
        self.btn_excluir = botao_perigo(botoes, text="Excluir", command=self.excluir)
        self.btn_excluir.grid(row=0, column=2, sticky="ew", padx=(4, 0))

    def _montar_lista(self):
        area = ctk.CTkFrame(self, corner_radius=12)
        area.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(area, text="E-mails cadastrados", font=fonte_secao()).grid(
            row=0, column=0, sticky="w", padx=16, pady=(16, 10))

        busca = ctk.CTkFrame(area, fg_color="transparent")
        busca.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))
        busca.grid_columnconfigure(0, weight=1)
        self.ent_busca = ctk.CTkEntry(busca, placeholder_text="Buscar por e-mail ou responsável")
        self.ent_busca.grid(row=0, column=0, sticky="ew")
        self.ent_busca.bind("<Return>", lambda e: self.carregar_lista())
        ctk.CTkButton(busca, text="Buscar", width=90, command=self.carregar_lista).grid(
            row=0, column=1, padx=(8, 0))

        self.tabela = TabelaOrdenavel(area, COLUNAS_TABELA, CHAVES_ORDENACAO, _valores_linha,
                                      ordem_inicial="email", ao_selecionar=self._preencher)
        self.tabela.grid(row=2, column=0, sticky="nsew", padx=16)

        self.lbl_total = ctk.CTkLabel(area, text="", text_color=COR_TEXTO_SECUNDARIO)
        self.lbl_total.grid(row=3, column=0, sticky="e", padx=16, pady=(6, 12))

    # ---------- dados ----------
    def carregar_lista(self):
        try:
            registros = emails.listar(self.logado, self.ent_busca.get())
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        self.tabela.carregar(registros)
        self.lbl_total.configure(text=f"{len(registros)} e-mail(s)")

    def _preencher(self, e):
        self.id_atual = e.id
        self.vars["id"].set(e.id)
        self.vars["email"].set(e.email)
        self.vars["responsavel"].set(e.responsavel)
        self.vars["criacao"].set(formatar_data_hora(e.data_criacao))
        ajustar_estado(self.btn_excluir, True)

    def limpar(self):
        self.id_atual = None
        for var in self.vars.values():
            var.set("")
        ajustar_estado(self.btn_excluir, False)
        self.tabela.limpar_selecao()

    def novo(self):
        self.limpar()
        self.ent_email.focus_set()

    # ---------- ações ----------
    def salvar(self):
        registro = emails.EmailEnvio(
            id=self.id_atual,
            email=self.vars["email"].get(),
            responsavel=self.vars["responsavel"].get(),
        )
        novo = self.id_atual is None
        try:
            registro_id = emails.salvar(registro, self.logado)
        except ErroValidacao as e:
            messagebox.showwarning("Dados inválidos",
                                   "\n".join(f"• {m}" for m in e.erros), parent=self)
            return
        except oracledb.IntegrityError:
            messagebox.showerror("E-mail duplicado", "Este e-mail já está cadastrado.", parent=self)
            return
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return

        self.carregar_lista()
        if novo:
            # Após incluir, já deixa o formulário pronto para o próximo e-mail
            self.limpar()
            messagebox.showinfo("Sucesso", "E-mail cadastrado com sucesso.", parent=self)
            self.ent_email.focus_set()
        else:
            self.tabela.selecionar(registro_id)
            messagebox.showinfo("Sucesso", "E-mail atualizado com sucesso.", parent=self)

    def excluir(self):
        if self.id_atual is None:
            return
        email = self.vars["email"].get()
        if not messagebox.askyesno(
                "Confirmar exclusão",
                f"Remover '{email}' da lista de destinatários?\n\n"
                "Este endereço deixará de receber as mensagens.",
                icon="warning", parent=self):
            return
        try:
            emails.excluir(self.id_atual, self.logado)
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        self.limpar()
        self.carregar_lista()

    def _erro(self, erro):
        titulo = "Sem permissão" if isinstance(erro, PermissionError) else "Erro no banco de dados"
        messagebox.showerror(titulo, str(erro), parent=self)
