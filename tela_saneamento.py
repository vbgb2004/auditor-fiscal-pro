import json
import re
import unicodedata
from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk
import pandas as pd
from banco import conectar, popular_regras_iniciais_sp, agora_str, validar_usuario_ativo

def _normalizar_texto(txt):
    s = unicodedata.normalize("NFKD", str(txt or "")).encode("ASCII", "ignore").decode("ASCII")
    s = re.sub(r"[^A-Z0-9\s]", " ", s.upper())
    # Expande abreviações comuns de cadastros de ERP
    subs = {
        r"\bREF\b": "REFRIGERANTE",
        r"\bREFRIG\b": "REFRIGERANTE",
        r"\bF TRIGO\b": "FARINHA DE TRIGO",
        r"\bFAR TRIGO\b": "FARINHA DE TRIGO",
        r"\bDET\b": "DETERGENTE",
        r"\bEMB\b": "EMBALAGEM",
        r"\bPCT\b": "PACOTE",
    }
    for pat, rep in subs.items():
        s = re.sub(pat, rep, s)
    return re.sub(r"\s+", " ", s).strip()

def classificar_produto_por_descricao(descricao, ncm_atual, regime_tributario, conn):
    termo_norm = _normalizar_texto(descricao)
    eh_simples = (regime_tributario == "Simples Nacional")

    # 1. Camada 1: Memória Histórica Validada pelo Escritório
    mem = conn.execute("SELECT * FROM historico_aprendizado WHERE termo_normalizado = ?", (termo_norm,)).fetchone()
    if mem:
        return {
            "ncm": mem["ncm_validado"],
            "cest": mem["cest_validado"] or "",
            "cst_icms": mem["cst_icms_validado"],
            "aliq_icms": mem["aliq_icms_validada"],
            "cfop": mem["cfop_validado"],
            "cbenef": mem["cbenef_validado"] or "",
            "cst_pis": mem["cst_pis_validado"] or "01",
            "cst_cofins": mem["cst_cofins_validado"] or "01",
            "status": "MEMORIA_OK",
            "obs": "Preenchido automaticamente pela memória validada do escritório."
        }

    # 2. Camada 2: Motor de Regras Fiscais SP (Portaria CAT 68, cBenef, Decreto 62.647)
    regras = conn.execute("SELECT * FROM regras_fiscais_sp ORDER BY id ASC").fetchall()
    for r in regras:
        palavras = [p.strip() for p in r["palavras_chave"].split(",") if p.strip()]
        excecoes = [e.strip() for e in (r["excecoes_palavras"] or "").split(",") if e.strip()]

        if any(p in termo_norm for p in palavras) and not any(ex in termo_norm for ex in excecoes):
            cst_escolhido = r["csosn_simples"] if eh_simples else r["cst_icms_normal"]
            aliq_escolhida = 0.0 if eh_simples else float(r["aliq_icms_saida"] or 0.0)
            ncm_reg = r["ncm_sugerido"] or ""
            ncm_limpo = re.sub(r"\D", "", str(ncm_atual or ""))

            alerta_ncm = ""
            if ncm_limpo and ncm_reg and ncm_limpo[:4] != ncm_reg[:4]:
                alerta_ncm = f" [⚠️ NCM antigo '{ncm_limpo}' divergente da descrição — corrigido p/ {ncm_reg}]"

            return {
                "ncm": ncm_reg or ncm_limpo,
                "cest": r["cest_sugerido"] or "",
                "cst_icms": cst_escolhido,
                "aliq_icms": aliq_escolhida,
                "cfop": r["cfop_saida_sp"] or "5102",
                "cbenef": r["cbenef_sp"] or "",
                "cst_pis": r["cst_pis_saida"] or "01",
                "cst_cofins": r["cst_cofins_saida"] or "01",
                "status": "AUTO_OK",
                "obs": (r["observacao_legal"] or "") + alerta_ncm
            }

    # 3. Camada 3: Item não mapeado -> Fila de Revisão Manual
    ncm_limpo = re.sub(r"\D", "", str(ncm_atual or ""))
    return {
        "ncm": ncm_limpo,
        "cest": "",
        "cst_icms": "102" if eh_simples else "000",
        "aliq_icms": 0.0 if eh_simples else 18.0,
        "cfop": "5102",
        "cbenef": "",
        "cst_pis": "01",
        "cst_cofins": "01",
        "status": "REVISAR",
        "obs": "⚠️ Descrição não mapeada nas regras automáticas. Revisar NCM, ST (CAT 68), cBenef e PIS/COFINS manualmente."
    }

