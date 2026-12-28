import os
from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk
import pandas as pd
from auditor_regras import PERFIS_EMPRESA, executar_auditoria_entradas
from banco import alterar_item_nota


from banco import (
    inicializar_banco, conectar, cadastrar_usuario, autenticar_usuario,
    cadastrar_empresa, criar_nota_manual, excluir_nota_fiscal, SITUACOES_NF,
    limpar_numeros, obter_versao_banco
)

from importador_xml import importar_arquivos_upload
from importador_sped import importar_sped_fiscal
from ficha_nota import abrir_ficha_auditavel_nota
from tela_sped import montar_tela_gerar_sped
from tela_relatorios import montar_tela_relatorios
from tela_fechamento import montar_tela_fechamento
from tela_saneamento import montar_tela_saneamento
from tela_regras import montar_tela_regras
from tela_produtor_rural import montar_tela_produtor_rural



ctk.set_appearance_mode("dark") 
ctk.set_default_color_theme("blue")


class AuditorFiscalERP(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Auditor Fiscal Pro — Sistema de Escrita e Auditoria")
        self.geometry("1340x790")
        self.minsize(1120, 680)

        inicializar_banco()
        self._garantir_admin_padrao()

        self.usuario_logado = None
        self.empresa_ativa = None
        self.mapa_empresas = {}
        self.botoes_menu = {}
        self.tela_atual = None

        self._configurar_estilo_tabelas()
        self.mostrar_tela_login()

    def _garantir_admin_padrao(self):
        conn = conectar()
        if conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
            cadastrar_usuario("Administrador", "admin", "123")
        conn.close()

    def _configurar_estilo_tabelas(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#242629", foreground="#f0f0f0",
                        fieldbackground="#242629", rowheight=28, borderwidth=0, font=("Arial", 10))
        style.configure("Treeview.Heading", background="#1b4965", foreground="white",
                        relief="flat", font=("Arial", 10, "bold"))
        style.map("Treeview", background=[("selected", "#2b6cb0")], foreground=[("selected", "white")])

    def _limpar_janela(self):
        for w in self.winfo_children():
            w.destroy()

    def _destacar_modal(self, modal):
        modal.lift()
        modal.focus_force()
        modal.update_idletasks()

    def mostrar_tela_login(self):
        self._limpar_janela()
        self.usuario_logado = None

        container = ctk.CTkFrame(self, width=430, height=460, corner_radius=16, fg_color="#1e2022")
        container.place(relx=0.5, rely=0.5, anchor="center")
        container.pack_propagate(False)

        ctk.CTkLabel(container, text="📊 AUDITOR FISCAL PRO", font=("Arial", 24, "bold"), text_color="#63b3ed").pack(pady=(35, 5))
        ctk.CTkLabel(container, text="Inteligência Tributária • ICMS • PIS • COFINS", text_color="gray").pack(pady=(0, 28))

        ctk.CTkLabel(container, text="Usuário (Login)", font=("Arial", 12, "bold")).pack(anchor="w", padx=45)
        ent_login = ctk.CTkEntry(container, width=340, height=38)
        ent_login.insert(0, "admin")
        ent_login.pack(pady=(4, 14))

        ctk.CTkLabel(container, text="Senha", font=("Arial", 12, "bold")).pack(anchor="w", padx=45)
        ent_senha = ctk.CTkEntry(container, width=340, height=38, show="*")
        ent_senha.insert(0, "123")
        ent_senha.pack(pady=(4, 24))

        def tentar_login(_event=None):
            try:
                user = autenticar_usuario(ent_login.get(), ent_senha.get())
                self.usuario_logado = user
                self.montar_layout_erp()
            except PermissionError as e:
                messagebox.showerror("Acesso Negado", str(e))

        ent_senha.bind("<Return>", tentar_login)
        ctk.CTkButton(container, text="Entrar no Sistema", width=340, height=40, font=("Arial", 13, "bold"), command=tentar_login).pack(pady=6)
        ctk.CTkButton(container, text="Cadastrar Novo Operador", width=340, height=34, fg_color="transparent", border_width=1, command=self.abrir_modal_usuario).pack(pady=8)

    def abrir_modal_usuario(self):
        modal = ctk.CTkToplevel(self)
        modal.title("Novo Operador")
        modal.geometry("380x340")
        ctk.CTkLabel(modal, text="Cadastrar Novo Usuário", font=("Arial", 17, "bold")).pack(pady=18)
        e_nome = ctk.CTkEntry(modal, width=300, height=36, placeholder_text="Nome Completo")
        e_nome.pack(pady=6)
        e_login = ctk.CTkEntry(modal, width=300, height=36, placeholder_text="Login")
        e_login.pack(pady=6)
        e_senha = ctk.CTkEntry(modal, width=300, height=36, placeholder_text="Senha", show="*")
        e_senha.pack(pady=6)

        def salvar():
            if not e_nome.get() or not e_login.get() or not e_senha.get():
                messagebox.showwarning("Atenção", "Preencha todos os campos.")
                return
            cadastrar_usuario(e_nome.get(), e_login.get(), e_senha.get())
            messagebox.showinfo("Sucesso", f"Usuário '{e_login.get()}' cadastrado!")
            modal.destroy()

        ctk.CTkButton(modal, text="Salvar Cadastro", width=300, height=38, command=salvar).pack(pady=18)
        self._destacar_modal(modal)

    def montar_layout_erp(self):
        self._limpar_janela()
        self.sidebar = ctk.CTkFrame(self, width=230, corner_radius=0, fg_color="#18191b")
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        ctk.CTkLabel(self.sidebar, text="📊 FISCAL PRO", font=("Arial", 20, "bold"), text_color="#63b3ed").pack(pady=(22, 4))
        ctk.CTkLabel(self.sidebar, text="Auditoria & Apuração", font=("Arial", 11), text_color="gray").pack(pady=(0, 20))

        itens_menu = [
            ("apuracao", "📊  Dashboard & Apuração"),
            ("importar", "📥  Importar XML / SPED"),
            ("notas", "🧾  Notas & Auditoria"),
            ("relatorios", "📈  Relatórios Fiscais"),
            ("fechamento", "🔒  Apurações Mensais"),
            ("produtor_rural", "🌾  Produtor Rural SP"),
            ("saneamento", "🏷️  Saneamento Produtos"),
            ("regras", "📚  Matriz de Regras"),
            ("gerar_sped", "📤  Gerar Arquivos SPED"),
            ("cadastros", "📦  Produtos & Clientes"),
            ("empresas", "🏢  Cadastro Empresas"),
        ]


        self.botoes_menu.clear()
        for chave, texto in itens_menu:
            btn = ctk.CTkButton(self.sidebar, text=texto, anchor="w", height=42, corner_radius=8,
                                font=("Arial", 13, "bold"), fg_color="transparent", hover_color="#2a2d32",
                                command=lambda c=chave: self.navegar_para(c))
            btn.pack(fill="x", padx=12, pady=4)
            self.botoes_menu[chave] = btn

        rodape_side = ctk.CTkFrame(self.sidebar, fg_color="#222428", corner_radius=10)
        rodape_side.pack(side="bottom", fill="x", padx=12, pady=15)
        ctk.CTkLabel(rodape_side, text=f"👤 ID {self.usuario_logado['id']} • {self.usuario_logado['nome']}", font=("Arial", 12, "bold")).pack(pady=(10, 4), padx=8)
        ctk.CTkButton(rodape_side, text="Sair / Trocar Operador", height=30, fg_color="#8b2626", hover_color="#6e1b1b", command=self.mostrar_tela_login).pack(fill="x", padx=10, pady=(4, 10))

        direita = ctk.CTkFrame(self, fg_color="transparent")
        direita.pack(side="right", fill="both", expand=True)

        top_bar = ctk.CTkFrame(direita, height=62, corner_radius=0, fg_color="#1e2022")
        top_bar.pack(side="top", fill="x")
        top_bar.pack_propagate(False)

        ctk.CTkLabel(top_bar, text="🏢 Empresa Ativa:", font=("Arial", 12, "bold")).pack(side="left", padx=(16, 6))
        self.combo_empresa = ctk.CTkComboBox(top_bar, width=430, height=34, values=["Carregando..."], command=self._ao_trocar_empresa)
        self.combo_empresa.pack(side="left", padx=4)

        ctk.CTkLabel(top_bar, text="📅 Competência:", font=("Arial", 12, "bold")).pack(side="left", padx=(20, 6))
        self.combo_periodo = ctk.CTkComboBox(top_bar, width=130, height=34, values=["Todas"], command=lambda _: self.atualizar_tela_ativa())
        self.combo_periodo.pack(side="left", padx=4)

        self.area_conteudo = ctk.CTkFrame(direita, fg_color="transparent")
        self.area_conteudo.pack(fill="both", expand=True, padx=16, pady=14)

        self._carregar_empresas()
        self.navegar_para("apuracao")
        self._ultima_versao_banco = obter_versao_banco()
        self.after(2000, self._verificar_sincronia_janelas)


    def navegar_para(self, chave_tela):
        self.tela_atual = chave_tela
        for k, btn in self.botoes_menu.items():
            btn.configure(fg_color="#1f538d" if k == chave_tela else "transparent")
        for w in self.area_conteudo.winfo_children():
            w.destroy()
        telas = {
            "apuracao": self._tela_apuracao,
            "importar": self._tela_importar,
            "notas": self._tela_notas,
            "produtor_rural": lambda: montar_tela_produtor_rural(self.area_conteudo, self.empresa_ativa, self.combo_periodo.get()),
            "relatorios": lambda: montar_tela_relatorios(self.area_conteudo, self.empresa_ativa),
            "fechamento": lambda: montar_tela_fechamento(self.area_conteudo, self.empresa_ativa, self.usuario_logado, self.combo_periodo.get()),
            "saneamento": lambda: montar_tela_saneamento(self.area_conteudo, self.empresa_ativa, self.usuario_logado),
            "regras": lambda: montar_tela_regras(self.area_conteudo, self.empresa_ativa, self.usuario_logado),
            "gerar_sped": lambda: montar_tela_gerar_sped(self.area_conteudo, self.empresa_ativa, self.combo_periodo.get()),
            "cadastros": self._tela_cadastros,
            "empresas": self._tela_empresas
        }

        telas[chave_tela]()

    def atualizar_tela_ativa(self):
        if self.tela_atual:
            self.navegar_para(self.tela_atual)

    def _verificar_sincronia_janelas(self):
        if not self.winfo_exists():
            return
        versao_atual = obter_versao_banco()
        if versao_atual != getattr(self, "_ultima_versao_banco", versao_atual):
            self._ultima_versao_banco = versao_atual
            self._atualizar_periodos_disponiveis()
            if getattr(self, "tela_atual", "") in ("apuracao", "notas", "fechamento", "cadastros"):
                self.atualizar_tela_ativa()
        self.after(2000, self._verificar_sincronia_janelas)

    def _carregar_empresas(self):
        conn = conectar()
        empresas = conn.execute("SELECT * FROM empresas ORDER BY codigo_interno").fetchall()
        conn.close()
        self.mapa_empresas.clear()
        if not empresas:
            self.empresa_ativa = None
            self.combo_empresa.configure(values=["Nenhuma empresa cadastrada — Cadastre no menu Empresas"])
            self.combo_empresa.set("Nenhuma empresa cadastrada — Cadastre no menu Empresas")
        else:
            lista = []
            for e in empresas:
                d = dict(e)
                label = f"[{d['codigo_interno']}] {d['razao_social']} • CNPJ: {d['cnpj']}"
                self.mapa_empresas[label] = d
                lista.append(label)
            self.combo_empresa.configure(values=lista)
            self.combo_empresa.set(lista[0])
            self.empresa_ativa = self.mapa_empresas[lista[0]]
            self._atualizar_periodos_disponiveis()

    def _ao_trocar_empresa(self, escolha):
        self.empresa_ativa = self.mapa_empresas.get(escolha)
        self._atualizar_periodos_disponiveis()
        self.atualizar_tela_ativa()

    def _atualizar_periodos_disponiveis(self):
        if not self.empresa_ativa:
            return
        conn = conectar()
        rows = conn.execute("SELECT DISTINCT substr(data_emissao, 1, 7) AS mes FROM notas_fiscais WHERE empresa_cnpj = ? AND data_emissao != '' ORDER BY mes DESC", (self.empresa_ativa['cnpj'],)).fetchall()
        conn.close()
        periodos = ["Todas"] + [r['mes'] for r in rows if r['mes']]
        self.combo_periodo.configure(values=periodos)
        if self.combo_periodo.get() not in periodos:
            self.combo_periodo.set("Todas")

    def _filtro_sql_periodo(self):
        p = self.combo_periodo.get()
        return (" AND substr(nf.data_emissao, 1, 7) = ? ", [p]) if (p and p != "Todas") else ("", [])

    def _tela_apuracao(self):
        if not self.empresa_ativa:
            ctk.CTkLabel(self.area_conteudo, text="⚠️ Cadastre ou marque uma empresa no topo para iniciar.", font=("Arial", 16)).pack(pady=50)
            return
        topo = ctk.CTkFrame(self.area_conteudo, fg_color="transparent")
        topo.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(topo, text=f"Resumo de Apuração • {self.empresa_ativa['razao_social']}", font=("Arial", 20, "bold")).pack(side="left")
        ctk.CTkButton(topo, text="📥 Exportar Resumo Excel (.xlsx)", fg_color="#2f855a", hover_color="#276749", command=self._exportar_excel_apuracao).pack(side="right")

        extra_sql, extra_params = self._filtro_sql_periodo()
        conn = conectar()
        rows = conn.execute(f"SELECT nf.tipo_operacao, it.cfop_escriturado, SUM(it.v_prod) AS v_prod, SUM(it.v_bc_icms) AS bc_icms, SUM(it.v_icms) AS v_icms, SUM(it.v_pis) AS v_pis, SUM(it.v_cofins) AS v_cofins FROM notas_itens it JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso WHERE nf.empresa_cnpj = ? {extra_sql} GROUP BY nf.tipo_operacao, it.cfop_escriturado ORDER BY nf.tipo_operacao, it.cfop_escriturado", [self.empresa_ativa['cnpj']] + extra_params).fetchall()
        conn.close()

        tot_ent = sum(r['v_prod'] for r in rows if r['tipo_operacao'] == 'ENTRADA')
        tot_sai = sum(r['v_prod'] for r in rows if r['tipo_operacao'] == 'SAIDA')
        icms_cred = sum(r['v_icms'] for r in rows if r['tipo_operacao'] == 'ENTRADA')
        icms_deb = sum(r['v_icms'] for r in rows if r['tipo_operacao'] == 'SAIDA')
        pis_cof_sai = sum((r['v_pis'] + r['v_cofins']) for r in rows if r['tipo_operacao'] == 'SAIDA')

        cards = ctk.CTkFrame(self.area_conteudo, fg_color="transparent")
        cards.pack(fill="x", pady=6)
        self._criar_card(cards, "ENTRADAS (COMPRAS)", f"R$ {tot_ent:,.2f}", f"Crédito ICMS: R$ {icms_cred:,.2f}", "#2b6cb0")
        self._criar_card(cards, "SAÍDAS (VENDAS)", f"R$ {tot_sai:,.2f}", f"Débito ICMS: R$ {icms_deb:,.2f}", "#2f855a")
        saldo_icms = icms_deb - icms_cred
        self._criar_card(cards, "APURAÇÃO ICMS", f"R$ {abs(saldo_icms):,.2f}", "ICMS a Recolher" if saldo_icms >= 0 else "Saldo Credor ICMS", "#b7791f")
        self._criar_card(cards, "PIS + COFINS (SAÍDAS)", f"R$ {pis_cof_sai:,.2f}", "Apuração sobre faturamento", "#805ad5")

        ctk.CTkLabel(self.area_conteudo, text="Demonstrativo por CFOP (Entradas e Saídas)", font=("Arial", 14, "bold")).pack(anchor="w", pady=(14, 6))
        cols = ("op", "cfop", "v_prod", "bc_icms", "v_icms", "v_pis", "v_cofins")
        tree = ttk.Treeview(self.area_conteudo, columns=cols, show="headings")
        for c, h in zip(cols, ["Operação", "CFOP", "Valor Contábil", "Base ICMS", "Valor ICMS", "Valor PIS", "Valor COFINS"]):
            tree.heading(c, text=h)
            tree.column(c, width=155, anchor="center")
        tree.pack(fill="both", expand=True)

        self.dados_apuracao_atual = []
        for r in rows:
            tree.insert("", "end", values=(r['tipo_operacao'], r['cfop_escriturado'], f"{r['v_prod']:.2f}", f"{r['bc_icms']:.2f}", f"{r['v_icms']:.2f}", f"{r['v_pis']:.2f}", f"{r['v_cofins']:.2f}"))
            self.dados_apuracao_atual.append(dict(r))

    def _criar_card(self, parent, titulo, valor_principal, subtitulo, cor_borda):
        card = ctk.CTkFrame(parent, fg_color="#1e2022", corner_radius=12, border_width=2, border_color=cor_borda)
        card.pack(side="left", fill="x", expand=True, padx=6)
        ctk.CTkLabel(card, text=titulo, font=("Arial", 11, "bold"), text_color="gray").pack(anchor="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(card, text=valor_principal, font=("Arial", 20, "bold")).pack(anchor="w", padx=14, pady=2)
        ctk.CTkLabel(card, text=subtitulo, font=("Arial", 11), text_color="#a0aec0").pack(anchor="w", padx=14, pady=(2, 10))

    def _exportar_excel_apuracao(self):
        if not getattr(self, "dados_apuracao_atual", None):
            messagebox.showwarning("Aviso", "Não há dados na tela para exportar.")
            return
        caminho = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=f"Apuracao_{self.empresa_ativa['cnpj']}.xlsx", filetypes=[("Planilha Excel", "*.xlsx")])
        if caminho:
            pd.DataFrame(self.dados_apuracao_atual).to_excel(caminho, index=False)
            messagebox.showinfo("Exportado", f"Planilha salva em:\n{caminho}")

    def _tela_importar(self):
        if not self.empresa_ativa:
            ctk.CTkLabel(self.area_conteudo, text="🔒 BLOQUEADO: Selecione uma empresa no topo antes de importar.", font=("Arial", 16, "bold"), text_color="#fc8181").pack(pady=50)
            return
        ctk.CTkLabel(self.area_conteudo, text="Central de Importação Fiscal", font=("Arial", 20, "bold")).pack(anchor="w", pady=(0, 12))
        grid = ctk.CTkFrame(self.area_conteudo, fg_color="transparent")
        grid.pack(fill="x", pady=6)

        c1 = ctk.CTkFrame(grid, fg_color="#1e2022", corner_radius=12)
        c1.pack(side="left", fill="both", expand=True, padx=6)
        ctk.CTkLabel(c1, text="📥 XMLs de Entrada", font=("Arial", 16, "bold"), text_color="#63b3ed").pack(pady=(18, 6))
        chk_ent = ctk.CTkCheckBox(c1, text="Validar CNPJ de Entrada")
        chk_ent.select()
        chk_ent.pack(pady=12)
        ctk.CTkButton(c1, text="Selecionar XMLs Entrada", height=38, command=lambda: self._executar_importacao_xml("ENTRADA", bool(chk_ent.get()))).pack(pady=(6, 20))

        c2 = ctk.CTkFrame(grid, fg_color="#1e2022", corner_radius=12)
        c2.pack(side="left", fill="both", expand=True, padx=6)
        ctk.CTkLabel(c2, text="📤 XMLs de Saída", font=("Arial", 16, "bold"), text_color="#68d391").pack(pady=(18, 6))
        chk_sai = ctk.CTkCheckBox(c2, text="Validar CNPJ de Saída")
        chk_sai.select()
        chk_sai.pack(pady=12)
        ctk.CTkButton(c2, text="Selecionar XMLs Saída", height=38, fg_color="#2f855a", hover_color="#276749", command=lambda: self._executar_importacao_xml("SAIDA", bool(chk_sai.get()))).pack(pady=(6, 20))

        c3 = ctk.CTkFrame(grid, fg_color="#1e2022", corner_radius=12)
        c3.pack(side="left", fill="both", expand=True, padx=6)
        ctk.CTkLabel(c3, text="📄 SPED Fiscal (.txt)", font=("Arial", 16, "bold"), text_color="#f6ad55").pack(pady=(18, 6))
        chk_sp_e = ctk.CTkCheckBox(c3, text="Importar Entradas")
        chk_sp_e.select()
        chk_sp_e.pack(pady=4)
        chk_sp_s = ctk.CTkCheckBox(c3, text="Importar Saídas")
        chk_sp_s.select()
        chk_sp_s.pack(pady=4)
        ctk.CTkButton(c3, text="Selecionar Arquivo SPED", height=38, fg_color="#b7791f", hover_color="#975a16", command=lambda: self._executar_importacao_sped(bool(chk_sp_e.get()), bool(chk_sp_s.get()))).pack(pady=(12, 20))

        ctk.CTkLabel(self.area_conteudo, text="Log de Processamento:", font=("Arial", 13, "bold")).pack(anchor="w", pady=(14, 4))
        self.txt_log = ctk.CTkTextbox(self.area_conteudo, height=220, font=("Consolas", 11))
        self.txt_log.pack(fill="both", expand=True)

    def _executar_importacao_xml(self, tipo, verificar):
        caminhos = filedialog.askopenfilenames(title=f"XMLs de {tipo}", filetypes=[("Arquivos XML", "*.xml")])
        if not caminhos:
            return
        arqs = [open(c, "rb") for c in caminhos]
        try:
            imp, dup, ign, logs = importar_arquivos_upload(arqs, self.empresa_ativa['codigo_interno'], self.usuario_logado['id'], tipo, verificar)
            self.txt_log.insert("end", f"\n>>> [{tipo}] Importados: {imp} | Duplicados: {dup} | Ignorados: {ign}\n")
            for l in logs:
                self.txt_log.insert("end", f"    {l}\n")
            self._atualizar_periodos_disponiveis()
            messagebox.showinfo("Concluído", f"Importação ({tipo}) finalizada!\nImportados: {imp} | Ignorados: {ign}")
        finally:
            for a in arqs:
                a.close()

    def _executar_importacao_sped(self, imp_e, imp_s):
        caminho = filedialog.askopenfilename(title="Selecione o SPED Fiscal", filetypes=[("Texto SPED", "*.txt")])
        if not caminho:
            return
        try:
            q_part, q_prod, q_notas = importar_sped_fiscal(caminho, self.empresa_ativa['codigo_interno'], self.usuario_logado['id'], imp_e, imp_s)
            self.txt_log.insert("end", f"\n>>> [SPED] {os.path.basename(caminho)}: {q_part} participantes | {q_prod} produtos | {q_notas} notas.\n")
            self._atualizar_periodos_disponiveis()
            messagebox.showinfo("Sucesso", f"SPED importado!\nNotas: {q_notas} | Produtos: {q_prod} | Participantes: {q_part}")
        except Exception as e:
            messagebox.showerror("Erro no SPED", str(e))

    def _tela_notas(self):
        if not self.empresa_ativa:
            ctk.CTkLabel(self.area_conteudo, text="⚠️ Selecione uma empresa primeiro.", font=("Arial", 16)).pack(pady=50)
            return

        topo = ctk.CTkFrame(self.area_conteudo, fg_color="transparent")
        topo.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(topo, text="Auditoria de Notas Fiscais", font=("Arial", 20, "bold")).pack(side="left")

        operacao_selecionada = ctk.StringVar(value="ENTRADA")
        seg_operacao = ctk.CTkSegmentedButton(
            topo,
            values=["📥 ENTRADA", "📤 SAIDA"],
            variable=operacao_selecionada,
            font=("Arial", 13, "bold"),
            selected_color="#1f538d",
            command=lambda _: ao_mudar_nota()
        )
        seg_operacao.set("📥 ENTRADA")
        seg_operacao.pack(side="left", padx=20)

        def ao_mudar_nota():
            self._atualizar_periodos_disponiveis()
            carregar_notas()

        def abrir_selecionada():
            sel = tree_nf.selection()
            if not sel:
                messagebox.showwarning("Atenção", "Selecione uma nota fiscal na tabela primeiro.")
                return
            chave = str(tree_nf.item(sel[0])["values"][0])
            abrir_ficha_auditavel_nota(self, chave, self.usuario_logado["id"], ao_mudar_nota)

        def nova_nota():
            pop = ctk.CTkToplevel(self)
            pop.title("Nova Nota Manual")
            pop.geometry("420x460")
            op_padrao = "ENTRADA" if "ENTRADA" in seg_operacao.get() else "SAIDA"
            cmb_op = ctk.CTkComboBox(pop, width=320, values=["ENTRADA", "SAIDA"])
            cmb_op.set(op_padrao)
            cmb_op.pack(pady=6)
            e_mod = ctk.CTkEntry(pop, width=320, placeholder_text="Modelo (55 ou 65)")
            e_mod.insert(0, "55")
            e_mod.pack(pady=6)
            e_num = ctk.CTkEntry(pop, width=320, placeholder_text="Número NF")
            e_num.pack(pady=6)
            e_ser = ctk.CTkEntry(pop, width=320, placeholder_text="Série")
            e_ser.insert(0, "1")
            e_ser.pack(pady=6)
            e_dt = ctk.CTkEntry(pop, width=320, placeholder_text="Emissão (AAAA-MM-DD)")
            e_dt.insert(0, "2026-12-01")
            e_dt.pack(pady=6)
            e_part = ctk.CTkEntry(pop, width=320, placeholder_text="CPF/CNPJ Fornecedor ou Cliente")
            e_part.pack(pady=6)
            e_ch = ctk.CTkEntry(pop, width=320, placeholder_text="Chave 44 dígitos (opcional)")
            e_ch.pack(pady=6)
            cmb_s = ctk.CTkComboBox(pop, width=320, values=list(SITUACOES_NF.keys()))
            cmb_s.set("00 - Regular")
            cmb_s.pack(pady=6)

            def criar():
                if not e_num.get().strip():
                    messagebox.showwarning("Atenção", "Informe o número da nota.")
                    return
                try:
                    op_val = cmb_op.get()
                    mod_val = e_mod.get()
                    num_val = e_num.get()
                    ser_val = e_ser.get()
                    dt_val = e_dt.get()
                    part_val = e_part.get()
                    ch_val = e_ch.get()
                    sit_val = SITUACOES_NF[cmb_s.get()]

                    pop.destroy()
                    chave = criar_nota_manual(
                        self.empresa_ativa["cnpj"], self.usuario_logado["id"],
                        op_val, mod_val, num_val, ser_val,
                        dt_val, part_val, ch_val, sit_val,
                    )
                    seg_operacao.set("📥 ENTRADA" if op_val == "ENTRADA" else "📤 SAIDA")
                    ao_mudar_nota()
                    abrir_ficha_auditavel_nota(self, chave, self.usuario_logado["id"], ao_mudar_nota)
                except Exception as ex:
                    messagebox.showerror("Erro", str(ex))

            ctk.CTkButton(pop, text="Criar e Abrir Ficha", width=320, command=criar).pack(pady=12)
            self._destacar_modal(pop)

        def apagar_nota():
            sel = tree_nf.selection()
            if not sel:
                messagebox.showwarning("Atenção", "Selecione uma nota fiscal na tabela primeiro.")
                return
            valores = tree_nf.item(sel[0])["values"]
            chave = str(valores[0])
            num_nf = str(valores[3])
            if not messagebox.askyesno("Confirmar exclusão", f"Excluir a NF {num_nf} e todos os itens dela?"):
                return
            try:
                excluir_nota_fiscal(chave, self.usuario_logado["id"])
                ao_mudar_nota()
            except Exception as ex:
                messagebox.showerror("Erro", str(ex))

        ctk.CTkButton(topo, text="🔍 Auditar Nota", fg_color="#2b6cb0", width=130, command=abrir_selecionada).pack(side="right", padx=(6, 0))
        ctk.CTkButton(topo, text="+ Nova Nota", fg_color="#2f855a", width=115, command=nova_nota).pack(side="right", padx=(6, 0))
        ctk.CTkButton(topo, text="Excluir Nota", fg_color="#9b2c2c", width=110, command=apagar_nota).pack(side="right", padx=(6, 0))
        barra_perfil = ctk.CTkFrame(self.area_conteudo, fg_color="#182232", corner_radius=8, border_width=1, border_color="#2b6cb0")
        barra_perfil.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(barra_perfil, text="🏢 Perfil Fiscal da Empresa:", font=("Arial", 12, "bold"), text_color="#63b3ed").pack(side="left", padx=(12, 6), pady=8)
        cmb_perfil_aud = ctk.CTkComboBox(barra_perfil, width=320, values=PERFIS_EMPRESA)
        cmb_perfil_aud.pack(side="left", padx=(0, 12), pady=8)

        def rodar_auditoria_inteligente():
            comp_atual = self.combo_periodo.get()
            resultado = executar_auditoria_entradas(self.empresa_ativa["cnpj"], cmb_perfil_aud.get(), comp_atual)
            divs = resultado["divergencias"]

            pop = ctk.CTkToplevel(self)
            pop.title(f"Diagnóstico de Auditoria de Entradas • {cmb_perfil_aud.get()}")
            pop.geometry("1160x600")

            cab_pop = ctk.CTkFrame(pop, fg_color="#1e2022", corner_radius=10)
            cab_pop.pack(fill="x", padx=14, pady=10)

            tot_glosa = sum(d["icms_indevido"] for d in divs)
            alertas = []
            if resultado["saidas_carne_45"] > 0:
                alertas.append("⚠️ Saídas carne 4,5% (Dec. 62.647/17)")
            if resultado.get("tem_outorgado"):
                alertas.append("⚠️ Crédito Outorgado ativo (Art. 71/Anexo III)")
            if resultado.get("notas_sem_itens", 0) > 0:
                alertas.append(f"⚠️ {resultado['notas_sem_itens']} nota(s) sem produtos")
            txt_alertas = ("  |  " + " | ".join(alertas)) if alertas else ""

            ctk.CTkLabel(
                cab_pop,
                text=f"🤖 Auditoria de Entradas ({comp_atual}) — {resultado['total_itens_analisados']} itens analisados | {len(divs)} apontamentos{txt_alertas}",
                font=("Arial", 13, "bold"), text_color="#f6ad55" if divs else "#68d391"
            ).pack(anchor="w", padx=14, pady=(10, 4))

            ctk.CTkLabel(
                cab_pop,
                text=f"Total de Crédito de ICMS Indevido / A Estornar na Entrada: R$ {tot_glosa:,.2f}",
                font=("Arial", 15, "bold"), text_color="#fc8181" if tot_glosa > 0 else "#68d391"
            ).pack(anchor="w", padx=14, pady=(0, 10))

            cols_d = ("iid", "id", "nf", "emissao", "prod", "ncm", "cfop_at", "cfop_sug", "icms_ind", "motivo")
            tree_d = ttk.Treeview(pop, columns=cols_d, show="headings", displaycolumns=("id", "nf", "emissao", "prod", "ncm", "cfop_at", "cfop_sug", "icms_ind", "motivo"))
            headers_d = ["IID", "ID Item", "NF", "Emissão", "Produto", "NCM", "CFOP Atual", "CFOP Sug.", "Créd. Indevido", "Regra Fiscal / Inconsistência"]
            widths_d = [0, 55, 65, 85, 200, 75, 75, 75, 100, 380]
            for c, h, w in zip(cols_d, headers_d, widths_d):
                tree_d.heading(c, text=h)
                tree_d.column(c, width=w, anchor="center" if c != "motivo" else "w")
            tree_d.pack(fill="both", expand=True, padx=14, pady=6)

            mapa_divs = {}
            for idx_d, d in enumerate(divs):
                iid_str = f"div_{idx_d}"
                mapa_divs[iid_str] = d
                tree_d.insert("", "end", iid=iid_str, values=(
                    iid_str, d["item_id"], d["nf"], d["emissao"], d["produto"], d["ncm"],
                    d["cfop_atual"], d["cfop_sugerido"], f"R$ {d['icms_indevido']:.2f}", d["motivo"]
                ))

            def corrigir_selecionados():
                sels = tree_d.selection()
                if not sels:
                    messagebox.showwarning("Atenção", "Selecione uma ou mais linhas na tabela (use Ctrl ou Shift) para corrigir.")
                    return
                if not messagebox.askyesno("Confirmar Correção Auditada", f"Aplicar a correção nos {len(sels)} apontamentos selecionados?"):
                    return
                for iid_sel in sels:
                    reg = mapa_divs[iid_sel]
                    if reg["item_id"] == 0:
                        abrir_ficha_auditavel_nota(self, reg["chave_acesso"], self.usuario_logado["id"], ao_mudar_nota)
                        continue
                    alterar_item_nota(
                        item_id=reg["item_id"],
                        usuario_id=self.usuario_logado["id"],
                        novo_cfop=reg["cfop_sugerido"],
                        novo_cst_icms=reg["cst_sugerido"],
                        nova_bc_icms=0.0 if reg["icms_indevido"] > 0 else None,
                        nova_aliq_icms=0.0 if reg["icms_indevido"] > 0 else None,
                        novo_v_icms=0.0 if reg["icms_indevido"] > 0 else None,
                    )
                    tree_d.delete(iid_sel)
                ao_mudar_nota()
                messagebox.showinfo("Auditado", "Correções aplicadas com sucesso! Dashboard e Apuração recalculados.")

            btns_pop = ctk.CTkFrame(pop, fg_color="transparent")
            btns_pop.pack(fill="x", padx=14, pady=10)
            ctk.CTkButton(btns_pop, text="⚡ Corrigir Selecionados (Glosar Crédito / Abrir Nota Vazia)",
                          fg_color="#2f855a", height=36, command=corrigir_selecionados).pack(side="left")
            ctk.CTkLabel(btns_pop, text="💡 Dica: Segure Ctrl ou Shift para selecionar vários itens.", text_color="gray").pack(side="right")

            self._destacar_modal(pop)

        ctk.CTkButton(barra_perfil, text="🤖 Auditar Entradas pelo Perfil", fg_color="#6b46c1", hover_color="#553c9a",
                      font=("Arial", 12, "bold"), command=rodar_auditoria_inteligente).pack(side="left", padx=6, pady=8)


        barra_filtros = ctk.CTkFrame(self.area_conteudo, fg_color="#1e2022", corner_radius=8)
        barra_filtros.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(barra_filtros, text="De:", font=("Arial", 11)).pack(side="left", padx=(10, 4), pady=8)
        f_dt_ini = ctk.CTkEntry(barra_filtros, width=95, placeholder_text="AAAA-MM-DD")
        f_dt_ini.pack(side="left", padx=(0, 8), pady=8)

        ctk.CTkLabel(barra_filtros, text="Até:", font=("Arial", 11)).pack(side="left", padx=(4, 4), pady=8)
        f_dt_fim = ctk.CTkEntry(barra_filtros, width=95, placeholder_text="AAAA-MM-DD")
        f_dt_fim.pack(side="left", padx=(0, 8), pady=8)

        ctk.CTkLabel(barra_filtros, text="CPF/CNPJ:", font=("Arial", 11)).pack(side="left", padx=(4, 4), pady=8)
        f_part = ctk.CTkEntry(barra_filtros, width=135, placeholder_text="Forn./Cliente")
        f_part.pack(side="left", padx=(0, 8), pady=8)

        ctk.CTkLabel(barra_filtros, text="Modelo:", font=("Arial", 11)).pack(side="left", padx=(4, 4), pady=8)
        f_mod = ctk.CTkComboBox(barra_filtros, width=85, values=["Todos", "55", "65"], command=lambda _: carregar_notas())
        f_mod.pack(side="left", padx=(0, 8), pady=8)

        ent_busca = ctk.CTkEntry(barra_filtros, width=170, placeholder_text="🔍 Busca rápida...")
        ent_busca.pack(side="left", padx=(4, 8), pady=8)

        def limpar_filtros():
            f_dt_ini.delete(0, "end")
            f_dt_fim.delete(0, "end")
            f_part.delete(0, "end")
            f_mod.set("Todos")
            ent_busca.delete(0, "end")
            carregar_notas()

        ctk.CTkButton(barra_filtros, text="Filtrar", width=75, command=lambda: carregar_notas()).pack(side="left", padx=4, pady=8)
        ctk.CTkButton(barra_filtros, text="Limpar", width=70, fg_color="gray30", command=limpar_filtros).pack(side="left", padx=4, pady=8)

        ctk.CTkLabel(self.area_conteudo, text="💡 Clique no cabeçalho de qualquer coluna para ordenar (▲/▼) ou dê duplo clique na linha para auditar.",
                     text_color="#63b3ed", font=("Arial", 11)).pack(anchor="w", pady=(0, 4))

        cols = ("chave", "sit", "mod", "nf", "emissao", "part", "total", "usr_imp", "dt_imp", "usr_alt", "dt_alt")
        headers = ["Chave Acesso", "Sit.", "Mod", "Número", "Emissão", "CPF/CNPJ Part.", "Valor Total", "Usr Imp", "Data Imp", "Usr Alt", "Data Alt"]
        widths = [180, 45, 45, 75, 85, 115, 95, 60, 125, 60, 125]

        tree_nf = ttk.Treeview(self.area_conteudo, columns=cols, show="headings")
        ordem_coluna = {"col": "emissao", "reverso": True}

        def ordenar_por_coluna(col_clicada):
            if ordem_coluna["col"] == col_clicada:
                ordem_coluna["reverso"] = not ordem_coluna["reverso"]
            else:
                ordem_coluna["col"] = col_clicada
                ordem_coluna["reverso"] = False

            for c, h in zip(cols, headers):
                seta = (" ▼" if ordem_coluna["reverso"] else " ▲") if c == col_clicada else ""
                tree_nf.heading(c, text=h + seta)

            itens_atuais = [(tree_nf.set(k, col_clicada), k) for k in tree_nf.get_children("")]

            def chave_ordenacao(par):
                val = par[0]
                if col_clicada in ("total", "nf", "mod"):
                    try:
                        return float(str(val).replace(",", "."))
                    except ValueError:
                        return 0.0
                return str(val).lower()

            itens_atuais.sort(key=chave_ordenacao, reverse=ordem_coluna["reverso"])
            for idx, (_, k) in enumerate(itens_atuais):
                tree_nf.move(k, "", idx)

        for c, h, w in zip(cols, headers, widths):
            tree_nf.heading(c, text=h, command=lambda col_c=c: ordenar_por_coluna(col_c))
            tree_nf.column(c, width=w, anchor="center")
            tree_nf.configure(height=9)
        tree_nf.pack(fill="both", expand=True)

        painel_prev = ctk.CTkFrame(self.area_conteudo, fg_color="#182232", corner_radius=8, border_width=1, border_color="#2b6cb0")
        painel_prev.pack(fill="x", pady=(8, 0))

        lbl_prev_titulo = ctk.CTkLabel(
            painel_prev,
            text="👁️ Pré-visualização dos Itens (Selecione uma nota acima para conferir sem abrir)",
            font=("Arial", 12, "bold"), text_color="#63b3ed"
        )
        lbl_prev_titulo.pack(anchor="w", padx=12, pady=(6, 4))

        cols_prev = ("id", "item", "cod", "prod", "cfop", "cst", "qtd", "v_prod", "bc", "aliq", "v_icms", "cst_pis", "v_pis", "cst_cof", "v_cof")
        headers_prev = ["ID", "Item", "Cód.", "Produto", "CFOP", "CST", "Qtd", "V. Prod.", "Base ICMS", "Alíq %", "V. ICMS", "CST PIS", "V. PIS", "CST COF", "V. COF."]
        widths_prev = [45, 42, 85, 220, 60, 50, 55, 80, 80, 55, 75, 60, 65, 60, 70]

        tree_prev = ttk.Treeview(painel_prev, columns=cols_prev, show="headings", height=5)
        for c, h, w in zip(cols_prev, headers_prev, widths_prev):
            tree_prev.heading(c, text=h)
            tree_prev.column(c, width=w, anchor="center" if c != "prod" else "w")
        tree_prev.pack(fill="x", padx=10, pady=(0, 8))

        def ao_selecionar_nota_preview(_event=None):
            for i in tree_prev.get_children():
                tree_prev.delete(i)
            sel = tree_nf.selection()
            if not sel:
                lbl_prev_titulo.configure(text="👁️ Pré-visualização dos Itens (Selecione uma nota acima)")
                return
            vals = tree_nf.item(sel[0])["values"]
            chave_sel = str(vals[0])
            num_nf_sel = str(vals[3])

            conn_p = conectar()
            itens_p = conn_p.execute("""
            SELECT it.id, it.num_item, it.codigo_produto,
                   COALESCE((SELECT descricao FROM produtos WHERE codigo_produto = it.codigo_produto AND empresa_cnpj = ? LIMIT 1), it.codigo_produto) AS desc_prod,
                   it.cfop_escriturado, it.cst_icms, COALESCE(it.quantidade, 1.0) AS qtd,
                   it.v_prod, it.v_bc_icms, it.p_icms, it.v_icms,
                   it.cst_pis, it.v_pis, it.cst_cofins, it.v_cofins
            FROM notas_itens it
            WHERE it.chave_acesso = ?
            ORDER BY it.num_item, it.id
            """, (self.empresa_ativa["cnpj"], chave_sel)).fetchall()
            conn_p.close()

            lbl_prev_titulo.configure(text=f"👁️ Pré-visualização Rápida • NF {num_nf_sel} ({len(itens_p)} itens)")
            for it in itens_p:
                tree_prev.insert("", "end", values=(
                    it["id"], it["num_item"], it["codigo_produto"], str(it["desc_prod"])[:38],
                    it["cfop_escriturado"], it["cst_icms"], f"{it['qtd']:.2f}",
                    f"{it['v_prod']:.2f}", f"{it['v_bc_icms']:.2f}", f"{it['p_icms']:.2f}",
                    f"{it['v_icms']:.2f}", it["cst_pis"], f"{it['v_pis']:.2f}",
                    it["cst_cofins"], f"{it['v_cofins']:.2f}"
                ))

        tree_nf.bind("<<TreeviewSelect>>", ao_selecionar_nota_preview)

        def carregar_notas():
            for i in tree_nf.get_children():
                tree_nf.delete(i)

            op_atual = "ENTRADA" if "ENTRADA" in seg_operacao.get() else "SAIDA"
            extra_sql, extra_params = self._filtro_sql_periodo()
            sql_cond = ["nf.empresa_cnpj = ?", "nf.tipo_operacao = ?"]
            params = [self.empresa_ativa["cnpj"], op_atual]

            if f_dt_ini.get().strip():
                sql_cond.append("nf.data_emissao >= ?")
                params.append(f_dt_ini.get().strip())
            if f_dt_fim.get().strip():
                sql_cond.append("nf.data_emissao <= ?")
                params.append(f_dt_fim.get().strip())
            if f_part.get().strip():
                sql_cond.append("nf.participante_cnpj LIKE ?")
                params.append(f"%{limpar_numeros(f_part.get())}%")

            if f_mod.get() != "Todos":
                sql_cond.append("nf.modelo = ?")
                params.append(f_mod.get())

            conn = conectar()
            rows = conn.execute(f"""
            SELECT nf.chave_acesso, COALESCE(nf.cod_sit, '00') AS sit, nf.modelo, nf.numero, nf.data_emissao,
                   nf.participante_cnpj, nf.valor_total, nf.usuario_importacao_id, nf.data_importacao,
                                      COALESCE(nf.usuario_alteracao_id, '-') AS usr_alt, COALESCE(nf.data_alteracao, '-') AS dt_alt
            FROM notas_fiscais nf
            WHERE {" AND ".join(sql_cond)} {extra_sql}
            ORDER BY nf.data_emissao DESC, nf.numero DESC
            """, params + extra_params).fetchall()
            conn.close()

            termo = ent_busca.get().strip().lower()
            for r in rows:
                linha = (r["chave_acesso"], r["sit"], r["modelo"], r["numero"], r["data_emissao"],
                         r["participante_cnpj"] or "-", f"{r['valor_total']:.2f}",
                         r["usuario_importacao_id"], r["data_importacao"], r["usr_alt"], r["dt_alt"])
                if not termo or any(termo in str(v).lower() for v in linha):
                    tree_nf.insert("", "end", values=linha)

        ent_busca.bind("<KeyRelease>", lambda _: carregar_notas())
        tree_nf.bind("<Double-1>", lambda _: abrir_selecionada())
        carregar_notas()




    def _tela_cadastros(self):
        if not self.empresa_ativa:
            return
        tabs = ctk.CTkTabview(self.area_conteudo)
        tabs.pack(fill="both", expand=True)
        t_prod = tabs.add("📦 Produtos (Duplo clique para classificar)")
        t_part = tabs.add("🤝 Clientes e Fornecedores")
        cols_p = ("id", "origem", "codigo", "descricao", "ncm", "finalidade")
        tree_p = ttk.Treeview(t_prod, columns=cols_p, show="headings")
        for c, h, w in zip(cols_p, ["ID", "CNPJ Origem", "Código", "Descrição", "NCM", "Finalidade Fiscal"], [50, 140, 110, 340, 100, 160]):
            tree_p.heading(c, text=h)
            tree_p.column(c, width=w, anchor="center")
        tree_p.pack(fill="both", expand=True, padx=6, pady=6)

        def carregar_prods():
            for i in tree_p.get_children():
                tree_p.delete(i)
            conn = conectar()
            for p in conn.execute("SELECT * FROM produtos WHERE empresa_cnpj = ?", (self.empresa_ativa['cnpj'],)).fetchall():
                tree_p.insert("", "end", values=(p['id'], p['participante_cnpj'], p['codigo_produto'], p['descricao'], p['ncm'], p['finalidade']))
            conn.close()

        def editar_finalidade(_event):
            sel = tree_p.selection()
            if not sel:
                return
            vals = tree_p.item(sel[0])['values']
            modal = ctk.CTkToplevel(self)
            modal.title("Classificar Produto")
            modal.geometry("380x240")
            ctk.CTkLabel(modal, text=str(vals[3])[:40], font=("Arial", 14, "bold")).pack(pady=(20, 6))
            cmb = ctk.CTkComboBox(modal, width=260, values=["REVENDA", "USO_CONSUMO", "ATIVO_IMOBILIZADO", "MATERIA_PRIMA"])
            cmb.set(vals[5])
            cmb.pack(pady=8)

            def salvar_fin():
                conn = conectar()
                conn.execute("UPDATE produtos SET finalidade = ? WHERE id = ?", (cmb.get(), int(vals[0])))
                conn.commit()
                conn.close()
                modal.destroy()
                carregar_prods()

            ctk.CTkButton(modal, text="Salvar Classificação", width=260, command=salvar_fin).pack(pady=14)
            self._destacar_modal(modal)

        tree_p.bind("<Double-1>", editar_finalidade)
        carregar_prods()

        cols_pt = ("cod", "cnpj", "nome", "uf", "ie")
        tree_pt = ttk.Treeview(t_part, columns=cols_pt, show="headings")
        for c, h, w in zip(cols_pt, ["Cód. SPED", "CNPJ / CPF", "Razão Social", "UF", "Inscr. Estadual"], [100, 160, 380, 70, 150]):
            tree_pt.heading(c, text=h)
            tree_pt.column(c, width=w, anchor="center")
        tree_pt.pack(fill="both", expand=True, padx=6, pady=6)
        conn = conectar()
        for pt in conn.execute("SELECT * FROM participantes WHERE empresa_cnpj = ?", (self.empresa_ativa['cnpj'],)).fetchall():
            tree_pt.insert("", "end", values=(pt['codigo_participante'] or '-', pt['cnpj_cpf'], pt['nome'], pt['uf'] or '-', pt['ie'] or '-'))
        conn.close()

    def _tela_empresas(self):
        ctk.CTkLabel(self.area_conteudo, text="Cadastro Manual de Empresas", font=("Arial", 20, "bold")).pack(anchor="w", pady=(0, 12))
        form = ctk.CTkFrame(self.area_conteudo, fg_color="#1e2022", corner_radius=12)
        form.pack(fill="x", pady=6, padx=4)
        ctk.CTkLabel(form, text="Código Interno*:").grid(row=0, column=0, padx=14, pady=12, sticky="e")
        e_cod = ctk.CTkEntry(form, width=120)
        e_cod.grid(row=0, column=1, padx=8, pady=12, sticky="w")
        ctk.CTkLabel(form, text="CNPJ*:").grid(row=0, column=2, padx=14, pady=12, sticky="e")
        e_cnpj = ctk.CTkEntry(form, width=220)
        e_cnpj.grid(row=0, column=3, padx=8, pady=12, sticky="w")
        ctk.CTkLabel(form, text="Razão Social*:").grid(row=1, column=0, padx=14, pady=10, sticky="e")
        e_razao = ctk.CTkEntry(form, width=320)
        e_razao.grid(row=1, column=1, padx=8, pady=10, sticky="w")
        ctk.CTkLabel(form, text="Nome Fantasia:").grid(row=1, column=2, padx=14, pady=10, sticky="e")
        e_fant = ctk.CTkEntry(form, width=220)
        e_fant.grid(row=1, column=3, padx=8, pady=10, sticky="w")
        ctk.CTkLabel(form, text="Inscr. Estadual:").grid(row=2, column=0, padx=14, pady=10, sticky="e")
        e_ie = ctk.CTkEntry(form, width=180)
        e_ie.grid(row=2, column=1, padx=8, pady=10, sticky="w")
        ctk.CTkLabel(form, text="UF / Regime:").grid(row=2, column=2, padx=14, pady=10, sticky="e")
        box = ctk.CTkFrame(form, fg_color="transparent")
        box.grid(row=2, column=3, padx=8, pady=10, sticky="w")
        cmb_uf = ctk.CTkComboBox(box, width=80, values=["SP", "MG", "RJ", "PR", "SC", "RS", "ES", "BA", "GO", "MT", "MS", "DF"])
        cmb_uf.pack(side="left", padx=(0, 8))
        cmb_reg = ctk.CTkComboBox(box, width=160, values=["Lucro Presumido", "Lucro Real", "Simples Nacional"])
        cmb_reg.pack(side="left")

        def salvar():
            try:
                cadastrar_empresa(e_cod.get(), e_cnpj.get(), e_razao.get(), e_fant.get(), e_ie.get(), cmb_uf.get(), cmb_reg.get())
                self._carregar_empresas()
                self.atualizar_tela_ativa()
                messagebox.showinfo("Sucesso", "Empresa cadastrada e selecionada no topo!")
            except Exception as ex:
                messagebox.showerror("Erro", str(ex))

        ctk.CTkButton(form, text="💾 Salvar Empresa", height=38, width=220, command=salvar).grid(row=3, column=0, columnspan=4, pady=18)
        cols = ("cod", "cnpj", "ie", "razao", "fantasia", "uf", "regime")
        tree_e = ttk.Treeview(self.area_conteudo, columns=cols, show="headings", height=7)
        for c, h, w in zip(cols, ["Cód.", "CNPJ", "Inscr. Estadual", "Razão Social", "Nome Fantasia", "UF", "Regime"], [60, 140, 130, 280, 180, 55, 140]):
            tree_e.heading(c, text=h)
            tree_e.column(c, width=w, anchor="center")
        tree_e.pack(fill="both", expand=True)
        def preencher_empresa(_event):
            sel = tree_e.selection()
            if not sel:
                return
            v = tree_e.item(sel[0])["values"]
            for ent, val in ((e_cod, v[0]), (e_cnpj, v[1]), (e_ie, v[2]), (e_razao, v[3]), (e_fant, v[4])):
                ent.delete(0, "end")
                ent.insert(0, "" if val is None else str(val))
            cmb_uf.set(str(v[5]))
            cmb_reg.set(str(v[6]))

        tree_e.bind("<<TreeviewSelect>>", preencher_empresa)

        conn = conectar()
        for emp in conn.execute("SELECT * FROM empresas ORDER BY codigo_interno").fetchall():
            tree_e.insert("", "end", values=(emp['codigo_interno'], emp['cnpj'], emp['inscricao_estadual'], emp['razao_social'], emp['nome_fantasia'], emp['uf'], emp['regime_tributario']))
        conn.close()


if __name__ == "__main__":
    app = AuditorFiscalERP()
    app.mainloop()