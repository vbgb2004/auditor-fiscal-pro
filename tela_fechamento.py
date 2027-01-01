from tkinter import ttk, messagebox
from livro_apuracao import abrir_janela_impressao_apuracao

import customtkinter as ctk

from banco import (
    conectar, obter_dados_apuracao_mensal, salvar_fechamento_mensal,
    CODIGOS_AJUSTE_ICMS_SP, listar_ajustes_apuracao,
    adicionar_ajuste_apuracao, excluir_ajuste_apuracao, resumo_aliquotas_mes
)

def _num(val):
    txt = str(val or "").strip().replace(",", ".")
    return float(txt) if txt else 0.0

def montar_tela_fechamento(area_conteudo, empresa_ativa, usuario_logado, competencia_topo):
    if not empresa_ativa:
        ctk.CTkLabel(area_conteudo, text="⚠️ Selecione uma empresa no topo para acessar as apurações mensais.", font=("Arial", 16)).pack(pady=50)
        return

    topo = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    topo.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(topo, text=f"🔒 Apurações Mensais & Fechamento • {empresa_ativa['razao_social']}", font=("Arial", 20, "bold")).pack(side="left")

    corpo = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    corpo.pack(fill="both", expand=True)

    # ==========================================================================
    # PAINEL ESQUERDO: TODOS OS PERÍODOS APURADOS (MÊS/ANO)
    # ==========================================================================
    col_esq = ctk.CTkFrame(corpo, width=320, fg_color="#1e2022", corner_radius=10)
    col_esq.pack(side="left", fill="y", padx=(0, 12))
    col_esq.pack_propagate(False)

    ctk.CTkLabel(col_esq, text="📅 Períodos Apurados", font=("Arial", 15, "bold"), text_color="#63b3ed").pack(pady=(12, 6))

    frm_add_per = ctk.CTkFrame(col_esq, fg_color="transparent")
    frm_add_per.pack(fill="x", padx=10, pady=4)
    ent_novo_per = ctk.CTkEntry(frm_add_per, width=110, placeholder_text="AAAA-MM")
    ent_novo_per.pack(side="left", padx=(0, 6))

    competencia_ativa = ctk.StringVar(value=competencia_topo if (competencia_topo and competencia_topo != "Todas") else "2026-12")

    def criar_periodo_manual():
        comp = ent_novo_per.get().strip()
        if len(comp) != 7 or comp[4] != "-":
            messagebox.showerror("Erro", "Informe o período no formato AAAA-MM (ex: 2026-12).")
            return
        for trib in ("ICMS", "PIS_COFINS"):
            dados = obter_dados_apuracao_mensal(empresa_ativa["cnpj"], comp, trib)
            if not dados["salvo"]:
                salvar_fechamento_mensal(
                    empresa_ativa["cnpj"], comp, trib, usuario_logado["id"],
                    dados["saldo_ant_1"], 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, status="ABERTO"
                )
        ent_novo_per.delete(0, "end")
        competencia_ativa.set(comp)
        atualizar_lista_periodos()
        carregar_tudo()

    ctk.CTkButton(frm_add_per, text="+ Adicionar Mês", width=165, fg_color="#2f855a", command=criar_periodo_manual).pack(side="left")

    cols_per = ("comp", "icms", "pis")
    tree_per = ttk.Treeview(col_esq, columns=cols_per, show="headings")
    for c, h, w in zip(cols_per, ["Mês/Ano", "ICMS", "PIS/COF"], [90, 100, 100]):
        tree_per.heading(c, text=h)
        tree_per.column(c, width=w, anchor="center")
    tree_per.pack(fill="both", expand=True, padx=10, pady=10)

    def atualizar_lista_periodos():
        for i in tree_per.get_children():
            tree_per.delete(i)
        conn = conectar()
        rows = conn.execute("""
        SELECT DISTINCT mes FROM (
            SELECT substr(data_emissao, 1, 7) AS mes FROM notas_fiscais WHERE empresa_cnpj = ? AND data_emissao != ''
            UNION
            SELECT competencia AS mes FROM apuracoes_mensais WHERE empresa_cnpj = ?
        ) ORDER BY mes ASC
        """, (empresa_ativa["cnpj"], empresa_ativa["cnpj"])).fetchall()

        status_map = {}
        for ap in conn.execute("SELECT competencia, tributo, status FROM apuracoes_mensais WHERE empresa_cnpj = ?", (empresa_ativa["cnpj"],)).fetchall():
            status_map[(ap["competencia"], ap["tributo"])] = ap["status"]
        conn.close()

        meses = sorted({r["mes"] for r in rows if r["mes"]})
        if competencia_ativa.get() and competencia_ativa.get() not in meses:
            meses.append(competencia_ativa.get())
            meses.sort()

        for m in meses:
            st_icms = status_map.get((m, "ICMS"), "ABERTO")
            st_pis = status_map.get((m, "PIS_COFINS"), "ABERTO")
            # Converte AAAA-MM para MM-AAAA apenas na exibição visual
            partes = m.split("-")
            mes_br = f"{partes[1]}-{partes[0]}" if len(partes) == 2 else m
            tree_per.insert("", "end", values=(mes_br, st_icms, st_pis))

    def ao_selecionar_periodo(_event):
        sel = tree_per.selection()
        if not sel:
            return
        mes_br = str(tree_per.item(sel[0])["values"][0])
        partes = mes_br.split("-")
        # Converte MM-AAAA de volta para AAAA-MM para buscar no banco
        comp_sel = f"{partes[1]}-{partes[0]}" if len(partes) == 2 else mes_br
        competencia_ativa.set(comp_sel)
        carregar_tudo()

    tree_per.bind("<<TreeviewSelect>>", ao_selecionar_periodo)

    # ==========================================================================
    # PAINEL DIREITO: DETALHES DA APURAÇÃO DO PERÍODO SELECIONADO
    # ==========================================================================
    col_dir = ctk.CTkFrame(corpo, fg_color="transparent")
    col_dir.pack(side="right", fill="both", expand=True)

    cab_dir = ctk.CTkFrame(col_dir, fg_color="#1e2022", corner_radius=10)
    cab_dir.pack(fill="x", pady=(0, 8))
    lbl_comp_titulo = ctk.CTkLabel(cab_dir, text="Competência Selecionada: 2026-12", font=("Arial", 16, "bold"), text_color="#68d391")
    lbl_comp_titulo.pack(side="left", padx=16, pady=10)

    def abrir_janela_aliquotas():
        comp = competencia_ativa.get()
        dados_aliq = resumo_aliquotas_mes(empresa_ativa["cnpj"], comp)

        pop = ctk.CTkToplevel(area_conteudo)
        pop.title(f"Alíquotas Praticadas no Mês • {comp}")
        pop.geometry("760x440")
        ctk.CTkLabel(pop, text=f"📊 Mapa de Alíquotas ICMS (Entradas e Saídas) — {comp}", font=("Arial", 16, "bold"), text_color="#63b3ed").pack(pady=(14, 8))

        cols_a = ("op", "aliq", "qtd", "contabil", "bc", "icms")
        tree_a = ttk.Treeview(pop, columns=cols_a, show="headings")
        for c, h, w in zip(cols_a, ["Operação", "Alíquota %", "Qtd Itens", "Valor Contábil", "Base Cálculo", "Valor ICMS"], [110, 100, 90, 140, 140, 130]):
            tree_a.heading(c, text=h)
            tree_a.column(c, width=w, anchor="center")
        tree_a.pack(fill="both", expand=True, padx=14, pady=10)

        for r in dados_aliq:
            tree_a.insert("", "end", values=(
                r["tipo_operacao"], f"{r['p_icms']:.2f}%", r["qtd_itens"],
                f"R$ {r['v_contabil']:,.2f}", f"R$ {r['v_bc']:,.2f}", f"R$ {r['v_icms']:,.2f}"
            ))
        pop.lift()
        pop.focus_force()

    ctk.CTkButton(cab_dir, text="📊 Ver Alíquotas Entrada/Saída", fg_color="#2b6cb0", command=abrir_janela_aliquotas).pack(side="right", padx=14, pady=10)

    tabs = ctk.CTkTabview(col_dir)
    tabs.pack(fill="both", expand=True)
    tab_icms = tabs.add("📘 Apuração & Ajustes de ICMS")
    tab_pis = tabs.add("📗 Apuração & Fechamento PIS / COFINS")

    frm_icms = ctk.CTkFrame(tab_icms, fg_color="#1e2022", corner_radius=10)
    frm_icms.pack(fill="x", padx=8, pady=6)

    lbl_st_icms = ctk.CTkLabel(frm_icms, text="Status: ABERTO", font=("Arial", 13, "bold"), text_color="#f6ad55")
    lbl_st_icms.grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 6))

    def abrir_janela_ajustes_icms():
        comp = competencia_ativa.get()
        pop = ctk.CTkToplevel(area_conteudo)
        pop.title(f"Ajustes de ICMS & Créditos Especiais • {comp}")
        pop.geometry("880x560")

        ctk.CTkLabel(pop, text=f"⚙️ Lançamento de Ajustes e Créditos de ICMS ({comp})", font=("Arial", 16, "bold"), text_color="#68d391").pack(pady=(12, 6))

        frm_novo = ctk.CTkFrame(pop, fg_color="#1e2022", corner_radius=10)
        frm_novo.pack(fill="x", padx=14, pady=6)

        ctk.CTkLabel(frm_novo, text="Modelo / Código Pronto:").grid(row=0, column=0, padx=10, pady=8, sticky="e")
        cmb_cod = ctk.CTkComboBox(frm_novo, width=480, values=["Personalizado (Digitar abaixo)"] + list(CODIGOS_AJUSTE_ICMS_SP.keys()))
        cmb_cod.grid(row=0, column=1, columnspan=3, padx=6, pady=8, sticky="w")

        ctk.CTkLabel(frm_novo, text="Tipo Ajuste:").grid(row=1, column=0, padx=10, pady=6, sticky="e")
        cmb_tipo = ctk.CTkComboBox(frm_novo, width=170, values=["OUTRO_CREDITO", "OUTRO_DEBITO", "DEDUCAO"])
        cmb_tipo.grid(row=1, column=1, padx=6, pady=6, sticky="w")

        ctk.CTkLabel(frm_novo, text="Cód. SEFAZ:").grid(row=1, column=2, padx=10, pady=6, sticky="e")
        e_cod_sef = ctk.CTkEntry(frm_novo, width=140, placeholder_text="Ex: SP020718")
        e_cod_sef.grid(row=1, column=3, padx=6, pady=6, sticky="w")

        ctk.CTkLabel(frm_novo, text="Descrição / Histórico:").grid(row=2, column=0, padx=10, pady=6, sticky="e")
        e_desc = ctk.CTkEntry(frm_novo, width=380, placeholder_text="Ex: Crédito Outorgado Farinha de Trigo")
        e_desc.grid(row=2, column=1, columnspan=2, padx=6, pady=6, sticky="w")

        ctk.CTkLabel(frm_novo, text="Valor (R$):").grid(row=2, column=2, padx=10, pady=6, sticky="e")
        e_val = ctk.CTkEntry(frm_novo, width=140, placeholder_text="0.00")
        e_val.grid(row=2, column=3, padx=6, pady=6, sticky="w")

        def ao_escolher_preset(escolha):
            if escolha in CODIGOS_AJUSTE_ICMS_SP:
                tp, cd, ds = CODIGOS_AJUSTE_ICMS_SP[escolha]
                cmb_tipo.set(tp)
                e_cod_sef.delete(0, "end")
                e_cod_sef.insert(0, cd)
                e_desc.delete(0, "end")
                e_desc.insert(0, ds)

        cmb_cod.configure(command=ao_escolher_preset)

        cols_aj = ("id", "tipo", "cod", "desc", "valor", "usr", "dt")
        tree_aj = ttk.Treeview(pop, columns=cols_aj, show="headings", height=8)
        for c, h, w in zip(cols_aj, ["ID", "Tipo", "Código", "Descrição", "Valor (R$)", "Usr", "Data"], [45, 115, 90, 310, 100, 50, 120]):
            tree_aj.heading(c, text=h)
            tree_aj.column(c, width=w, anchor="center")
        tree_aj.pack(fill="both", expand=True, padx=14, pady=8)

        def carregar_lista_aj():
            for i in tree_aj.get_children():
                tree_aj.delete(i)
            for aj in listar_ajustes_apuracao(empresa_ativa["cnpj"], comp, "ICMS"):
                tree_aj.insert("", "end", values=(aj["id"], aj["tipo_ajuste"], aj["codigo_ajuste"], aj["descricao"], f"{aj['valor']:.2f}", aj["usuario_id"], aj["data_lancamento"]))
            carregar_icms()

        def salvar_novo_aj():
            val = _num(e_val.get())
            if val <= 0 or not e_desc.get().strip():
                messagebox.showwarning("Atenção", "Informe a descrição e um valor maior que zero.")
                return
            adicionar_ajuste_apuracao(
                empresa_ativa["cnpj"], comp, "ICMS", cmb_tipo.get(),
                e_cod_sef.get(), e_desc.get(), val, usuario_logado["id"]
            )
            e_val.delete(0, "end")
            carregar_lista_aj()

        def apagar_aj():
            sel = tree_aj.selection()
            if not sel:
                return
            aj_id = int(tree_aj.item(sel[0])["values"][0])
            excluir_ajuste_apuracao(aj_id, usuario_logado["id"])
            carregar_lista_aj()

        btns_aj = ctk.CTkFrame(frm_novo, fg_color="transparent")
        btns_aj.grid(row=3, column=0, columnspan=4, pady=10)
        ctk.CTkButton(btns_aj, text="➕ Lançar Ajuste no Mês", fg_color="#2f855a", width=200, command=salvar_novo_aj).pack(side="left", padx=8)
        ctk.CTkButton(btns_aj, text="🗑️ Excluir Ajuste Selecionado", fg_color="#9b2c2c", width=200, command=apagar_aj).pack(side="left", padx=8)

        carregar_lista_aj()
        pop.lift()
        pop.focus_force()

    ctk.CTkButton(frm_icms, text="⚙️ Ajustes de Crédito (Farinha Trigo / Outros Déb./Créd.)", fg_color="#2b6cb0",
                  command=abrir_janela_ajustes_icms).grid(row=0, column=2, columnspan=2, sticky="e", padx=14, pady=(10, 6))

    campos_icms = {}
    linhas_icms = [
        ("deb", "(+) Débitos ICMS (Notas Saída):", 1, 0),
        ("cred", "(-) Créditos ICMS (Notas Entrada):", 1, 2),
        ("saldo_ant", "(-) Saldo Credor Mês Anterior:", 2, 0),
        ("outros_deb", "(+) Outros Débitos (Ajustes):", 2, 2),
        ("outros_cred", "(-) Outros Créditos (Farinha/Ajustes):", 3, 0),
        ("deducoes", "(-) Deduções / Incentivos:", 3, 2),
    ]
    for chave, rot, r, c in linhas_icms:
        ctk.CTkLabel(frm_icms, text=rot, font=("Arial", 12)).grid(row=r, column=c, padx=(14, 6), pady=6, sticky="e")
        ent = ctk.CTkEntry(frm_icms, width=135, height=32)
        ent.grid(row=r, column=c + 1, padx=(0, 14), pady=6, sticky="w")
        campos_icms[chave] = ent

    lbl_res_icms = ctk.CTkLabel(frm_icms, text="ICMS a Recolher: R$ 0,00", font=("Arial", 15, "bold"), text_color="#68d391")
    lbl_res_icms.grid(row=4, column=0, columnspan=4, pady=10)

    res_calc_icms = {"recolher": 0.0, "transportar": 0.0}

    def recalcular_icms(_event=None):
        deb = _num(campos_icms["deb"].get()) + _num(campos_icms["outros_deb"].get())
        cred = _num(campos_icms["cred"].get()) + _num(campos_icms["saldo_ant"].get()) + _num(campos_icms["outros_cred"].get()) + _num(campos_icms["deducoes"].get())
        saldo = round(deb - cred, 2)
        if saldo > 0:
            res_calc_icms["recolher"] = saldo
            res_calc_icms["transportar"] = 0.0
            lbl_res_icms.configure(text=f"💰 ICMS A RECOLHER: R$ {saldo:,.2f}   |   Saldo Credor a Transportar: R$ 0,00", text_color="#fc8181")
        else:
            res_calc_icms["recolher"] = 0.0
            res_calc_icms["transportar"] = abs(saldo)
            lbl_res_icms.configure(text=f"✅ ICMS A RECOLHER: R$ 0,00   |   Saldo Credor a Transportar: R$ {abs(saldo):,.2f}", text_color="#68d391")

    for k in campos_icms:
        campos_icms[k].bind("<KeyRelease>", recalcular_icms)

    def carregar_icms():
        comp = competencia_ativa.get()
        dados = obter_dados_apuracao_mensal(empresa_ativa["cnpj"], comp, "ICMS")
        salvo = dados["salvo"]
        mov = dados["mov"]
        ajustes = listar_ajustes_apuracao(empresa_ativa["cnpj"], comp, "ICMS")

        tot_out_cred = sum(a["valor"] for a in ajustes if a["tipo_ajuste"] == "OUTRO_CREDITO")
        tot_out_deb = sum(a["valor"] for a in ajustes if a["tipo_ajuste"] == "OUTRO_DEBITO")
        tot_ded = sum(a["valor"] for a in ajustes if a["tipo_ajuste"] == "DEDUCAO")

        for k in campos_icms:
            campos_icms[k].configure(state="normal")
            campos_icms[k].delete(0, "end")

        if dados.get("modo_das"):
            for k in campos_icms:
                campos_icms[k].insert(0, "0.00")
                campos_icms[k].configure(state="disabled")
            das = dados.get("das_info") or {}
            rb = float(das.get("receita_bruta") or 0.0)
            st_v = float(das.get("receita_st") or 0.0)
            base_das = max(0.0, rb - st_v)
            lbl_st_icms.configure(
                text=f"📌 {dados.get('regime')} (DAS / PGDAS-D) | Receita Bruta: R$ {rb:,.2f} | (-) Receita ST (5405): R$ {st_v:,.2f} | (=) Base ICMS DAS: R$ {base_das:,.2f}",
                text_color="#63b3ed",
            )
            recalcular_icms()
            return

        campos_icms["deb"].insert(0, f"{mov['deb_icms']:.2f}")
        campos_icms["cred"].insert(0, f"{mov['cred_icms']:.2f}")
        campos_icms["saldo_ant"].insert(0, f"{(salvo['saldo_credor_anterior'] if salvo else dados['saldo_ant_1']):.2f}")
        campos_icms["outros_deb"].insert(0, f"{tot_out_deb:.2f}")
        campos_icms["outros_cred"].insert(0, f"{tot_out_cred:.2f}")
        campos_icms["deducoes"].insert(0, f"{tot_ded:.2f}")

        if salvo and salvo["status"] == "FECHADO":
            lbl_st_icms.configure(text=f"🔒 FECHADO por Usr {salvo['usuario_fechamento_id']} em {salvo['data_fechamento']}", text_color="#68d391")
        else:
            lbl_st_icms.configure(text=f"🔓 STATUS: ABERTO • Regime ICMS: {dados.get('regime')} (Débito x Crédito RPA)", text_color="#f6ad55")

        recalcular_icms()

    def gravar_icms(novo_status):
        comp = competencia_ativa.get()
        recalcular_icms()
        salvar_fechamento_mensal(
            empresa_ativa["cnpj"], comp, "ICMS", usuario_logado["id"],
            _num(campos_icms["saldo_ant"].get()), _num(campos_icms["deb"].get()), _num(campos_icms["cred"].get()),
            _num(campos_icms["outros_deb"].get()), _num(campos_icms["outros_cred"].get()), _num(campos_icms["deducoes"].get()),
            res_calc_icms["recolher"], res_calc_icms["transportar"], status=novo_status
        )
        carregar_icms()
        atualizar_lista_periodos()
        messagebox.showinfo("ICMS", f"Apuração de ICMS ({comp}) salva como {novo_status}!")

    btns_icms = ctk.CTkFrame(frm_icms, fg_color="transparent")
    btns_icms.grid(row=5, column=0, columnspan=4, pady=(0, 12))
    ctk.CTkButton(btns_icms, text="🔒 Fechar Mês ICMS", fg_color="#2f855a", width=180, command=lambda: gravar_icms("FECHADO")).pack(side="left", padx=8)
    ctk.CTkButton(btns_icms, text="🔓 Reabrir Mês ICMS", fg_color="#b7791f", width=180, command=lambda: gravar_icms("ABERTO")).pack(side="left", padx=8)
    ctk.CTkButton(
        btns_icms, text="🖨️ Visualizar / Imprimir Apuração", fg_color="#2b6cb0", width=220, height=34,
        command=lambda: abrir_janela_impressao_apuracao(area_conteudo, empresa_ativa, competencia_ativa.get(), {}, {})
    ).pack(side="left", padx=8)

    frm_pis = ctk.CTkFrame(tab_pis, fg_color="#1e2022", corner_radius=10)
    frm_pis.pack(fill="x", padx=8, pady=6)
    regime = empresa_ativa.get("regime_tributario", "Lucro Presumido")
    lbl_st_pis = ctk.CTkLabel(frm_pis, text=f"Regime: {regime} | Status: ABERTO", font=("Arial", 13, "bold"), text_color="#f6ad55")
    lbl_st_pis.grid(row=0, column=0, columnspan=4, sticky="w", padx=14, pady=(10, 6))

    campos_pis = {}
    linhas_pis = [
        ("deb_pis", "(+) PIS Apurado (Saídas):", 1, 0),
        ("deb_cof", "(+) COFINS Apurada (Saídas):", 1, 2),
        ("cred_pis", "(-) Créditos PIS (Entradas):", 2, 0),
        ("cred_cof", "(-) Créditos COFINS (Entradas):", 2, 2),
        ("ret_pis", "(-) Retenções / Deduções PIS:", 3, 0),
        ("ret_cof", "(-) Retenções / Deduções COFINS:", 3, 2),
    ]

    for chave, rot, r, c in linhas_pis:
        ctk.CTkLabel(frm_pis, text=rot, font=("Arial", 12)).grid(row=r, column=c, padx=(14, 6), pady=6, sticky="e")
        ent = ctk.CTkEntry(frm_pis, width=135, height=32)
        ent.grid(row=r, column=c + 1, padx=(0, 14), pady=6, sticky="w")
        campos_pis[chave] = ent

    lbl_res_pis = ctk.CTkLabel(frm_pis, text="PIS a Recolher: R$ 0,00 | COFINS a Recolher: R$ 0,00", font=("Arial", 15, "bold"), text_color="#b794f4")
    lbl_res_pis.grid(row=4, column=0, columnspan=4, pady=10)

    res_calc_pis = {"rec_pis": 0.0, "transp_pis": 0.0, "rec_cof": 0.0, "transp_cof": 0.0}

    def recalcular_pis(_event=None):
        usar_cred = (regime == "Lucro Real")
        c_pis = _num(campos_pis["cred_pis"].get()) if usar_cred else 0.0
        c_cof = _num(campos_pis["cred_cof"].get()) if usar_cred else 0.0

        s_pis = round(_num(campos_pis["deb_pis"].get()) - c_pis - _num(campos_pis["ret_pis"].get()), 2)
        s_cof = round(_num(campos_pis["deb_cof"].get()) - c_cof - _num(campos_pis["ret_cof"].get()), 2)

        res_calc_pis["rec_pis"] = max(0.0, s_pis)
        res_calc_pis["transp_pis"] = abs(min(0.0, s_pis))
        res_calc_pis["rec_cof"] = max(0.0, s_cof)
        res_calc_pis["transp_cof"] = abs(min(0.0, s_cof))

        lbl_res_pis.configure(
            text=f"💰 PIS A RECOLHER: R$ {res_calc_pis['rec_pis']:,.2f}   |   COFINS A RECOLHER: R$ {res_calc_pis['rec_cof']:,.2f}"
        )

    for k in campos_pis:
        campos_pis[k].bind("<KeyRelease>", recalcular_pis)

    def carregar_pis():
        comp = competencia_ativa.get()
        dados = obter_dados_apuracao_mensal(empresa_ativa["cnpj"], comp, "PIS_COFINS")
        salvo = dados["salvo"]
        mov = dados["mov"]
        regime_at = dados.get("regime", "Lucro Presumido")

        for k in campos_pis:
            campos_pis[k].configure(state="normal")
            campos_pis[k].delete(0, "end")

        if dados.get("modo_das"):
            for k in campos_pis:
                campos_pis[k].insert(0, "0.00")
                campos_pis[k].configure(state="disabled")
            das = dados.get("das_info") or {}
            rb = float(das.get("receita_bruta") or 0.0)
            mono_v = float(das.get("receita_mono") or 0.0)
            base_das = max(0.0, rb - mono_v)
            lbl_st_pis.configure(
                text=f"📌 {regime_at} (DAS / PGDAS-D) | Receita Bruta: R$ {rb:,.2f} | (-) Monofásico/Zero (CST 04/06): R$ {mono_v:,.2f} | (=) Base PIS/COFINS DAS: R$ {base_das:,.2f}",
                text_color="#63b3ed",
            )
            recalcular_pis()
            return

        campos_pis["deb_pis"].insert(0, f"{mov['deb_pis']:.2f}")
        campos_pis["cred_pis"].insert(0, f"{mov['cred_pis']:.2f}")
        campos_pis["deb_cof"].insert(0, f"{mov['deb_cofins']:.2f}")
        campos_pis["cred_cof"].insert(0, f"{mov['cred_cofins']:.2f}")
        campos_pis["ret_pis"].insert(0, f"{(float(salvo.get('outras_deducoes') or salvo.get('deducoes') or 0.0) if salvo else 0.0):.2f}")
        campos_pis["ret_cof"].insert(0, "0.00")

        if regime_at == "Lucro Presumido":
            campos_pis["cred_pis"].configure(state="disabled")
            campos_pis["cred_cof"].configure(state="disabled")
            aviso_reg = "Regime Cumulativo (0,65% PIS / 3,00% COFINS — Sem crédito nas entradas)"
        else:
            aviso_reg = "Regime Não Cumulativo (1,65% PIS / 7,60% COFINS — Com crédito nas entradas)"

        if salvo and salvo["status"] == "FECHADO":
            lbl_st_pis.configure(text=f"🔒 FECHADO por Usr {salvo['usuario_fechamento_id']} em {salvo['data_fechamento']}", text_color="#68d391")
        else:
            lbl_st_pis.configure(text=f"🔓 STATUS: ABERTO • {aviso_reg}", text_color="#f6ad55")

        recalcular_pis()

    def gravar_pis(novo_status):
        comp = competencia_ativa.get()
        recalcular_pis()
        salvar_fechamento_mensal(
            empresa_ativa["cnpj"], comp, "PIS_COFINS", usuario_logado["id"],
            0.0, _num(campos_pis["deb_pis"].get()), _num(campos_pis["cred_pis"].get()),
            _num(campos_pis["deb_cof"].get()), _num(campos_pis["ret_cof"].get()), _num(campos_pis["ret_pis"].get()),
            res_calc_pis["rec_pis"], res_calc_pis["transp_pis"],
            res_calc_pis["rec_cof"], res_calc_pis["transp_cof"], status=novo_status
        )
        carregar_pis()
        atualizar_lista_periodos()
        messagebox.showinfo("PIS/COFINS", f"Apuração de PIS/COFINS ({comp}) salva como {novo_status}!")

    btns_pis = ctk.CTkFrame(frm_pis, fg_color="transparent")
    btns_pis.grid(row=5, column=0, columnspan=4, pady=(8, 12))
    ctk.CTkButton(btns_pis, text="🔒 Fechar Mês PIS/COFINS", fg_color="#6b46c1", width=200, command=lambda: gravar_pis("FECHADO")).pack(side="left", padx=8)
    ctk.CTkButton(btns_pis, text="🔓 Reabrir Mês PIS/COFINS", fg_color="#b7791f", width=200, command=lambda: gravar_pis("ABERTO")).pack(side="left", padx=8)
    ctk.CTkButton(
        btns_pis, text="🖨️ Visualizar / Imprimir Apuração", fg_color="#2b6cb0", width=220, height=34,
        command=lambda: abrir_janela_impressao_apuracao(area_conteudo, empresa_ativa, competencia_ativa.get(), {}, {})
    ).pack(side="left", padx=8)



    def carregar_tudo():
        lbl_comp_titulo.configure(text=f"Competência em Apuração: {competencia_ativa.get()}")
        carregar_icms()
        carregar_pis()

    atualizar_lista_periodos()
    carregar_tudo()