def montar_tela_saneamento(area_conteudo, empresa_ativa, usuario_logado):
    if not empresa_ativa:
        ctk.CTkLabel(area_conteudo, text="⚠️ Selecione uma empresa no topo para sanear cadastros.", font=("Arial", 16)).pack(pady=50)
        return

    popular_regras_iniciais_sp()

    topo = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    topo.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(topo, text=f"🏷️ Saneamento & Tributação de Produtos (Saídas) • {empresa_ativa['razao_social']}", font=("Arial", 19, "bold")).pack(side="left")

    barra = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=10)
    barra.pack(fill="x", pady=(0, 8))

    def limpar_filtros_saneamento():
        ent_busca_san.delete(0, "end")
        cmb_filtro_st.set("Todos")
        carregar_grade()

    ctk.CTkButton(barra, text="Limpar Filtros", width=105, fg_color="gray30", command=limpar_filtros_saneamento).pack(side="right", padx=(4, 12), pady=8)

    cmb_filtro_st = ctk.CTkComboBox(barra, width=155, values=["Todos", "REVISAR", "AUTO_OK", "MEMORIA_OK", "VALIDADO_MANUAL"], command=lambda _: carregar_grade())
    cmb_filtro_st.pack(side="right", padx=4, pady=8)
    ctk.CTkLabel(barra, text="Status:", font=("Arial", 11, "bold")).pack(side="right", padx=(8, 4), pady=8)

    ent_busca_san = ctk.CTkEntry(barra, width=210, placeholder_text="🔍 Buscar produto, NCM, CEST, cBenef...")
    ent_busca_san.pack(side="right", padx=4, pady=8)
    ent_busca_san.bind("<KeyRelease>", lambda _: carregar_grade())

    # ==========================================================================
    # IMPORTADOR COM MAPEAMENTO DINÂMICO DE COLUNAS
    # ==========================================================================
    def importar_planilha_cliente():
        caminho = filedialog.askopenfilename(
            title="Selecione a planilha de cadastro de produtos do cliente",
            filetypes=[("Planilhas Excel / CSV", "*.xlsx *.xls *.csv")]
        )
        if not caminho:
            return

        try:
            if caminho.lower().endswith(".csv"):
                df = pd.read_csv(caminho, sep=None, engine="python", dtype=str).fillna("")
            else:
                df = pd.read_excel(caminho, dtype=str).fillna("")
        except Exception as ex:
            messagebox.showerror("Erro ao ler planilha", str(ex))
            return

        colunas_plan = list(df.columns)
        if not colunas_plan:
            messagebox.showwarning("Aviso", "A planilha está vazia.")
            return

        pop_map = ctk.CTkToplevel(area_conteudo)
        pop_map.title("Mapear Colunas da Planilha do Cliente")
        pop_map.geometry("540x430")

        ctk.CTkLabel(pop_map, text="🔗 Vincule as colunas da planilha do cliente:", font=("Arial", 15, "bold"), text_color="#63b3ed").pack(pady=(14, 8))
        frm_m = ctk.CTkFrame(pop_map, fg_color="#1e2022", corner_radius=10)
        frm_m.pack(fill="both", expand=True, padx=16, pady=6)

        opcoes = ["(Não possui na planilha)"] + colunas_plan
        combos_map = {}

        def _palpite(palavras):
            for col in colunas_plan:
                up = col.upper()
                if any(p in up for p in palavras):
                    return col
            return "(Não possui na planilha)"

        campos_map = [
            ("codigo", "Código do Produto:", ["COD", "SKU", "ID", "ITEM"]),
            ("descricao", "Descrição do Produto*:", ["DESC", "NOME", "PRODUTO", "MERCADORIA"]),
            ("ncm", "NCM Atual:", ["NCM"]),
            ("cest", "CEST Atual:", ["CEST"]),
            ("cst_icms", "CST / CSOSN ICMS:", ["CST", "CSOSN"]),
            ("aliq_icms", "Alíquota ICMS:", ["ALIQ", "ICMS"]),
            ("cst_pis", "CST PIS:", ["PIS"]),
            ("cst_cofins", "CST COFINS:", ["COF"]),
        ]

        for idx, (chave, rot, dicas) in enumerate(campos_map):
            ctk.CTkLabel(frm_m, text=rot, font=("Arial", 12)).grid(row=idx, column=0, padx=12, pady=5, sticky="e")
            cmb = ctk.CTkComboBox(frm_m, width=270, values=opcoes)
            cmb.set(_palpite(dicas))
            cmb.grid(row=idx, column=1, padx=8, pady=5, sticky="w")
            combos_map[chave] = cmb

        def processar_mapeamento():
            col_desc = combos_map["descricao"].get()
            if col_desc == "(Não possui na planilha)":
                messagebox.showwarning("Obrigatório", "Selecione qual coluna representa a Descrição do Produto.")
                return

            col_cod = combos_map["codigo"].get()
            col_ncm = combos_map["ncm"].get()

            conn = conectar()
            cur = conn.cursor()
            cur.execute("DELETE FROM saneamento_itens WHERE empresa_cnpj = ?", (empresa_ativa["cnpj"],))

            regime = empresa_ativa.get("regime_tributario", "Lucro Presumido")
            qtd_proc = 0

            for idx_row, row in df.iterrows():
                desc_orig = str(row[col_desc]).strip()
                if not desc_orig:
                    continue
                cod_orig = str(row[col_cod]).strip() if col_cod != "(Não possui na planilha)" else str(idx_row + 1)
                ncm_orig = str(row[col_ncm]).strip() if col_ncm != "(Não possui na planilha)" else ""

                res = classificar_produto_por_descricao(desc_orig, ncm_orig, regime, conn)
                dados_json = json.dumps(row.to_dict(), ensure_ascii=False)

                cur.execute("""
                INSERT INTO saneamento_itens (
                    empresa_cnpj, codigo_produto, descricao_original, ncm_original,
                    ncm_corrigido, cest, cst_icms, aliq_icms, cfop_saida, cbenef,
                    cst_pis, cst_cofins, status_auditoria, observacao, dados_originais_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    empresa_ativa["cnpj"], cod_orig, desc_orig, ncm_orig,
                    res["ncm"], res["cest"], res["cst_icms"], res["aliq_icms"], res["cfop"], res["cbenef"],
                    res["cst_pis"], res["cst_cofins"], res["status"], res["obs"], dados_json
                ))
                qtd_proc += 1

            conn.commit()
            conn.close()
            pop_map.destroy()
            carregar_grade()
            messagebox.showinfo("Processado", f"{qtd_proc} produtos analisados pelo Motor Tributário SP!")

        ctk.CTkButton(pop_map, text="🚀 Processar e Classificar Produtos", fg_color="#2f855a", height=38, width=300, command=processar_mapeamento).pack(pady=12)
        pop_map.lift()
        pop_map.focus_force()

    def exportar_planilha_saneada():
        conn = conectar()
        itens = conn.execute("SELECT * FROM saneamento_itens WHERE empresa_cnpj = ? ORDER BY id", (empresa_ativa["cnpj"],)).fetchall()
        conn.close()
        if not itens:
            messagebox.showwarning("Aviso", "Importe e classifique uma planilha antes de exportar.")
            return

        caminho = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=f"Cadastro_Saneado_{empresa_ativa['cnpj']}.xlsx",
            filetypes=[("Planilha Excel", "*.xlsx")]
        )
        if not caminho:
            return

        linhas_saneadas = []
        linhas_obs = []
        for it in itens:
            base = json.loads(it["dados_originais_json"]) if it["dados_originais_json"] else {}
            base["NCM_SANEADO"] = it["ncm_corrigido"]
            base["CEST_SANEADO"] = it["cest"]
            base["CST_CSOSN_ICMS_SAIDA"] = it["cst_icms"]
            base["ALIQ_ICMS_SAIDA"] = it["aliq_icms"]
            base["CFOP_SAIDA_SP"] = it["cfop_saida"]
            base["CBENEF_SP"] = it["cbenef"]
            base["CST_PIS_SAIDA"] = it["cst_pis"]
            base["CST_COFINS_SAIDA"] = it["cst_cofins"]
            base["STATUS_AUDITORIA"] = it["status_auditoria"]
            base["OBSERVACAO_FISCAL"] = it["observacao"]
            linhas_saneadas.append(base)

            if it["status_auditoria"] == "REVISAR" or "⚠️" in (it["observacao"] or ""):
                linhas_obs.append({
                    "Código": it["codigo_produto"],
                    "Descrição": it["descricao_original"],
                    "NCM Antigo": it["ncm_original"],
                    "NCM Sugerido": it["ncm_corrigido"],
                    "Status": it["status_auditoria"],
                    "Ponto de Atenção / Base Legal": it["observacao"]
                })

        with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
            pd.DataFrame(linhas_saneadas).to_excel(writer, sheet_name="Cadastro_Saneado", index=False)
            if linhas_obs:
                pd.DataFrame(linhas_obs).to_excel(writer, sheet_name="Pontos_de_Atencao", index=False)

        messagebox.showinfo("Exportado", f"Arquivo Excel gerado com sucesso!\n{caminho}")

    def reprocessar_planilha_atual():
        conn = conectar()
        cur = conn.cursor()
        itens = cur.execute("SELECT id, descricao_original, ncm_original FROM saneamento_itens WHERE empresa_cnpj = ?", (empresa_ativa["cnpj"],)).fetchall()
        if not itens:
            conn.close()
            messagebox.showwarning("Aviso", "Nenhuma planilha carregada na tela para reprocessar.")
            return

        regime = empresa_ativa.get("regime_tributario", "Lucro Presumido")
        for it in itens:
            res = classificar_produto_por_descricao(it["descricao_original"], it["ncm_original"], regime, conn)
            cur.execute("""
            UPDATE saneamento_itens
            SET ncm_corrigido = ?, cest = ?, cst_icms = ?, aliq_icms = ?, cfop_saida = ?,
                cbenef = ?, cst_pis = ?, cst_cofins = ?, status_auditoria = ?, observacao = ?
            WHERE id = ?
            """, (res["ncm"], res["cest"], res["cst_icms"], res["aliq_icms"], res["cfop"], res["cbenef"], res["cst_pis"], res["cst_cofins"], res["status"], res["obs"], it["id"]))

        conn.commit()
        conn.close()
        carregar_grade()
        messagebox.showinfo("Atualizado", f"{len(itens)} produtos reclassificados com a Matriz de Regras atualizada!")


    ctk.CTkButton(barra, text="📥 1. Importar Planilha do Cliente", fg_color="#2b6cb0", command=importar_planilha_cliente).pack(side="left", padx=(12, 8), pady=8)
    ctk.CTkButton(barra, text="📤 3. Exportar Excel Corrigido (.xlsx)", fg_color="#2f855a", command=exportar_planilha_saneada).pack(side="left", padx=4, pady=8)
    ctk.CTkButton(barra, text="🔄 2. Reaplicar Regras na Grade", fg_color="#6b46c1", command=reprocessar_planilha_atual).pack(side="left", padx=4, pady=8)


    cols = ("id", "cod", "desc", "ncm_orig", "ncm_novo", "cest", "cst", "aliq", "cfop", "cbenef", "pis", "cof", "status", "obs")
    tree = ttk.Treeview(area_conteudo, columns=cols, show="headings", height=11)
    headers = ["ID", "Cód.", "Descrição Produto", "NCM Ant.", "NCM Novo", "CEST", "CST/CSOSN", "Alíq %", "CFOP", "cBenef", "PIS", "COF", "Status", "Observação / Regra Legal"]
    widths = [45, 70, 210, 75, 75, 70, 75, 55, 60, 75, 45, 45, 95, 260]
    ordem_san = {"col": "id", "reverso": False}

    def ordenar_coluna_san(col_clicada):
        if ordem_san["col"] == col_clicada:
            ordem_san["reverso"] = not ordem_san["reverso"]
        else:
            ordem_san["col"] = col_clicada
            ordem_san["reverso"] = False

        for c, h in zip(cols, headers):
            seta = (" ▼" if ordem_san["reverso"] else " ▲") if c == col_clicada else ""
            tree.heading(c, text=h + seta)

        itens = [(tree.set(k, col_clicada), k) for k in tree.get_children("")]

        def chave_ord(par):
            val = par[0]
            if col_clicada in ("id", "aliq", "ncm_orig", "ncm_novo", "cest", "cfop"):
                try:
                    return float(str(val).replace(",", "."))
                except ValueError:
                    return 0.0
            return str(val).lower()

        itens.sort(key=chave_ord, reverse=ordem_san["reverso"])
        for idx, (_, k) in enumerate(itens):
            tree.move(k, "", idx)

    for c, h, w in zip(cols, headers, widths):
        tree.heading(c, text=h, command=lambda col_c=c: ordenar_coluna_san(col_c))
        tree.column(c, width=w, anchor="center" if c not in ("desc", "obs") else "w")
    tree.pack(fill="both", expand=True, pady=(0, 8))

    painel_ed = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=10)
    painel_ed.pack(fill="x")

    ctk.CTkLabel(painel_ed, text="✏️ 2. Correção Manual & Aprendizado do Banco (Selecione uma linha acima):",
                 font=("Arial", 13, "bold"), text_color="#68d391").grid(row=0, column=0, columnspan=10, sticky="w", padx=12, pady=(8, 4))

    campos = {}
    defs = [
        ("id", "ID:", 50, 1, 0), ("ncm", "NCM:", 90, 1, 2), ("cest", "CEST:", 85, 1, 4),
        ("cst", "CST/CSOSN:", 75, 1, 6), ("aliq", "Alíq %:", 65, 1, 8),
        ("cfop", "CFOP Saída:", 75, 2, 0), ("cbenef", "cBenef SP:", 90, 2, 2),
        ("pis", "CST PIS:", 65, 2, 4), ("cof", "CST COFINS:", 65, 2, 6),
    ]
    for k, rot, larg, r, c in defs:
        ctk.CTkLabel(painel_ed, text=rot, font=("Arial", 11)).grid(row=r, column=c, padx=(10, 4), pady=4, sticky="e")
        ent = ctk.CTkEntry(painel_ed, width=larg, height=28)
        ent.grid(row=r, column=c + 1, padx=(0, 8), pady=4, sticky="w")
        campos[k] = ent

    ctk.CTkLabel(painel_ed, text="Obs. Fiscal:", font=("Arial", 11)).grid(row=3, column=0, padx=(10, 4), pady=4, sticky="e")
    ent_obs = ctk.CTkEntry(painel_ed, width=540, height=28)
    ent_obs.grid(row=3, column=1, columnspan=7, padx=(0, 8), pady=4, sticky="w")

    lbl_desc_sel = ctk.CTkLabel(painel_ed, text="", font=("Arial", 11, "bold"), text_color="#63b3ed")
    lbl_desc_sel.grid(row=0, column=5, columnspan=5, sticky="e", padx=12)

    def carregar_grade():
        for i in tree.get_children():
            tree.delete(i)
        filtro = cmb_filtro_st.get()
        termo = ent_busca_san.get().strip().lower()

        conn = conectar()
        if filtro == "Todos":
            rows = conn.execute("SELECT * FROM saneamento_itens WHERE empresa_cnpj = ? ORDER BY id", (empresa_ativa["cnpj"],)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM saneamento_itens WHERE empresa_cnpj = ? AND status_auditoria = ? ORDER BY id", (empresa_ativa["cnpj"], filtro)).fetchall()
        conn.close()

        for r in rows:
            linha = (
                r["id"], r["codigo_produto"], r["descricao_original"], r["ncm_original"], r["ncm_corrigido"],
                r["cest"], r["cst_icms"], f"{r['aliq_icms']:.2f}", r["cfop_saida"], r["cbenef"],
                r["cst_pis"], r["cst_cofins"], r["status_auditoria"], r["observacao"]
            )
            if not termo or any(termo in str(v).lower() for v in linha):
                tree.insert("", "end", values=linha)

    def ao_selecionar(_event):
        sel = tree.selection()
        if not sel:
            return
        v = tree.item(sel[0])["values"]
        lbl_desc_sel.configure(text=f"Produto: {str(v[2])[:45]}")
        mapa = {"id": v[0], "ncm": v[4], "cest": v[5], "cst": v[6], "aliq": v[7], "cfop": v[8], "cbenef": v[9], "pis": v[10], "cof": v[11]}
        for k, val in mapa.items():
            campos[k].delete(0, "end")
            campos[k].insert(0, str(val))
        ent_obs.delete(0, "end")
        ent_obs.insert(0, str(v[13]))

    def salvar_e_ensinar():
        if not campos["id"].get().strip():
            return
        validar_usuario_ativo(usuario_logado["id"])
        item_id = int(campos["id"].get())
        ncm_v = re.sub(r"\D", "", campos["ncm"].get())
        cest_v = re.sub(r"\D", "", campos["cest"].get())
        cst_v = campos["cst"].get().strip()
        aliq_v = float(campos["aliq"].get().replace(",", ".") or 0.0)
        cfop_v = campos["cfop"].get().strip()
        cbenef_v = campos["cbenef"].get().strip().upper()
        pis_v = campos["pis"].get().strip()
        cof_v = campos["cof"].get().strip()
        obs_v = ent_obs.get().strip()

        conn = conectar()
        cur = conn.cursor()
        row = cur.execute("SELECT descricao_original FROM saneamento_itens WHERE id = ?", (item_id,)).fetchone()
        if row:
            termo_norm = _normalizar_texto(row["descricao_original"])
            cur.execute("""
            UPDATE saneamento_itens
            SET ncm_corrigido = ?, cest = ?, cst_icms = ?, aliq_icms = ?, cfop_saida = ?,
                cbenef = ?, cst_pis = ?, cst_cofins = ?, status_auditoria = 'VALIDADO_MANUAL', observacao = ?
            WHERE id = ?
            """, (ncm_v, cest_v, cst_v, aliq_v, cfop_v, cbenef_v, pis_v, cof_v, obs_v, item_id))

            cur.execute("""
            INSERT INTO historico_aprendizado (
                termo_normalizado, ncm_validado, cest_validado, cst_icms_validado,
                aliq_icms_validada, cfop_validado, cbenef_validado, cst_pis_validado,
                cst_cofins_validado, usuario_id, data_validacao
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(termo_normalizado) DO UPDATE SET
                ncm_validado = excluded.ncm_validado,
                cest_validado = excluded.cest_validado,
                cst_icms_validado = excluded.cst_icms_validado,
                aliq_icms_validada = excluded.aliq_icms_validada,
                cfop_validado = excluded.cfop_validado,
                cbenef_validado = excluded.cbenef_validado,
                cst_pis_validado = excluded.cst_pis_validado,
                cst_cofins_validado = excluded.cst_cofins_validado,
                usuario_id = excluded.usuario_id,
                data_validacao = excluded.data_validacao
            """, (termo_norm, ncm_v, cest_v, cst_v, aliq_v, cfop_v, cbenef_v, pis_v, cof_v, usuario_logado["id"], agora_str()))

        conn.commit()
        conn.close()
        carregar_grade()
        messagebox.showinfo("Aprendizado Gravado", "Item corrigido e regra salva na memória permanente do banco!")

    ctk.CTkButton(painel_ed, text="💾 Salvar & Ensinar ao Banco", fg_color="#2f855a", height=32, command=salvar_e_ensinar).grid(row=2, column=8, columnspan=2, rowspan=2, padx=10, pady=4, sticky="ew")

    tree.bind("<<TreeviewSelect>>", ao_selecionar)
    carregar_grade()

    # ==========================================================================
