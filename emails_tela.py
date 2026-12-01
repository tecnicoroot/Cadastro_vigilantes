"""Tela de cadastro dos e-mails que recebem as mensagens do sistema."""
import tkinter as tk
import unicodedata
from datetime import datetime
from tkinter import messagebox, ttk

import oracledb

import emails
from utils import formatar_data_hora
from vigilantes import ErroValidacao


def _texto_ordenavel(texto):
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return sem_acento.casefold()


CHAVES_ORDENACAO = {
    "id": lambda e: e.id,
    "email": lambda e: e.email.casefold(),
    "responsavel": lambda e: _texto_ordenavel(e.responsavel),
    "criacao": lambda e: e.data_criacao or datetime.min,
}


class JanelaEmails(tk.Toplevel):
    def __init__(self, master, logado):
        super().__init__(master)
        self.logado = logado
        self.id_atual = None
        self._cache = {}
        self._titulos = {}
        self._ordem = ("email", False)

        self.title("E-mails que recebem mensagens")
        self.geometry("980x480")
        self.minsize(860, 420)
        self.transient(master.winfo_toplevel())

        corpo = ttk.Frame(self, padding=10)
        corpo.pack(fill="both", expand=True)
        self._montar_formulario(corpo)
        self._montar_lista(corpo)

        self.limpar()
        self.carregar_lista()
        try:  # janela modal: bloqueia a principal enquanto aberta
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        self.ent_email.focus_set()

    # ---------- montagem ----------
    def _montar_formulario(self, pai):
        form = ttk.LabelFrame(pai, text="Dados do destinatário", padding=12)
        form.pack(side="left", fill="y", padx=(0, 10))

        self.vars = {k: tk.StringVar() for k in ("id", "email", "responsavel", "criacao")}
        campos = [
            ("ID", "id", True),
            ("E-mail *", "email", False),
            ("Responsável *", "responsavel", False),
            ("Data de criação", "criacao", True),
        ]
        for linha, (rotulo, chave, somente_leitura) in enumerate(campos):
            ttk.Label(form, text=rotulo).grid(row=linha, column=0, sticky="w", pady=4)
            w = ttk.Entry(form, textvariable=self.vars[chave], width=36,
                          state="readonly" if somente_leitura else "normal")
            w.grid(row=linha, column=1, sticky="ew", pady=4, padx=(8, 0))
            if chave == "email":
                self.ent_email = w
            elif chave == "responsavel":
                w.bind("<Return>", lambda e: self.salvar())

        ttk.Label(form, foreground="gray", justify="left",
                  text=f"E-mail com até {emails.TAMANHO_MAX_EMAIL} caracteres.\n"
                       "É gravado sempre em letras minúsculas.").grid(
            row=len(campos), column=0, columnspan=2, sticky="w", pady=(8, 12))

        botoes = ttk.Frame(form)
        botoes.grid(row=len(campos) + 1, column=0, columnspan=2, sticky="ew")
        for i in range(3):
            botoes.columnconfigure(i, weight=1)
        ttk.Button(botoes, text="Novo", command=self.novo).grid(row=0, column=0, sticky="ew", padx=2)
        ttk.Button(botoes, text="Salvar", command=self.salvar).grid(row=0, column=1, sticky="ew", padx=2)
        self.btn_excluir = ttk.Button(botoes, text="Excluir", command=self.excluir)
        self.btn_excluir.grid(row=0, column=2, sticky="ew", padx=2)

    def _montar_lista(self, pai):
        area = ttk.LabelFrame(pai, text="E-mails cadastrados", padding=10)
        area.pack(side="left", fill="both", expand=True)

        busca = ttk.Frame(area)
        busca.pack(fill="x", pady=(0, 8))
        ttk.Label(busca, text="Buscar (e-mail ou responsável):").pack(side="left")
        self.var_busca = tk.StringVar()
        ent = ttk.Entry(busca, textvariable=self.var_busca, width=26)
        ent.pack(side="left", padx=6)
        ent.bind("<Return>", lambda e: self.carregar_lista())
        ttk.Button(busca, text="Buscar", command=self.carregar_lista).pack(side="left")

        tabela = ttk.Frame(area)
        tabela.pack(fill="both", expand=True)
        colunas = ("id", "email", "responsavel", "criacao")
        self.tree = ttk.Treeview(tabela, columns=colunas, show="headings", selectmode="browse")
        for col, titulo, largura, ancora in [
            ("id", "ID", 50, "center"), ("email", "E-mail", 220, "w"),
            ("responsavel", "Responsável", 200, "w"), ("criacao", "Criado em", 120, "center"),
        ]:
            self._titulos[col] = titulo
            self.tree.heading(col, text=titulo, command=lambda c=col: self.ordenar_por(c))
            self.tree.column(col, width=largura, anchor=ancora,
                             stretch=col in ("email", "responsavel"))
        barra = ttk.Scrollbar(tabela, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        self.tree.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._ao_selecionar)

        self.lbl_total = ttk.Label(area, text="", foreground="gray")
        self.lbl_total.pack(anchor="e", pady=(6, 0))

    # ---------- lista ----------
    def carregar_lista(self):
        try:
            registros = emails.listar(self.logado, self.var_busca.get())
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        self._cache = {e.id: e for e in registros}
        self.tree.delete(*self.tree.get_children())
        for e in registros:
            self.tree.insert("", "end", iid=str(e.id), values=(
                e.id, e.email, e.responsavel, formatar_data_hora(e.data_criacao)))
        self._aplicar_ordem()
        self.lbl_total.config(text=f"{len(registros)} e-mail(s)")

    def ordenar_por(self, coluna):
        coluna_atual, decrescente = self._ordem
        decrescente = (not decrescente) if coluna == coluna_atual else False
        self._ordem = (coluna, decrescente)
        self._aplicar_ordem()

    def _aplicar_ordem(self):
        coluna, decrescente = self._ordem
        chave = CHAVES_ORDENACAO[coluna]
        itens = sorted(self.tree.get_children(""),
                       key=lambda iid: chave(self._cache[int(iid)]), reverse=decrescente)
        for posicao, iid in enumerate(itens):
            self.tree.move(iid, "", posicao)
        for col, titulo in self._titulos.items():
            seta = (" ▼" if decrescente else " ▲") if col == coluna else ""
            self.tree.heading(col, text=titulo + seta)

    def _ao_selecionar(self, _evento=None):
        selecao = self.tree.selection()
        if selecao and int(selecao[0]) in self._cache:
            e = self._cache[int(selecao[0])]
            self.id_atual = e.id
            self.vars["id"].set(e.id)
            self.vars["email"].set(e.email)
            self.vars["responsavel"].set(e.responsavel)
            self.vars["criacao"].set(formatar_data_hora(e.data_criacao))
            self.btn_excluir.config(state="normal")

    # ---------- ações ----------
    def limpar(self):
        self.id_atual = None
        for var in self.vars.values():
            var.set("")
        self.btn_excluir.config(state="disabled")
        if self.tree.selection():
            self.tree.selection_remove(self.tree.selection())

    def novo(self):
        self.limpar()
        self.ent_email.focus_set()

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
            self.ent_email.focus_set()
            messagebox.showinfo("Sucesso", "E-mail cadastrado com sucesso.", parent=self)
        else:
            iid = str(registro_id)
            if self.tree.exists(iid):
                self.tree.selection_set(iid)
                self.tree.see(iid)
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