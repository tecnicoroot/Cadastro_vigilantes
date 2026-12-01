"""Componentes visuais compartilhados pelas telas (CustomTkinter)."""
import tkinter as tk
import unicodedata
from tkinter import ttk

import customtkinter as ctk

# Cores no formato (modo claro, modo escuro), como o CustomTkinter espera
COR_PERIGO = ("#c0392b", "#a93226")
COR_PERIGO_HOVER = ("#a93226", "#922b21")
COR_TEXTO_SECUNDARIO = ("gray40", "gray65")
COR_ERRO = ("#c0392b", "#ff6b5b")
COR_DESATIVADO = ("gray75", "gray30")

# Cores da tabela (ttk.Treeview), que não é um widget do CustomTkinter
_CORES_TABELA = {
    "Light": {"fundo": "#ffffff", "texto": "#1f1f1f", "cabecalho": "#e4e6e8",
              "cabecalho_hover": "#d4d7da", "selecao": "#1f6aa5"},
    "Dark": {"fundo": "#242424", "texto": "#dce4ee", "cabecalho": "#333333",
             "cabecalho_hover": "#404040", "selecao": "#1f6aa5"},
}


# ---------------------------------------------------------------------------
# Fontes, botões e utilidades
# ---------------------------------------------------------------------------
def fonte_titulo():
    return ctk.CTkFont(size=20, weight="bold")


def fonte_secao():
    return ctk.CTkFont(size=15, weight="bold")


def botao_secundario(master, **kwargs):
    return ctk.CTkButton(master, fg_color="transparent", border_width=1,
                         text_color=("gray10", "gray90"),
                         hover_color=("gray85", "gray25"), **kwargs)


def botao_perigo(master, **kwargs):
    botao = ctk.CTkButton(master, fg_color=COR_PERIGO, hover_color=COR_PERIGO_HOVER,
                          text_color_disabled=("gray45", "gray60"), **kwargs)
    botao.cor_ativa = COR_PERIGO
    return botao


def ajustar_estado(widget, habilitado: bool):
    """Ativa/desativa um widget; botões coloridos também ficam cinza quando desativados."""
    widget.configure(state="normal" if habilitado else "disabled")
    cor = getattr(widget, "cor_ativa", None)
    if cor is not None:
        widget.configure(fg_color=cor if habilitado else COR_DESATIVADO)


def campo_somente_leitura(master, variavel, **kwargs):
    """Campo que o usuário não edita (ID, datas automáticas), com aparência diferenciada."""
    return ctk.CTkEntry(master, textvariable=variavel, state="disabled",
                        fg_color=("gray88", "gray20"), border_width=0,
                        text_color=COR_TEXTO_SECUNDARIO, **kwargs)


def linha_formulario(frame, linha, rotulo, widget):
    """Coloca 'rótulo: widget' numa linha do formulário (grid de 2 colunas)."""
    ctk.CTkLabel(frame, text=rotulo, anchor="w").grid(
        row=linha, column=0, sticky="w", padx=(18, 10), pady=5)
    widget.grid(row=linha, column=1, sticky="ew", padx=(0, 18), pady=5)


