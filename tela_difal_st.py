import re
from tkinter import ttk, messagebox
import customtkinter as ctk
from banco import conectar, limpar_numeros, adicionar_ajuste_apuracao
from auditor_regras import PALAVRAS_ST_CAT68, NCMS_CARNE

def _fmt_br(v):
    return f"{float(v or 0.0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def montar_tela_difal_st(area_conteudo, empresa_ativa, competencia_topo, usuario_id):
    if not empresa_ativa:
        ctk.CTkLabel(area_conteudo, text="⚠️ Selecione uma empresa no topo para apurar DIFAL e Antecipação ST.", font=("Arial", 16)).pack(pady=50)
        return

    topo = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    topo.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(
        topo,
        text=f"🚛 Apuração Interestadual • DIFAL & Antecipação ST (Art. 426-A SP) • {empresa_ativa['razao_social']}",
        font=("Arial", 18, "bold")
    ).pack(side="left")

    tabs = ctk.CTkTabview(area_conteudo)
    tabs.pack(fill="both", expand=True)
    tab_difal = tabs.add("🏢 DIFAL (Uso/Consumo & Ativo - CFOP 2556/2551)")
    tab_ant = tabs.add("📦 Antecipação Tributária ST (Art. 426-A RICMS/SP)")

    # ==========================================================================
    # ABA 1: DIFAL (DIFERENCIAL DE ALÍQUOTAS - ENTRADAS INTERESTADUAIS)
    # ==========================================================================
    barra_d = ctk.CTkFrame(tab_difal, fg_color="#1e2022", corner_radius=8)
    barra_d.pack(fill="x", padx=8, pady=6)

    ctk.CTkLabel(barra_d, text="Alíquota Interna SP (%):").pack(side="left", padx=(12, 6), pady=8)
    ent_aliq_sp = ctk.CTkEntry(barra_d, width=65)
    ent_aliq_sp.insert(0, "18.0")
    ent_aliq_sp.pack(side="left", padx=(0, 12), pady=8)

    lbl_tot_difal = ctk.CTkLabel(barra_d, text="Total DIFAL a Recolher: R$ 0,00", font=("Arial", 14, "bold"), text_color="#fc8181")
    lbl_tot_difal.pack(side="left", padx=12)

    cols_d = ("nf", "emissao", "prod", "cfop", "v_prod", "aliq_inter", "aliq_sp", "dif_aliq", "v_difal")
    tree_d = ttk.Treeview(tab_difal, columns=cols_d, show="headings", height=10)
    for c, h, w in zip(
        cols_d,
        ["NF", "Emissão", "Produto / Bem", "CFOP", "Valor Operação", "Alíq. Origem", "Alíq. SP", "Dif. %", "DIFAL Devido (R$)"],
        [75, 90, 290, 65, 115, 95, 80, 75, 130]
    ):
        tree_d.heading(c, text=h)
        tree_d.column(c, width=w, anchor="center" if c != "prod" else "w")
    tree_d.pack(fill="both", expand=True, padx=8, pady=6)

    estado_difal = {"total": 0.0}

    def calcular_difal():
        for i in tree_d.get_children():
            tree_d.delete(i)
        try:
            aliq_interna = float(ent_aliq_sp.get().replace(",", "."))
        except ValueError:
            aliq_interna = 18.0

        conn = conectar()
        filtro_comp = ""
        params = [empresa_ativa["cnpj"]]
        if competencia_topo and competencia_topo != "Todas":
            filtro_comp = " AND substr(nf.data_emissao, 1, 7) = ?"
            params.append(competencia_topo)

        rows = conn.execute(f"""
        SELECT nf.numero AS nf_num, nf.data_emissao, it.cfop_escriturado,
               it.v_prod, it.p_icms,
               COALESCE((SELECT descricao FROM produtos WHERE codigo_produto = it.codigo_produto AND empresa_cnpj = nf.empresa_cnpj LIMIT 1), it.codigo_produto) AS desc_prod
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'ENTRADA'
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
          AND it.cfop_escriturado IN ('2556', '2551', '2407', '2406')
          {filtro_comp}
        ORDER BY nf.data_emissao, nf.numero
        """, params).fetchall()
        conn.close()

        soma_difal = 0.0
        for r in rows:
            vp = float(r["v_prod"] or 0.0)
            a_inter = float(r["p_icms"] or 12.0)
            dif = max(0.0, aliq_interna - a_inter)
            v_dif = round(vp * (dif / 100.0), 2)
            soma_difal += v_dif
            tree_d.insert("", "end", values=(
                r["nf_num"], r["data_emissao"], str(r["desc_prod"])[:40], r["cfop_escriturado"],
                f"R$ {_fmt_br(vp)}", f"{a_inter:.2f}%", f"{aliq_interna:.2f}%", f"{dif:.2f}%", f"R$ {_fmt_br(v_dif)}"
            ))

        estado_difal["total"] = soma_difal
        lbl_tot_difal.configure(text=f"Total DIFAL a Recolher ({competencia_topo}): R$ {_fmt_br(soma_difal)}")

    def lancar_difal_apuracao():
        if estado_difal["total"] <= 0:
            messagebox.showwarning("Aviso", "Não há valor de DIFAL apurado para lançar.")
            return
        if not competencia_topo or competencia_topo == "Todas":
            messagebox.showwarning("Aviso", "Selecione uma competência específica (ex.: 2026-12) no topo para lançar na apuração.")
            return
        adicionar_ajuste_apuracao(
            empresa_ativa["cnpj"], competencia_topo, "ICMS", "OUTRO_DEBITO",
            "SP000201", f"DIFAL Entradas Interestaduais Uso/Consumo e Ativo ({competencia_topo})",
            estado_difal["total"], usuario_id
        )
        messagebox.showinfo("Lançado", f"DIFAL de R$ {_fmt_br(estado_difal['total'])} lançado na Apuração Mensal de ICMS ({competencia_topo})!")

    ctk.CTkButton(barra_d, text="🔄 Recalcular DIFAL", fg_color="#2b6cb0", width=150, command=calcular_difal).pack(side="right", padx=8, pady=8)
    ctk.CTkButton(barra_d, text="📥 Lançar na Apuração ICMS", fg_color="#2f855a", width=190, command=lancar_difal_apuracao).pack(side="right", padx=4, pady=8)

    # ==========================================================================
    # ABA 2: ANTECIPAÇÃO TRIBUTÁRIA ST (ART. 426-A RICMS/SP)
    # ==========================================================================
    barra_a = ctk.CTkFrame(tab_ant, fg_color="#1e2022", corner_radius=8)
    barra_a.pack(fill="x", padx=8, pady=6)

    ctk.CTkLabel(barra_a, text="IVA-ST Original (%):").pack(side="left", padx=(12, 6), pady=8)
    ent_iva = ctk.CTkEntry(barra_a, width=65)
    ent_iva.insert(0, "40.0")
    ent_iva.pack(side="left", padx=(0, 12), pady=8)

    lbl_tot_ant = ctk.CTkLabel(barra_a, text="Total Antecipação Art. 426-A: R$ 0,00", font=("Arial", 14, "bold"), text_color="#f6ad55")
    lbl_tot_ant.pack(side="left", padx=12)

    cols_a = ("nf", "emissao", "prod", "ncm", "cfop", "v_prod", "icms_orig", "iva_aj", "bc_st", "st_devida")
    tree_a = ttk.Treeview(tab_ant, columns=cols_a, show="headings", height=10)
    for c, h, w in zip(
        cols_a,
        ["NF", "Emissão", "Produto (Sujeito ST SP)", "NCM", "CFOP", "Valor Prod.", "Créd. Origem", "IVA Ajust.", "Base ST", "ICMS Antecipado"],
        [65, 85, 250, 75, 60, 100, 95, 75, 105, 120]
    ):
        tree_a.heading(c, text=h)
        tree_a.column(c, width=w, anchor="center" if c != "prod" else "w")
    tree_a.pack(fill="both", expand=True, padx=8, pady=6)

    estado_ant = {"total": 0.0}

    def calcular_antecipacao():
        for i in tree_a.get_children():
            tree_a.delete(i)
        try:
            iva_orig = float(ent_iva.get().replace(",", ".")) / 100.0
        except ValueError:
            iva_orig = 0.40

        conn = conectar()
        filtro_comp = ""
        params = [empresa_ativa["cnpj"]]
        if competencia_topo and competencia_topo != "Todas":
            filtro_comp = " AND substr(nf.data_emissao, 1, 7) = ?"
            params.append(competencia_topo)

        rows = conn.execute(f"""
        SELECT nf.numero AS nf_num, nf.data_emissao, it.cfop_escriturado, it.cst_icms,
               it.v_prod, it.p_icms, it.v_icms,
               COALESCE((SELECT descricao FROM produtos WHERE codigo_produto = it.codigo_produto AND empresa_cnpj = nf.empresa_cnpj LIMIT 1), it.codigo_produto) AS desc_prod,
               COALESCE((SELECT ncm FROM produtos WHERE codigo_produto = it.codigo_produto AND empresa_cnpj = nf.empresa_cnpj LIMIT 1), '') AS ncm
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'ENTRADA'
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
          AND it.cfop_escriturado LIKE '2%'
          AND it.cfop_escriturado NOT IN ('2556', '2551')
          {filtro_comp}
        ORDER BY nf.data_emissao, nf.numero
        """, params).fetchall()
        conn.close()

        soma_ant = 0.0
        aliq_sp = 0.18
        for r in rows:
            desc_up = str(r["desc_prod"] or "").upper()
            cst = str(r["cst_icms"] or "")
            # Considera itens sujeitos à ST em SP que vieram tributados normalmente (sem ST retida 010/060)
            if cst.endswith(("10", "60", "70")):
                continue
            eh_st_sp = any(p in desc_up for p in PALAVRAS_ST_CAT68) or any(w in desc_up for w in ("BOLACHA", "BISCOITO", "CHOCOLATE", "CREME DE LEITE", "MANTEIGA", "IOGURTE", "MOLHO", "MAIONESE", "KETCHUP"))
            if not eh_st_sp:
                continue

            vp = float(r["v_prod"] or 0.0)
            a_inter = float(r["p_icms"] or 12.0) / 100.0
            icms_orig = float(r["v_icms"] or round(vp * a_inter, 2))

            # Fórmula oficial IVA-ST Ajustado: [(1 + IVA-ST org) x (1 - ALQ inter) / (1 - ALQ intra)] - 1
            iva_ajustado = ((1.0 + iva_orig) * (1.0 - a_inter) / (1.0 - aliq_sp)) - 1.0
            iva_ajustado = max(iva_orig, iva_ajustado)
            bc_st = round(vp * (1.0 + iva_ajustado), 2)
            icms_ant = max(0.0, round((bc_st * aliq_sp) - icms_orig, 2))
            soma_ant += icms_ant

            tree_a.insert("", "end", values=(
                r["nf_num"], r["data_emissao"], str(r["desc_prod"])[:36], r["ncm"] or "-",
                r["cfop_escriturado"], f"R$ {_fmt_br(vp)}", f"R$ {_fmt_br(icms_orig)}",
                f"{iva_ajustado*100:.2f}%", f"R$ {_fmt_br(bc_st)}", f"R$ {_fmt_br(icms_ant)}"
            ))

        estado_ant["total"] = soma_ant
        lbl_tot_ant.configure(text=f"Total Antecipação Art. 426-A ({competencia_topo}): R$ {_fmt_br(soma_ant)}")

    def lancar_ant_apuracao():
        if estado_ant["total"] <= 0:
            messagebox.showwarning("Aviso", "Não há valor de Antecipação ST apurado para lançar.")
            return
        if not competencia_topo or competencia_topo == "Todas":
            messagebox.showwarning("Aviso", "Selecione uma competência específica no topo para lançar na apuração.")
            return
        adicionar_ajuste_apuracao(
            empresa_ativa["cnpj"], competencia_topo, "ICMS", "OUTRO_DEBITO",
            "SP000207", f"Antecipação Tributária ICMS-ST Art. 426-A RICMS/SP ({competencia_topo})",
            estado_ant["total"], usuario_id
        )
        messagebox.showinfo("Lançado", f"Antecipação ST de R$ {_fmt_br(estado_ant['total'])} lançada na Apuração Mensal de ICMS ({competencia_topo})!")

    ctk.CTkButton(barra_a, text="🔄 Calcular IVA-ST Ajustado", fg_color="#2b6cb0", width=180, command=calcular_antecipacao).pack(side="right", padx=8, pady=8)
    ctk.CTkButton(barra_a, text="📥 Lançar na Apuração ICMS", fg_color="#2f855a", width=190, command=lancar_ant_apuracao).pack(side="right", padx=4, pady=8)

    calcular_difal()
    calcular_antecipacao()
