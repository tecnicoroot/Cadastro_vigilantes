"""Cadastro de Vigilantes - interface gráfica (CustomTkinter). Execute: python app.py"""
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
import oracledb
import auth
import vigilantes
from componentes import (COR_ERRO, COR_TEXTO_SECUNDARIO, TabelaOrdenavel,
                         aplicar_estilo_tabelas, ajustar_estado, botao_perigo, botao_secundario,
                         campo_somente_leitura, data_ordenavel, fonte_secao, fonte_titulo,
                         linha_formulario, texto_ordenavel)
from database import fechar_pool
from emails_tela import JanelaEmails
from usuarios_tela import DialogoAlterarSenha, JanelaUsuarios
from utils import formatar_cpf, formatar_data, formatar_data_hora, parse_data

TEMPO_INATIVIDADE_MIN = 15  # logout automático após X minutos sem uso
SEXO_NAO_INFORMADO = "Não informado"
TEMAS = {"Sistema": "system", "Claro": "light", "Escuro": "dark"}

COLUNAS_TABELA = [
    ("id", "ID", 50, "center", False),
    ("nome", "Nome", 150, "w", True),
    ("cpf", "CPF", 130, "center", False),
    ("codigo", "Código", 90, "center", False),
    ("status", "Status", 105, "center", False),
    ("admissao", "Admissão", 95, "center", False),
]
CHAVES_ORDENACAO = {
    "id": lambda v: v.id,
    "nome": lambda v: texto_ordenavel(v.nome_completo),
    "cpf": lambda v: v.cpf or "",
    "codigo": lambda v: texto_ordenavel(v.codigo_vigilante),
    "status": lambda v: texto_ordenavel(v.status),
    "admissao": lambda v: data_ordenavel(v.data_admissao),
}


def _valores_linha(v):
    return (v.id, v.nome_completo, formatar_cpf(v.cpf), v.codigo_vigilante,
            v.status, formatar_data(v.data_admissao))


# ---------------------------------------------------------------------------
# Tela de login
# ---------------------------------------------------------------------------
class LoginFrame(ctk.CTkFrame):
    def __init__(self, master, ao_logar):
        super().__init__(master, fg_color="transparent")
        self.ao_logar = ao_logar

        cartao = ctk.CTkFrame(self, corner_radius=14)
        cartao.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(cartao, text="Cadastro de Vigilantes", font=fonte_titulo()).pack(
            padx=44, pady=(36, 4))
        ctk.CTkLabel(cartao, text="Acesso restrito a usuários autorizados",
                     text_color=COR_TEXTO_SECUNDARIO).pack(padx=44, pady=(0, 26))

        self.ent_usuario = ctk.CTkEntry(cartao, width=290, height=40, placeholder_text="Usuário")
        self.ent_usuario.pack(padx=44, pady=(0, 12))
        self.ent_senha = ctk.CTkEntry(cartao, width=290, height=40, placeholder_text="Senha",
                                      show="•")
        self.ent_senha.pack(padx=44)

        self.lbl_msg = ctk.CTkLabel(cartao, text="", text_color=COR_ERRO, wraplength=290)
        self.lbl_msg.pack(padx=44, pady=8)

        self.btn_entrar = ctk.CTkButton(cartao, text="Entrar", width=290, height=40,
                                        command=self.entrar)
        self.btn_entrar.pack(padx=44, pady=(0, 36))

        self.ent_usuario.bind("<Return>", lambda e: self.ent_senha.focus_set())
        self.ent_senha.bind("<Return>", lambda e: self.entrar())
        self.after(200, self.ent_usuario.focus_set)

    def _mensagem(self, texto, cor=COR_ERRO):
        self.lbl_msg.configure(text=texto, text_color=cor)

    def entrar(self):
        login = self.ent_usuario.get().strip()
        senha = self.ent_senha.get()
        if not login or not senha:
            self._mensagem("Informe usuário e senha.")
            return

        self.btn_entrar.configure(state="disabled", text="Verificando...")
        self._mensagem("")
        self.update_idletasks()
        try:
            resultado = auth.autenticar(login, senha)
        except (oracledb.Error, RuntimeError) as e:
            messagebox.showerror("Erro de conexão",
                                 f"Não foi possível acessar o banco de dados.\n\n{e}")
            return
        finally:
            self.ent_senha.delete(0, "end")
            self.btn_entrar.configure(state="normal", text="Entrar")

        if resultado.sucesso:
            self.ao_logar(resultado.usuario)
        else:
            self._mensagem(resultado.mensagem)
            self.ent_senha.focus_set()