def texto_ordenavel(texto):
    """Ignora acentos e maiúsculas/minúsculas na ordenação."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return sem_acento.casefold()


def data_ordenavel(valor):
    """Datas vazias ficam no fim da ordem crescente."""
    return (valor is None, valor)


def tornar_modal(janela, foco=None):
    """Mantém a janela à frente e bloqueia a principal enquanto ela estiver aberta."""
    janela.transient(janela.master.winfo_toplevel())

    def _ativar():
        try:
            janela.lift()
            janela.focus_force()
            janela.grab_set()
            if foco is not None:
                foco.focus_set()
        except tk.TclError:
            pass  # a janela pode ter sido fechada antes

    # O CustomTkinter termina de montar a janela de forma assíncrona (sobretudo no Windows)
    janela.after(250, _ativar)


# ---------------------------------------------------------------------------
# Tabela
# ---------------------------------------------------------------------------
def aplicar_estilo_tabelas():
    """Ajusta as cores das tabelas ao tema claro/escuro atual."""
    c = _CORES_TABELA["Dark" if ctk.get_appearance_mode() == "Dark" else "Light"]
    estilo = ttk.Style()
    estilo.theme_use("clam")
    estilo.configure("Tabela.Treeview", background=c["fundo"], fieldbackground=c["fundo"],
                     foreground=c["texto"], rowheight=28, borderwidth=0, font=("", 10))
    estilo.map("Tabela.Treeview", background=[("selected", c["selecao"])],
               foreground=[("selected", "#ffffff")])
    estilo.configure("Tabela.Treeview.Heading", background=c["cabecalho"],
                     foreground=c["texto"], relief="flat", padding=(6, 6), font=("", 10, "bold"))
    estilo.map("Tabela.Treeview.Heading", background=[("active", c["cabecalho_hover"])])
    estilo.layout("Tabela.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])


class TabelaOrdenavel(ctk.CTkFrame):
    """Tabela com visual do tema e ordenação ao clicar no cabeçalho.

    colunas: lista de (id, título, largura, alinhamento, estica)
    chaves:  {id_coluna: função(registro) -> valor usado para ordenar}
    valores: função(registro) -> tupla exibida na linha
    Os registros precisam ter o atributo .id
    As colunas com 'estica' crescem para ocupar o espaço livre da tela.
    """

    def __init__(self, master, colunas, chaves, valores, ordem_inicial, ao_selecionar=None):
        super().__init__(master, fg_color="transparent")
        self._chaves = chaves
        self._valores = valores
        self._ordem = (ordem_inicial, False)
        self._titulos = {}
        self._registros = {}
        self._ao_selecionar = ao_selecionar

        self.tree = ttk.Treeview(self, columns=[c[0] for c in colunas], show="headings",
                                 selectmode="browse", style="Tabela.Treeview")
        for col, titulo, largura, ancora, estica in colunas:
            self._titulos[col] = titulo
            self.tree.heading(col, text=titulo, command=lambda c=col: self.ordenar_por(c))
            self.tree.column(col, width=largura, minwidth=40, anchor=ancora, stretch=estica)

        barra = ctk.CTkScrollbar(self, command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        barra.grid(row=0, column=1, sticky="ns")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.tree.bind("<<TreeviewSelect>>", self._selecao_mudou)

    def carregar(self, registros):
        self._registros = {r.id: r for r in registros}
        self.tree.delete(*self.tree.get_children())
        for r in registros:
            self.tree.insert("", "end", iid=str(r.id), values=self._valores(r))
        self._aplicar_ordem()

    def selecionar(self, id_registro) -> bool:
        iid = str(id_registro)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
            return True
        return False

    def limpar_selecao(self):
        if self.tree.selection():
            self.tree.selection_remove(self.tree.selection())

    def ordenar_por(self, coluna):
        coluna_atual, decrescente = self._ordem
        decrescente = (not decrescente) if coluna == coluna_atual else False
        self._ordem = (coluna, decrescente)
        self._aplicar_ordem()

    def _aplicar_ordem(self):
        coluna, decrescente = self._ordem
        chave = self._chaves[coluna]
        itens = sorted(self.tree.get_children(""),
                       key=lambda iid: chave(self._registros[int(iid)]), reverse=decrescente)
        for posicao, iid in enumerate(itens):
            self.tree.move(iid, "", posicao)
        for col, titulo in self._titulos.items():
            seta = (" ▼" if decrescente else " ▲") if col == coluna else ""
            self.tree.heading(col, text=titulo + seta)

    def _selecao_mudou(self, _evento=None):
        selecao = self.tree.selection()
        if selecao and self._ao_selecionar:
            registro = self._registros.get(int(selecao[0]))
            if registro is not None:
                self._ao_selecionar(registro)
