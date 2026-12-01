"""Cadastro de Vigilantes - interface gráfica (Tkinter). Execute: python app.py"""
import tkinter as tk
import unicodedata
from datetime import date
from tkinter import messagebox, ttk

import oracledb

import auth
import vigilantes
from emails_tela import JanelaEmails
from usuarios_tela import DialogoAlterarSenha, JanelaUsuarios
from database import fechar_pool
from utils import formatar_cpf, formatar_data, formatar_data_hora, parse_data

TEMPO_INATIVIDADE_MIN = 15  # logout automático após X minutos sem uso


def _texto_ordenavel(texto):
    """Ignora acentos e maiúsculas/minúsculas: 'Ávila' fica junto de 'avila'."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return sem_acento.casefold()


def _data_ordenavel(valor):
    """Datas vazias vão para o fim na ordem crescente."""
    return (valor is None, valor or date.min)


# Como cada coluna deve ser comparada (usa os dados reais, não o texto exibido)
CHAVES_ORDENACAO = {
    "id": lambda v: v.id,
    "nome": lambda v: _texto_ordenavel(v.nome_completo),
    "cpf": lambda v: v.cpf or "",
    "codigo": lambda v: _texto_ordenavel(v.codigo_vigilante),
    "status": lambda v: _texto_ordenavel(v.status),
    "admissao": lambda v: _data_ordenavel(v.data_admissao),
}


# ---------------------------------------------------------------------------
# Tela de login
# ---------------------------------------------------------------------------
class LoginFrame(ttk.Frame):
    def __init__(self, master, ao_logar):
        super().__init__(master)
        self.ao_logar = ao_logar

        caixa = ttk.Frame(self, padding=30, relief="ridge", borderwidth=2)
        caixa.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(caixa, text="Cadastro de Vigilantes", style="Titulo.TLabel").grid(
            row=0, column=0, pady=(0, 4))
        ttk.Label(caixa, text="Acesso restrito a usuários autorizados",
                  foreground="gray").grid(row=1, column=0, pady=(0, 20))

        ttk.Label(caixa, text="Usuário").grid(row=2, column=0, sticky="w")
        self.ent_usuario = ttk.Entry(caixa, width=34)
        self.ent_usuario.grid(row=3, column=0, sticky="ew", pady=(2, 10))

        ttk.Label(caixa, text="Senha").grid(row=4, column=0, sticky="w")
        self.ent_senha = ttk.Entry(caixa, width=34, show="•")
        self.ent_senha.grid(row=5, column=0, sticky="ew", pady=(2, 10))

        self.lbl_msg = ttk.Label(caixa, text="", wraplength=260)
        self.lbl_msg.grid(row=6, column=0, pady=(0, 10))

        self.btn_entrar = ttk.Button(caixa, text="Entrar", command=self.entrar)
        self.btn_entrar.grid(row=7, column=0, sticky="ew")

        self.ent_usuario.bind("<Return>", lambda e: self.ent_senha.focus_set())
        self.ent_senha.bind("<Return>", lambda e: self.entrar())
        self.after(100, self.ent_usuario.focus_set)

    def _mensagem(self, texto, cor="#c0392b"):
        self.lbl_msg.config(text=texto, foreground=cor)

    def entrar(self):
        login = self.ent_usuario.get().strip()
        senha = self.ent_senha.get()
        if not login or not senha:
            self._mensagem("Informe usuário e senha.")
            return

        self.btn_entrar.config(state="disabled")
        self._mensagem("Verificando...", "gray")
        self.update_idletasks()
        try:
            resultado = auth.autenticar(login, senha)
        except (oracledb.Error, RuntimeError) as e:
            self._mensagem("")
            messagebox.showerror("Erro de conexão",
                                 f"Não foi possível acessar o banco de dados.\n\n{e}")
            return
        finally:
            self.ent_senha.delete(0, "end")
            self.btn_entrar.config(state="normal")

        if resultado.sucesso:
            self.ao_logar(resultado.usuario)
        else:
            self._mensagem(resultado.mensagem)
            self.ent_senha.focus_set()


# ---------------------------------------------------------------------------
# Tela principal (CRUD)
# ---------------------------------------------------------------------------
class PrincipalFrame(ttk.Frame):
    def __init__(self, master, usuario, ao_sair):
        super().__init__(master, padding=10)
        self.usuario = usuario
        self.id_atual = None
        self._cache = {}
        self._editaveis = []  # (widget, estado_quando_habilitado)

        self._montar_topo(ao_sair)
        corpo = ttk.Frame(self)
        corpo.pack(fill="both", expand=True, pady=(10, 0))
        self._montar_formulario(corpo)
        self._montar_lista(corpo)

        self._aplicar_permissoes()
        self.limpar()
        self.carregar_lista()

    # ---------- montagem da tela ----------
    def _montar_topo(self, ao_sair):
        topo = ttk.Frame(self)
        topo.pack(fill="x")
        ttk.Label(topo, text="Cadastro de Vigilantes", style="Titulo.TLabel").pack(side="left")
        ttk.Button(topo, text="Sair", command=ao_sair).pack(side="right")
        ttk.Button(topo, text="Alterar senha",
                   command=lambda: DialogoAlterarSenha(self, self.usuario)).pack(side="right", padx=4)
        if self.usuario.pode_gerenciar_usuarios:
            ttk.Button(topo, text="Usuários",
                       command=lambda: JanelaUsuarios(self, self.usuario)).pack(side="right", padx=4)
        if self.usuario.pode_gerenciar_emails:
            ttk.Button(topo, text="E-mails",
                       command=lambda: JanelaEmails(self, self.usuario)).pack(side="right", padx=4)
        ttk.Label(topo, text=f"{self.usuario.nome}  ({self.usuario.perfil})",
                  foreground="gray").pack(side="right", padx=10)

    def _montar_formulario(self, pai):
        form = ttk.LabelFrame(pai, text="Dados do vigilante", padding=12)
        form.pack(side="left", fill="y", padx=(0, 10))

        self.vars = {k: tk.StringVar() for k in (
            "id", "nome", "cpf", "nascimento", "sexo", "codigo",
            "admissao", "desligamento", "status", "cadastro")}

        campos = [
            ("ID", "id", "leitura"),
            ("Nome completo *", "nome", "texto"),
            ("CPF *", "cpf", "texto"),
            ("Data de nascimento", "nascimento", "texto"),
            ("Sexo", "sexo", ("",) + vigilantes.SEXOS_VALIDOS),
            ("Código do vigilante *", "codigo", "texto"),
            ("Data de admissão", "admissao", "texto"),
            ("Data de desligamento", "desligamento", "texto"),
            ("Status *", "status", vigilantes.STATUS_VALIDOS),
            ("Data de cadastro", "cadastro", "leitura"),
        ]
        for linha, (rotulo, chave, tipo) in enumerate(campos):
            ttk.Label(form, text=rotulo).grid(row=linha, column=0, sticky="w", pady=4)
            if tipo == "leitura":
                w = ttk.Entry(form, textvariable=self.vars[chave], width=34, state="readonly")
            elif tipo == "texto":
                w = ttk.Entry(form, textvariable=self.vars[chave], width=34)
                self._editaveis.append((w, "normal"))
            else:
                w = ttk.Combobox(form, textvariable=self.vars[chave], values=list(tipo),
                                 width=32, state="readonly")
                self._editaveis.append((w, "readonly"))
            w.grid(row=linha, column=1, sticky="ew", pady=4, padx=(8, 0))
            if chave == "nome":
                self.ent_nome = w

        ttk.Label(form, text="Datas no formato DD/MM/AAAA  •  * obrigatório",
                  foreground="gray").grid(row=len(campos), column=0, columnspan=2,
                                          sticky="w", pady=(8, 12))

        botoes = ttk.Frame(form)
        botoes.grid(row=len(campos) + 1, column=0, columnspan=2, sticky="ew")
        for i in range(3):
            botoes.columnconfigure(i, weight=1)
        self.btn_novo = ttk.Button(botoes, text="Novo", command=self.novo)
        self.btn_salvar = ttk.Button(botoes, text="Salvar", command=self.salvar)
        self.btn_excluir = ttk.Button(botoes, text="Excluir", command=self.excluir)
        self.btn_novo.grid(row=0, column=0, sticky="ew", padx=2)
        self.btn_salvar.grid(row=0, column=1, sticky="ew", padx=2)
        self.btn_excluir.grid(row=0, column=2, sticky="ew", padx=2)

        self.lbl_modo = ttk.Label(form, text="", foreground="#c0392b")
        self.lbl_modo.grid(row=len(campos) + 2, column=0, columnspan=2, pady=(10, 0))

    def _montar_lista(self, pai):
        area = ttk.LabelFrame(pai, text="Vigilantes cadastrados", padding=10)
        area.pack(side="left", fill="both", expand=True)

        busca = ttk.Frame(area)
        busca.pack(fill="x", pady=(0, 8))
        ttk.Label(busca, text="Buscar (nome, CPF ou código):").pack(side="left")
        self.var_busca = tk.StringVar()
        ent_busca = ttk.Entry(busca, textvariable=self.var_busca, width=28)
        ent_busca.pack(side="left", padx=6)
        ent_busca.bind("<Return>", lambda e: self.carregar_lista())
        ttk.Label(busca, text="Status:").pack(side="left", padx=(6, 0))
        self.var_filtro_status = tk.StringVar(value="TODOS")
        ttk.Combobox(busca, textvariable=self.var_filtro_status, state="readonly", width=12,
                     values=["TODOS", *vigilantes.STATUS_VALIDOS]).pack(side="left", padx=6)
        ttk.Button(busca, text="Buscar", command=self.carregar_lista).pack(side="left")

        tabela = ttk.Frame(area)
        tabela.pack(fill="both", expand=True)
        colunas = ("id", "nome", "cpf", "codigo", "status", "admissao")
        self.tree = ttk.Treeview(tabela, columns=colunas, show="headings", selectmode="browse")
        self._titulos = {}
        self._ordem = ("nome", False)  # (coluna, decrescente?) — igual ao ORDER BY do SQL
        for col, titulo, largura, ancora in [
            ("id", "ID", 60, "center"), ("nome", "Nome", 260, "w"),
            ("cpf", "CPF", 120, "center"), ("codigo", "Código", 100, "center"),
            ("status", "Status", 100, "center"), ("admissao", "Admissão", 95, "center"),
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

    def _aplicar_permissoes(self):
        if not self.usuario.pode_editar:
            for w, _ in self._editaveis:
                w.config(state="disabled")
            self.btn_novo.config(state="disabled")
            self.btn_salvar.config(state="disabled")
            self.lbl_modo.config(text="Modo somente leitura")
        if not self.usuario.pode_excluir:
            self.btn_excluir.config(state="disabled")

    # ---------- ações ----------
    def carregar_lista(self):
        status = self.var_filtro_status.get()
        try:
            registros = vigilantes.listar(self.var_busca.get(),
                                          None if status == "TODOS" else status)
        except oracledb.Error as e:
            self._erro_banco(e)
            return
        self._cache = {v.id: v for v in registros}
        self.tree.delete(*self.tree.get_children())
        for v in registros:
            self.tree.insert("", "end", iid=str(v.id), values=(
                v.id, v.nome_completo, formatar_cpf(v.cpf), v.codigo_vigilante,
                v.status, formatar_data(v.data_admissao)))
        self._aplicar_ordem()  # mantém a ordenação escolhida após buscar/salvar
        texto = f"{len(registros)} registro(s)"
        if len(registros) >= 500:
            texto += " — mostrando os 500 primeiros, refine a busca"
        self.lbl_total.config(text=texto)

    def ordenar_por(self, coluna):
        """Clique no cabeçalho: 1º clique crescente, clicando de novo inverte."""
        coluna_atual, decrescente = self._ordem
        decrescente = (not decrescente) if coluna == coluna_atual else False
        self._ordem = (coluna, decrescente)
        self._aplicar_ordem()

    def _aplicar_ordem(self):
        coluna, decrescente = self._ordem
        chave = CHAVES_ORDENACAO[coluna]
        itens = sorted(self.tree.get_children(""),
                       key=lambda iid: chave(self._cache[int(iid)]),
                       reverse=decrescente)
        for posicao, iid in enumerate(itens):
            self.tree.move(iid, "", posicao)

        # Seta no cabeçalho indicando a coluna e a direção
        for col, titulo in self._titulos.items():
            seta = (" ▼" if decrescente else " ▲") if col == coluna else ""
            self.tree.heading(col, text=titulo + seta)

        selecao = self.tree.selection()
        if selecao:
            self.tree.see(selecao[0])

    def _ao_selecionar(self, _evento=None):
        selecao = self.tree.selection()
        if not selecao:
            return
        v = self._cache.get(int(selecao[0]))
        if v:
            self._preencher(v)

    def _preencher(self, v):
        self.id_atual = v.id
        self.vars["id"].set(v.id)
        self.vars["nome"].set(v.nome_completo or "")
        self.vars["cpf"].set(formatar_cpf(v.cpf))
        self.vars["nascimento"].set(formatar_data(v.data_nascimento))
        self.vars["sexo"].set(v.sexo or "")
        self.vars["codigo"].set(v.codigo_vigilante or "")
        self.vars["admissao"].set(formatar_data(v.data_admissao))
        self.vars["desligamento"].set(formatar_data(v.data_desligamento))
        self.vars["status"].set(v.status or "")
        self.vars["cadastro"].set(formatar_data_hora(v.data_cadastro))

    def limpar(self):
        self.id_atual = None
        for var in self.vars.values():
            var.set("")
        self.vars["status"].set("ATIVO")
        if self.tree.selection():
            self.tree.selection_remove(self.tree.selection())

    def novo(self):
        self.limpar()
        self.ent_nome.focus_set()

    def _ler_formulario(self):
        return vigilantes.Vigilante(
            id=self.id_atual,
            nome_completo=self.vars["nome"].get(),
            cpf=self.vars["cpf"].get(),
            codigo_vigilante=self.vars["codigo"].get(),
            status=self.vars["status"].get(),
            sexo=self.vars["sexo"].get() or None,
            data_nascimento=parse_data(self.vars["nascimento"].get(), "Data de nascimento"),
            data_admissao=parse_data(self.vars["admissao"].get(), "Data de admissão"),
            data_desligamento=parse_data(self.vars["desligamento"].get(), "Data de desligamento"),
        )

    def salvar(self):
        if not self.usuario.pode_editar:
            return
        try:
            v = self._ler_formulario()
            registro_id = vigilantes.salvar(v, self.usuario)
        except ValueError as e:  # data em formato inválido
            messagebox.showwarning("Dados inválidos", str(e))
            return
        except vigilantes.ErroValidacao as e:
            messagebox.showwarning("Dados inválidos", "\n".join(f"• {m}" for m in e.erros))
            return
        except PermissionError as e:
            messagebox.showerror("Sem permissão", str(e))
            return
        except oracledb.IntegrityError:
            messagebox.showerror("Registro duplicado",
                                 "Já existe um vigilante com este CPF ou código.")
            return
        except oracledb.Error as e:
            self._erro_banco(e)
            return

        acao = "cadastrado" if self.id_atual is None else "atualizado"
        messagebox.showinfo("Sucesso", f"Vigilante {acao} com sucesso.")
        self.carregar_lista()
        iid = str(registro_id)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
        else:
            self.limpar()

    def excluir(self):
        if not self.usuario.pode_excluir:
            return
        if self.id_atual is None:
            messagebox.showinfo("Excluir", "Selecione um vigilante na lista.")
            return
        nome = self.vars["nome"].get()
        if not messagebox.askyesno(
                "Confirmar exclusão",
                f"Excluir definitivamente o vigilante:\n\n{nome}?\n\n"
                "Dica: para manter o histórico, prefira alterar o status para DESLIGADO.",
                icon="warning"):
            return
        try:
            vigilantes.excluir(self.id_atual, self.usuario)
        except PermissionError as e:
            messagebox.showerror("Sem permissão", str(e))
            return
        except oracledb.IntegrityError:
            messagebox.showerror("Não é possível excluir",
                                 "Este vigilante possui registros vinculados em outras tabelas.")
            return
        except oracledb.Error as e:
            self._erro_banco(e)
            return
        self.limpar()
        self.carregar_lista()

    def _erro_banco(self, erro):
        messagebox.showerror("Erro no banco de dados", f"Ocorreu um erro:\n\n{erro}")


# ---------------------------------------------------------------------------
# Aplicação
# ---------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Cadastro de Vigilantes")
        self.geometry("1200x650")
        self.minsize(1050, 580)

        estilo = ttk.Style(self)
        if "clam" in estilo.theme_names():
            estilo.theme_use("clam")
        estilo.configure("Titulo.TLabel", font=("Segoe UI", 15, "bold"))

        self.usuario = None
        self._tela = None
        self._timer = None
        for evento in ("<Any-KeyPress>", "<Any-ButtonPress>"):
            self.bind_all(evento, self._registrar_atividade, add="+")
        self.protocol("WM_DELETE_WINDOW", self._fechar)

        self.mostrar_login()

    def _trocar_tela(self, tela):
        if self._tela is not None:
            self._tela.destroy()
        self._tela = tela
        tela.pack(fill="both", expand=True)

    def mostrar_login(self):
        self.usuario = None
        self._cancelar_timer()
        self._trocar_tela(LoginFrame(self, self._login_ok))

    def _login_ok(self, usuario):
        self.usuario = usuario
        self._trocar_tela(PrincipalFrame(self, usuario, self.sair))
        self._registrar_atividade()

    def sair(self):
        if messagebox.askyesno("Sair", "Deseja encerrar a sessão?"):
            self.mostrar_login()

    def _expirar_sessao(self):
        self._timer = None
        self.mostrar_login()
        messagebox.showinfo("Sessão encerrada",
                            f"Sessão encerrada após {TEMPO_INATIVIDADE_MIN} minutos sem uso.")

    def _registrar_atividade(self, _evento=None):
        if self.usuario is None:
            return
        self._cancelar_timer()
        self._timer = self.after(TEMPO_INATIVIDADE_MIN * 60 * 1000, self._expirar_sessao)

    def _cancelar_timer(self):
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None

    def _fechar(self):
        fechar_pool()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()