"""Telas de gerenciamento de usuários (somente ADMIN) e de troca da própria senha."""
import tkinter as tk
import unicodedata
from datetime import datetime
from tkinter import messagebox, ttk

import oracledb

import usuarios
from auth import PERFIS
from utils import formatar_data_hora
from vigilantes import ErroValidacao


def _tornar_modal(janela):
    """Bloqueia a janela principal enquanto esta estiver aberta."""
    try:
        janela.wait_visibility()
        janela.grab_set()
    except tk.TclError:
        pass
    janela.focus_set()


def _texto_ordenavel(texto):
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return sem_acento.casefold()


CHAVES_ORDENACAO = {
    "id": lambda u: u.id,
    "login": lambda u: u.login,
    "nome": lambda u: _texto_ordenavel(u.nome),
    "perfil": lambda u: u.perfil,
    "situacao": lambda u: u.situacao,
    "ultimo": lambda u: (u.ultimo_login is None, u.ultimo_login or datetime.min),
}


# ---------------------------------------------------------------------------
# Gerenciamento de usuários
# ---------------------------------------------------------------------------
class JanelaUsuarios(tk.Toplevel):
    def __init__(self, master, logado):
        super().__init__(master)
        self.logado = logado
        self.id_atual = None
        self._cache = {}
        self._titulos = {}
        self._ordem = ("login", False)

        self.title("Usuários do sistema")
        self.geometry("1100x540")
        self.minsize(980, 500)
        self.transient(master.winfo_toplevel())

        corpo = ttk.Frame(self, padding=10)
        corpo.pack(fill="both", expand=True)
        self._montar_formulario(corpo)
        self._montar_lista(corpo)

        self.limpar()
        self.carregar_lista()
        _tornar_modal(self)

    # ---------- montagem ----------
    def _montar_formulario(self, pai):
        form = ttk.LabelFrame(pai, text="Dados do usuário", padding=12)
        form.pack(side="left", fill="y", padx=(0, 10))

        self.vars = {k: tk.StringVar() for k in (
            "id", "login", "nome", "perfil", "senha", "confirmacao", "situacao", "ultimo_login")}
        self.var_ativo = tk.BooleanVar(value=True)

        campos = [
            ("ID", "id", "leitura"),
            ("Login *", "login", "texto"),
            ("Nome *", "nome", "texto"),
            ("Perfil *", "perfil", "perfil"),
            ("Ativo", None, "ativo"),
            ("Senha", "senha", "senha"),
            ("Confirmar senha", "confirmacao", "senha"),
            ("Situação", "situacao", "leitura"),
            ("Último login", "ultimo_login", "leitura"),
        ]
        for linha, (rotulo, chave, tipo) in enumerate(campos):
            ttk.Label(form, text=rotulo).grid(row=linha, column=0, sticky="w", pady=4)
            if tipo == "leitura":
                w = ttk.Entry(form, textvariable=self.vars[chave], width=32, state="readonly")
            elif tipo == "perfil":
                w = ttk.Combobox(form, textvariable=self.vars[chave], values=PERFIS,
                                 width=30, state="readonly")
                self.cmb_perfil = w
            elif tipo == "ativo":
                w = ttk.Checkbutton(form, text="Pode acessar o sistema", variable=self.var_ativo)
                self.chk_ativo = w
            else:
                w = ttk.Entry(form, textvariable=self.vars[chave], width=32,
                              show="•" if tipo == "senha" else "")
            w.grid(row=linha, column=1, sticky="ew", pady=4, padx=(8, 0))
            if chave == "login":
                self.ent_login = w

        ttk.Label(
            form, foreground="gray", justify="left",
            text=("ADMIN: acesso total e gestão de usuários\n"
                  "OPERADOR: cadastra e altera vigilantes\n"
                  "CONSULTA: somente leitura\n\n"
                  "Senha: mín. 8 caracteres, com letras e números.\n"
                  "Ao editar, deixe a senha em branco para manter a atual."),
        ).grid(row=len(campos), column=0, columnspan=2, sticky="w", pady=(8, 12))

        botoes = ttk.Frame(form)
        botoes.grid(row=len(campos) + 1, column=0, columnspan=2, sticky="ew")
        for i in range(2):
            botoes.columnconfigure(i, weight=1)
        self.btn_novo = ttk.Button(botoes, text="Novo", command=self.novo)
        self.btn_salvar = ttk.Button(botoes, text="Salvar", command=self.salvar)
        self.btn_desbloquear = ttk.Button(botoes, text="Desbloquear", command=self.desbloquear)
        self.btn_excluir = ttk.Button(botoes, text="Excluir", command=self.excluir)
        self.btn_novo.grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        self.btn_salvar.grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        self.btn_desbloquear.grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        self.btn_excluir.grid(row=1, column=1, sticky="ew", padx=2, pady=2)

    def _montar_lista(self, pai):
        area = ttk.LabelFrame(pai, text="Usuários cadastrados", padding=10)
        area.pack(side="left", fill="both", expand=True)

        busca = ttk.Frame(area)
        busca.pack(fill="x", pady=(0, 8))
        ttk.Label(busca, text="Buscar (login ou nome):").pack(side="left")
        self.var_busca = tk.StringVar()
        ent = ttk.Entry(busca, textvariable=self.var_busca, width=28)
        ent.pack(side="left", padx=6)
        ent.bind("<Return>", lambda e: self.carregar_lista())
        ttk.Button(busca, text="Buscar", command=self.carregar_lista).pack(side="left")

        tabela = ttk.Frame(area)
        tabela.pack(fill="both", expand=True)
        colunas = ("id", "login", "nome", "perfil", "situacao", "ultimo")
        self.tree = ttk.Treeview(tabela, columns=colunas, show="headings", selectmode="browse")
        for col, titulo, largura, ancora in [
            ("id", "ID", 50, "center"), ("login", "Login", 120, "w"),
            ("nome", "Nome", 220, "w"), ("perfil", "Perfil", 90, "center"),
            ("situacao", "Situação", 95, "center"), ("ultimo", "Último login", 125, "center"),
        ]:
            self._titulos[col] = titulo
            self.tree.heading(col, text=titulo, command=lambda c=col: self.ordenar_por(c))
            self.tree.column(col, width=largura, anchor=ancora, stretch=(col == "nome"))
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
            registros = usuarios.listar(self.logado, self.var_busca.get())
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        self._cache = {u.id: u for u in registros}
        self.tree.delete(*self.tree.get_children())
        for u in registros:
            self.tree.insert("", "end", iid=str(u.id), values=(
                u.id, u.login, u.nome, u.perfil, u.situacao,
                formatar_data_hora(u.ultimo_login) or "nunca"))
        self._aplicar_ordem()
        self.lbl_total.config(text=f"{len(registros)} usuário(s)")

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
            self._preencher(self._cache[int(selecao[0])])

    # ---------- formulário ----------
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
        self.cmb_perfil.config(state="disabled" if proprio else "readonly")
        self.chk_ativo.config(state="disabled" if proprio else "normal")
        self.btn_excluir.config(state="disabled" if proprio else "normal")
        self.btn_desbloquear.config(state="normal" if u.bloqueado else "disabled")

    def limpar(self):
        self.id_atual = None
        for var in self.vars.values():
            var.set("")
        self.vars["perfil"].set("CONSULTA")  # menor privilégio por padrão
        self.var_ativo.set(True)
        self.cmb_perfil.config(state="readonly")
        self.chk_ativo.config(state="normal")
        self.btn_excluir.config(state="disabled")
        self.btn_desbloquear.config(state="disabled")
        if self.tree.selection():
            self.tree.selection_remove(self.tree.selection())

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
        self.config(cursor="watch")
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
            self.config(cursor="")

        messagebox.showinfo("Sucesso",
                            f"Usuário {'criado' if novo else 'atualizado'} com sucesso.",
                            parent=self)
        self.carregar_lista()
        iid = str(registro_id)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
        else:
            self.limpar()

    def desbloquear(self):
        if self.id_atual is None:
            return
        try:
            usuarios.desbloquear(self.id_atual, self.logado)
        except (oracledb.Error, PermissionError) as e:
            self._erro(e)
            return
        messagebox.showinfo("Desbloqueado", "O usuário já pode tentar entrar novamente.",
                            parent=self)
        iid = str(self.id_atual)
        self.carregar_lista()
        if self.tree.exists(iid):
            self.tree.selection_set(iid)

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
class DialogoAlterarSenha(tk.Toplevel):
    def __init__(self, master, logado):
        super().__init__(master)
        self.logado = logado
        self.title("Alterar minha senha")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())

        quadro = ttk.Frame(self, padding=20)
        quadro.pack(fill="both", expand=True)
        self.entradas = {}
        for i, (rotulo, chave) in enumerate([("Senha atual", "atual"),
                                             ("Nova senha", "nova"),
                                             ("Confirmar nova senha", "confirmacao")]):
            ttk.Label(quadro, text=rotulo).grid(row=i * 2, column=0, sticky="w")
            entrada = ttk.Entry(quadro, width=34, show="•")
            entrada.grid(row=i * 2 + 1, column=0, sticky="ew", pady=(2, 8))
            self.entradas[chave] = entrada
        ttk.Label(quadro, text="Mínimo 8 caracteres, com letras e números.",
                  foreground="gray").grid(row=6, column=0, sticky="w", pady=(0, 12))

        botoes = ttk.Frame(quadro)
        botoes.grid(row=7, column=0, sticky="e")
        ttk.Button(botoes, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botoes, text="Salvar", command=self.salvar).pack(side="right", padx=(0, 6))
        self.entradas["confirmacao"].bind("<Return>", lambda e: self.salvar())

        _tornar_modal(self)
        self.entradas["atual"].focus_set()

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