# ---------------------------------------------------------------------------
# Tela principal (CRUD de vigilantes)
# ---------------------------------------------------------------------------
class PrincipalFrame(ctk.CTkFrame):
    def __init__(self, master, usuario, ao_sair):
        super().__init__(master, fg_color="transparent")
        self.app = master
        self.usuario = usuario
        self.id_atual = None
        self._editaveis = []

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._montar_topo(ao_sair)
        self._montar_formulario()
        self._montar_lista()

        self._aplicar_permissoes()
        self.limpar()
        self.carregar_lista()

    # ---------- montagem da tela ----------
    def _montar_topo(self, ao_sair):
        topo = ctk.CTkFrame(self, corner_radius=0, height=60)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew")
        topo.pack_propagate(False)

        ctk.CTkLabel(topo, text="Cadastro de Vigilantes", font=fonte_titulo()).pack(
            side="left", padx=20)

        botao_perigo(topo, text="Sair", width=70, command=ao_sair).pack(side="right", padx=(6, 20))
        botao_secundario(topo, text="Alterar senha", width=110,
                         command=lambda: DialogoAlterarSenha(self, self.usuario)).pack(
            side="right", padx=4)
        if self.usuario.pode_gerenciar_usuarios:
            botao_secundario(topo, text="Usuários", width=90,
                             command=lambda: JanelaUsuarios(self, self.usuario)).pack(
                side="right", padx=4)
        if self.usuario.pode_gerenciar_emails:
            botao_secundario(topo, text="E-mails", width=90,
                             command=lambda: JanelaEmails(self, self.usuario)).pack(
                side="right", padx=4)

        tema = ctk.CTkOptionMenu(topo, values=list(TEMAS), width=105,
                                 command=self.app.mudar_tema)
        tema.set(self.app.tema_atual)
        tema.pack(side="right", padx=(4, 12))
        ctk.CTkLabel(topo, text=f"{self.usuario.nome}  •  {self.usuario.perfil}",
                     text_color=COR_TEXTO_SECUNDARIO).pack(side="right", padx=10)

    def _montar_formulario(self):
        form = ctk.CTkFrame(self, corner_radius=12)
        form.grid(row=1, column=0, sticky="ns", padx=(16, 8), pady=16)
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(form, text="Dados do vigilante", font=fonte_secao()).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=18, pady=(16, 10))

        self.vars = {k: tk.StringVar() for k in (
            "id", "nome", "cpf", "nascimento", "sexo", "codigo",
            "admissao", "desligamento", "status", "cadastro")}

        def entrada(chave):
            w = ctk.CTkEntry(form, textvariable=self.vars[chave], width=270)
            self._editaveis.append(w)
            return w

        def opcoes(chave, valores):
            w = ctk.CTkOptionMenu(form, variable=self.vars[chave], values=list(valores), width=270)
            self._editaveis.append(w)
            return w

        self.ent_nome = entrada("nome")
        campos = [
            ("ID", campo_somente_leitura(form, self.vars["id"], width=270)),
            ("Nome completo *", self.ent_nome),
            ("CPF *", entrada("cpf")),
            ("Data de nascimento", entrada("nascimento")),
            ("Sexo", opcoes("sexo", [SEXO_NAO_INFORMADO, *vigilantes.SEXOS_VALIDOS])),
            ("Código do vigilante *", entrada("codigo")),
            ("Data de admissão", entrada("admissao")),
            ("Data de desligamento", entrada("desligamento")),
            ("Status *", opcoes("status", vigilantes.STATUS_VALIDOS)),
            ("Data de cadastro", campo_somente_leitura(form, self.vars["cadastro"], width=270)),
        ]
        for i, (rotulo, widget) in enumerate(campos, start=1):
            linha_formulario(form, i, rotulo, widget)

        proxima = len(campos) + 1
        ctk.CTkLabel(form, text="Datas no formato DD/MM/AAAA  •  * obrigatório",
                     text_color=COR_TEXTO_SECUNDARIO).grid(
            row=proxima, column=0, columnspan=2, sticky="w", padx=18, pady=(6, 12))

        botoes = ctk.CTkFrame(form, fg_color="transparent")
        botoes.grid(row=proxima + 1, column=0, columnspan=2, sticky="ew", padx=18)
        for i in range(3):
            botoes.grid_columnconfigure(i, weight=1)
        self.btn_novo = botao_secundario(botoes, text="Novo", command=self.novo)
        self.btn_salvar = ctk.CTkButton(botoes, text="Salvar", command=self.salvar)
        self.btn_excluir = botao_perigo(botoes, text="Excluir", command=self.excluir)
        self.btn_novo.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.btn_salvar.grid(row=0, column=1, sticky="ew", padx=4)
        self.btn_excluir.grid(row=0, column=2, sticky="ew", padx=(4, 0))

        self.lbl_modo = ctk.CTkLabel(form, text="", text_color=COR_ERRO)
        self.lbl_modo.grid(row=proxima + 2, column=0, columnspan=2, pady=(10, 16))

    def _montar_lista(self):
        area = ctk.CTkFrame(self, corner_radius=12)
        area.grid(row=1, column=1, sticky="nsew", padx=(8, 16), pady=16)
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(area, text="Vigilantes cadastrados", font=fonte_secao()).grid(
            row=0, column=0, sticky="w", padx=16, pady=(16, 10))

        busca = ctk.CTkFrame(area, fg_color="transparent")
        busca.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))
        busca.grid_columnconfigure(0, weight=1)
        self.ent_busca = ctk.CTkEntry(busca, placeholder_text="Buscar por nome, CPF ou código")
        self.ent_busca.grid(row=0, column=0, sticky="ew")
        self.ent_busca.bind("<Return>", lambda e: self.carregar_lista())
        self.opt_filtro_status = ctk.CTkOptionMenu(
            busca, values=["TODOS", *vigilantes.STATUS_VALIDOS], width=120,
            command=lambda _valor: self.carregar_lista())
        self.opt_filtro_status.grid(row=0, column=1, padx=8)
        ctk.CTkButton(busca, text="Buscar", width=90, command=self.carregar_lista).grid(
            row=0, column=2)

        self.tabela = TabelaOrdenavel(area, COLUNAS_TABELA, CHAVES_ORDENACAO, _valores_linha,
                                      ordem_inicial="nome", ao_selecionar=self._preencher)
        self.tabela.grid(row=2, column=0, sticky="nsew", padx=16)

        self.lbl_total = ctk.CTkLabel(area, text="", text_color=COR_TEXTO_SECUNDARIO)
        self.lbl_total.grid(row=3, column=0, sticky="e", padx=16, pady=(6, 12))

    def _aplicar_permissoes(self):
        if not self.usuario.pode_editar:
            for w in [*self._editaveis, self.btn_novo, self.btn_salvar]:
                ajustar_estado(w, False)
            self.lbl_modo.configure(text="Modo somente leitura")
        if not self.usuario.pode_excluir:
            ajustar_estado(self.btn_excluir, False)

    # ---------- ações ----------
    def carregar_lista(self):
        status = self.opt_filtro_status.get()
        try:
            registros = vigilantes.listar(self.ent_busca.get(),
                                          None if status == "TODOS" else status)
        except oracledb.Error as e:
            self._erro_banco(e)
            return
        self.tabela.carregar(registros)
        texto = f"{len(registros)} registro(s)"
        if len(registros) >= 500:
            texto += " — mostrando os 500 primeiros, refine a busca"
        self.lbl_total.configure(text=texto)

    def _preencher(self, v):
        self.id_atual = v.id
        self.vars["id"].set(v.id)
        self.vars["nome"].set(v.nome_completo or "")
        self.vars["cpf"].set(formatar_cpf(v.cpf))
        self.vars["nascimento"].set(formatar_data(v.data_nascimento))
        self.vars["sexo"].set(v.sexo or SEXO_NAO_INFORMADO)
        self.vars["codigo"].set(v.codigo_vigilante or "")
        self.vars["admissao"].set(formatar_data(v.data_admissao))
        self.vars["desligamento"].set(formatar_data(v.data_desligamento))
        self.vars["status"].set(v.status or "")
        self.vars["cadastro"].set(formatar_data_hora(v.data_cadastro))

    def limpar(self):
        self.id_atual = None
        for var in self.vars.values():
            var.set("")
        self.vars["sexo"].set(SEXO_NAO_INFORMADO)
        self.vars["status"].set("ATIVO")
        self.tabela.limpar_selecao()

    def novo(self):
        self.limpar()
        self.ent_nome.focus_set()

    def _ler_formulario(self):
        sexo = self.vars["sexo"].get()
        return vigilantes.Vigilante(
            id=self.id_atual,
            nome_completo=self.vars["nome"].get(),
            cpf=self.vars["cpf"].get(),
            codigo_vigilante=self.vars["codigo"].get(),
            status=self.vars["status"].get(),
            sexo=None if sexo in ("", SEXO_NAO_INFORMADO) else sexo,
            data_nascimento=parse_data(self.vars["nascimento"].get(), "Data de nascimento"),
            data_admissao=parse_data(self.vars["admissao"].get(), "Data de admissão"),
            data_desligamento=parse_data(self.vars["desligamento"].get(), "Data de desligamento"),
        )

    def salvar(self):
        if not self.usuario.pode_editar:
            return
        novo = self.id_atual is None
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

        messagebox.showinfo("Sucesso",
                            f"Vigilante {'cadastrado' if novo else 'atualizado'} com sucesso.")
        self.carregar_lista()
        if not self.tabela.selecionar(registro_id):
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
class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")
        super().__init__()
        self.title("Cadastro de Vigilantes")
        self.geometry("1320x720")
        self.minsize(1150, 640)

        self.tema_atual = "Sistema"
        aplicar_estilo_tabelas()

        self.usuario = None
        self._tela = None
        self._timer = None
        for evento in ("<Any-KeyPress>", "<Any-ButtonPress>"):
            self.bind_all(evento, self._registrar_atividade, add="+")
        self.protocol("WM_DELETE_WINDOW", self._fechar)

        self.mostrar_login()

    def mudar_tema(self, nome):
        self.tema_atual = nome
        ctk.set_appearance_mode(TEMAS[nome])
        aplicar_estilo_tabelas()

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
