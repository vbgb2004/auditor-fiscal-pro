import json
import threading
from datetime import datetime
from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk
import pandas as pd

from banco import conectar, inicializar_banco, limpar_numeros, agora_str, notificar_alteracao_banco
from base_fiscal_sp import conectar_base_fiscal, inicializar_base_fiscal_sp, importar_casos_teste_planilha
from ia_fiscal import (
    analisar_produto_completo, carregar_config_ia, salvar_config_ia, executar_benchmark_provedores
)

def _deduzir_crt_empresa(regime_str):
    r = str(regime_str or "")
    if r == "Simples Nacional Puro":
        return 1
    if r == "Simples Nacional Híbrido":
        return 2
    return 3

def _carregar_contexto_empresa(cnpj_emp):
    conn = conectar()
    conn.execute("""
    CREATE TABLE IF NOT EXISTS empresas_contexto_saneamento (
        empresa_cnpj TEXT PRIMARY KEY,
        regime_carnes TEXT DEFAULT 'NAO_OPTANTE',
        premissa_origem TEXT DEFAULT 'REVISAO_MANUAL'
    )
    """)
    row = conn.execute("SELECT * FROM empresas_contexto_saneamento WHERE empresa_cnpj = ?", (cnpj_emp,)).fetchone()
    conn.commit()
    conn.close()
    if row:
        return dict(row)
    return {"regime_carnes": "NAO_OPTANTE", "premissa_origem": "REVISAO_MANUAL"}

def _salvar_contexto_empresa(cnpj_emp, regime_carnes, premissa_origem):
    conn = conectar()
    conn.execute("""
    INSERT INTO empresas_contexto_saneamento (empresa_cnpj, regime_carnes, premissa_origem)
    VALUES (?, ?, ?)
    ON CONFLICT(empresa_cnpj) DO UPDATE SET
        regime_carnes = excluded.regime_carnes,
        premissa_origem = excluded.premissa_origem
    """, (cnpj_emp, regime_carnes, premissa_origem))
    conn.commit()
    conn.close()

def montar_tela_saneamento(area_conteudo, empresa_ativa, usuario_id):
    if not empresa_ativa:
        ctk.CTkLabel(area_conteudo, text="⚠️ Selecione uma empresa no topo para sanear o cadastro de produtos.", font=("Arial", 16)).pack(pady=50)
        return

    inicializar_banco()
    inicializar_base_fiscal_sp()
    cnpj_emp = empresa_ativa["cnpj"]
    crt_emp = _deduzir_crt_empresa(empresa_ativa.get("regime_tributario"))
    ctx_salvo = _carregar_contexto_empresa(cnpj_emp)

    # ==========================================================================
    # CABEÇALHO DE CONTEXTO FISCAL PERSISTENTE POR EMPRESA
    # ==========================================================================
    topo = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    topo.pack(fill="x", pady=(0, 6))
    ctk.CTkLabel(
        topo,
        text=f"🤖 Saneamento Fiscal com IA + Validador SP • {empresa_ativa['razao_social']} (CRT {crt_emp} | {empresa_ativa.get('regime_tributario', '')})",
        font=("Arial", 17, "bold")
    ).pack(side="left")

    ctx_bar = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=8)
    ctx_bar.pack(fill="x", pady=(0, 6))

    def ao_mudar_contexto(_val=None):
        _salvar_contexto_empresa(cnpj_emp, cmb_carnes.get(), cmb_origem.get())

    ctk.CTkLabel(ctx_bar, text="Carnes (Dec. 62.647):").grid(row=0, column=0, padx=(10, 4), pady=6, sticky="e")
    cmb_carnes = ctk.CTkComboBox(
        ctx_bar, width=215,
        values=["NAO_OPTANTE", "ACOUGUE_ART1", "SUPERMERCADO_ART2A"],
        command=ao_mudar_contexto
    )
    cmb_carnes.set(ctx_salvo.get("regime_carnes", "NAO_OPTANTE"))
    cmb_carnes.grid(row=0, column=1, padx=(0, 10), pady=6)

    ctk.CTkLabel(ctx_bar, text="Origem Indefinida:").grid(row=0, column=2, padx=(4, 4), pady=6, sticky="e")
    cmb_origem = ctk.CTkComboBox(
        ctx_bar, width=180,
        values=["REVISAO_MANUAL", "PRESUMIR_REVENDA", "PRESUMIR_FAB_PROPRIA"],
        command=ao_mudar_contexto
    )
    cmb_origem.set(ctx_salvo.get("premissa_origem", "REVISAO_MANUAL"))
    cmb_origem.grid(row=0, column=3, padx=(0, 10), pady=6)

    ctk.CTkLabel(ctx_bar, text="Data-Base:").grid(row=0, column=4, padx=(4, 4), pady=6, sticky="e")
    ent_data_base = ctk.CTkEntry(ctx_bar, width=100)
    ent_data_base.insert(0, datetime.now().strftime("%Y-%m-%d"))
    ent_data_base.grid(row=0, column=5, padx=(0, 10), pady=6)

    cfg_atual = carregar_config_ia()
    ctk.CTkLabel(ctx_bar, text="Motor IA:").grid(row=0, column=6, padx=(4, 4), pady=6, sticky="e")
    cmb_provedor = ctk.CTkComboBox(
        ctx_bar, width=185,
        values=["DETERMINISTICO_LOCAL", "GEMINI", "OPENAI", "GROQ", "OLLAMA"]
    )
    cmb_provedor.set(cfg_atual.get("provedor_ativo", "DETERMINISTICO_LOCAL"))
    cmb_provedor.grid(row=0, column=7, padx=(0, 8), pady=6)

    def abrir_config_provedores():
        pop = ctk.CTkToplevel(area_conteudo)
        pop.title("Configuração de Provedores de IA & Chaves API")
        pop.geometry("560x430")
        c = carregar_config_ia()

        ctk.CTkLabel(pop, text="🔑 Chaves API e Modelos (Armazenados apenas localmente)", font=("Arial", 14, "bold")).pack(pady=(12, 8))
        frm = ctk.CTkFrame(pop, fg_color="#1e2022")
        frm.pack(fill="both", expand=True, padx=16, pady=6)

        campos = {}
        linhas_cfg = [
            ("Google Gemini API Key:", "gemini_api_key", True),
            ("Modelo Gemini:", "gemini_modelo", False),
            ("OpenAI API Key:", "openai_api_key", True),
            ("Modelo OpenAI:", "openai_modelo", False),
            ("Groq API Key:", "groq_api_key", True),
            ("Modelo Groq:", "groq_modelo", False),
            ("URL Ollama Local:", "ollama_url", False),
            ("Modelo Ollama:", "ollama_modelo", False),
        ]
        for idx, (lbl, chave, secreto) in enumerate(linhas_cfg):
            ctk.CTkLabel(frm, text=lbl).grid(row=idx, column=0, padx=10, pady=5, sticky="e")
            ent = ctk.CTkEntry(frm, width=300, show="*" if secreto else "")
            ent.insert(0, str(c.get(chave) or ""))
            ent.grid(row=idx, column=1, padx=10, pady=5, sticky="w")
            campos[chave] = ent

        def salvar_cfg():
            novo = {k: v.get().strip() for k, v in campos.items()}
            novo["provedor_ativo"] = cmb_provedor.get()
            salvar_config_ia(novo)
            pop.destroy()
            messagebox.showinfo("Salvo", "Configurações de IA salvas com segurança!")

        ctk.CTkButton(pop, text="💾 Salvar Configurações IA", fg_color="#2f855a", command=salvar_cfg).pack(pady=10)

    ctk.CTkButton(ctx_bar, text="⚙️ Chaves IA", width=95, fg_color="gray35", command=abrir_config_provedores).grid(row=0, column=8, padx=(0, 10), pady=6)

    # ==========================================================================
    # BARRA DE AÇÕES + BARRA DE PESQUISA & FILTRO INSTANTÂNEO
    # ==========================================================================
    acoes = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    acoes.pack(fill="x", pady=(0, 4))

    barra_busca = ctk.CTkFrame(area_conteudo, fg_color="#181a1c", corner_radius=6)
    barra_busca.pack(fill="x", pady=(0, 6))

    ctk.CTkLabel(barra_busca, text="🔍 Buscar Produto / NCM / cBenef:", font=("Arial", 12)).pack(side="left", padx=(10, 6), pady=5)
    ent_busca = ctk.CTkEntry(barra_busca, width=330, placeholder_text="Digite descrição, código, NCM ou CEST...")
    ent_busca.pack(side="left", padx=(0, 12), pady=5)

    ctk.CTkLabel(barra_busca, text="Filtrar Status:", font=("Arial", 12)).pack(side="left", padx=(4, 6), pady=5)
    cmb_filtro_st = ctk.CTkComboBox(
        barra_busca, width=195,
        values=["TODOS", "CONCLUIDA", "CONCLUIDA_COM_ALERTAS", "REVISAO_MANUAL", "APROVADO", "IMPORTADO"]
    )
    cmb_filtro_st.set("TODOS")
    cmb_filtro_st.pack(side="left", padx=(0, 12), pady=5)

    lbl_contagem = ctk.CTkLabel(barra_busca, text="0 itens", font=("Arial", 11, "bold"), text_color="#68d391")
    lbl_contagem.pack(side="right", padx=12)

    prog_bar = ctk.CTkProgressBar(area_conteudo, height=7)
    prog_bar.set(0)
    prog_bar.pack(fill="x", pady=(0, 5))

    # ==========================================================================
    # GRADE ANTES -> DEPOIS COM ORDENAÇÃO POR CLIQUE NAS COLUNAS
    # ==========================================================================
    cols = (
        "id", "cod", "desc", "ncm_ant", "ncm_sug", "origem", "cst",
        "aliq_nom", "red_bc", "carga_ef", "cest", "cbenef", "pis_cof", "conf", "status"
    )
    headers = [
        "ID", "Cód.", "Descrição Produto", "NCM Atual", "NCM Sugerido", "Origem", "CST/CSOSN",
        "Alíq. Nom.", "Red. BC %", "Carga Efet.", "CEST", "cBenef", "PIS/COF", "Conf. %", "Status Auditoria"
    ]
    widths = [42, 70, 235, 78, 82, 95, 75, 72, 70, 75, 70, 72, 65, 62, 130]

    frame_tree = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    frame_tree.pack(fill="both", expand=True)
    frame_tree.grid_rowconfigure(0, weight=1)
    frame_tree.grid_columnconfigure(0, weight=1)

    tree = ttk.Treeview(frame_tree, columns=cols, show="headings", selectmode="extended", height=9)
    scroll_y = ttk.Scrollbar(frame_tree, orient="vertical", command=tree.yview)
    scroll_x = ttk.Scrollbar(frame_tree, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

    tree.grid(row=0, column=0, sticky="nsew")
    scroll_y.grid(row=0, column=1, sticky="ns")
    scroll_x.grid(row=1, column=0, sticky="ew")

    ordem_colunas = {}
    def ordenar_por_coluna(col_id):
        reverso = ordem_colunas.get(col_id, False)
        dados_lista = [(tree.set(k, col_id), k) for k in tree.get_children("")]
        def chave_ord(par):
            val = str(par[0]).replace("%", "").replace(",", ".").strip()
            try:
                return (0, float(val))
            except ValueError:
                return (1, val.upper())
        dados_lista.sort(key=chave_ord, reverse=reverso)
        for idx, (_val, k) in enumerate(dados_lista):
            tree.move(k, "", idx)
        ordem_colunas[col_id] = not reverso

    for c, h, w in zip(cols, headers, widths):
        tree.heading(c, text=h, command=lambda col=c: ordenar_por_coluna(col))
        tree.column(c, width=w, minwidth=w, stretch=False, anchor="center" if c != "desc" else "w")
    

    # ==========================================================================
    # PAINEL DE DETALHE LEGAL, VIGÊNCIA E AUDITORIA
    # ==========================================================================
    painel_det = ctk.CTkFrame(area_conteudo, fg_color="#182232", corner_radius=8, border_width=1, border_color="#2b6cb0")
    painel_det.pack(fill="x", pady=(6, 0))

    lbl_det_titulo = ctk.CTkLabel(
        painel_det,
        text="📜 Detalhe da Base Legal, Vigência & Evidências (Clique em um produto acima para auditar)",
        font=("Arial", 12, "bold"), text_color="#63b3ed"
    )
    lbl_det_titulo.pack(anchor="w", padx=12, pady=(6, 2))

    txt_detalhe = ctk.CTkTextbox(painel_det, height=80, font=("Arial", 11))
    txt_detalhe.pack(fill="x", padx=10, pady=(0, 8))

    def carregar_grade(*_args):
        for i in tree.get_children():
            tree.delete(i)
        termo = ent_busca.get().strip().upper()
        st_filtro = cmb_filtro_st.get()

        conn = conectar()
        rows = conn.execute("SELECT * FROM saneamento_itens WHERE empresa_cnpj = ? ORDER BY id", (cnpj_emp,)).fetchall()
        conn.close()

        exibidos = 0
        for r in rows:
            d = dict(r)
            if st_filtro != "TODOS" and d["status_auditoria"] != st_filtro:
                continue
            texto_busca = f"{d['codigo_produto']} {d['descricao_original']} {d['ncm_original']} {d['ncm_corrigido']} {d['cest']} {d['cbenef']}".upper()
            if termo and termo not in texto_busca:
                continue

            conf_str = f"{float(d.get('confianca_pct') or 0):.0f}%" if str(d.get("confianca_pct") or "").strip() else "-"
            aliq_n = f"{float(d.get('aliq_nominal') or d.get('aliq_icms') or 0):.2f}%"
            red_b = f"{float(d.get('reducao_base_pct') or 0):.2f}%"
            carga_e = f"{float(d.get('carga_efetiva') if str(d.get('carga_efetiva') or '').strip() != '' else (d.get('aliq_icms') or 0)):.2f}%"
            tree.insert("", "end", values=(
                d["id"], d["codigo_produto"], str(d["descricao_original"])[:38],
                d["ncm_original"], d["ncm_corrigido"], d.get("origem_sugerida") or "-",
                d["cst_icms"], aliq_n, red_b, carga_e, d["cest"], d["cbenef"],
                f"{d['cst_pis']}/{d['cst_cofins']}", conf_str, d["status_auditoria"]
            ))
            exibidos += 1
        lbl_contagem.configure(text=f"{exibidos} de {len(rows)} itens")

    ent_busca.bind("<KeyRelease>", carregar_grade)
    cmb_filtro_st.configure(command=carregar_grade)

    def ao_selecionar_item(_event=None):
        sel = tree.selection()
        if not sel:
            return
        item_id = tree.item(sel[0])["values"][0]
        conn = conectar()
        row = conn.execute("SELECT * FROM saneamento_itens WHERE id = ?", (item_id,)).fetchone()
        conn.close()
        if not row:
            return
        d = dict(row)
        lbl_det_titulo.configure(text=f"📜 Auditoria Legal • [{d['codigo_produto']}] {d['descricao_original']} | Status: {d['status_auditoria']}")
        txt_detalhe.delete("1.0", "end")
        texto_info = (
            f"• Fundamento / Justificativa: {d.get('observacao') or ''}\n"
            f"• Fontes Oficiais Recuperadas: {d.get('fontes_legais') or 'Nenhuma'}\n"
            f"• Alertas de Vigência / Transição: {d.get('alertas_vigencia') or 'Nenhum alerta pendente'}"
        )
        txt_detalhe.insert("1.0", texto_info)

    tree.bind("<<TreeviewSelect>>", ao_selecionar_item)

    def importar_planilha_produtos():
        arq = filedialog.askopenfilename(filetypes=[("Planilhas", "*.xlsx *.csv")])
        if not arq:
            return
        df = pd.read_excel(arq) if arq.lower().endswith(".xlsx") else pd.read_csv(arq, sep=None, engine="python")
        df = df.fillna("")
        col_cod = next((c for c in df.columns if "cod" in c.lower()), df.columns[0])
        col_desc = next((c for c in df.columns if "desc" in c.lower() or "prod" in c.lower() or "nome" in c.lower()), df.columns[1] if len(df.columns) > 1 else df.columns[0])
        col_ncm = next((c for c in df.columns if "ncm" in c.lower()), None)

        conn = conectar()
        cur = conn.cursor()
        cur.execute("DELETE FROM saneamento_itens WHERE empresa_cnpj = ?", (cnpj_emp,))
        for idx, r in df.iterrows():
            desc = str(r[col_desc]).strip()
            if not desc:
                continue
            cod = str(r[col_cod]).strip() or f"ITEM-{idx+1}"
            ncm = limpar_numeros(str(r[col_ncm])) if col_ncm else ""
            cur.execute("""
            INSERT INTO saneamento_itens (
                empresa_cnpj, codigo_produto, descricao_original, ncm_original, ncm_corrigido, status_auditoria
            ) VALUES (?, ?, ?, ?, ?, 'IMPORTADO')
            """, (cnpj_emp, cod, desc, ncm, ncm))
        conn.commit()
        conn.close()
        carregar_grade()
        messagebox.showinfo("Importado", "Planilha carregada! Clique em '🤖 2. Auditar Lote com IA' para analisar.")

    def executar_auditoria_ia():
        _salvar_contexto_empresa(cnpj_emp, cmb_carnes.get(), cmb_origem.get())
        salvar_config_ia({"provedor_ativo": cmb_provedor.get()})
        conn = conectar()
        itens = [dict(r) for r in conn.execute("SELECT * FROM saneamento_itens WHERE empresa_cnpj = ? ORDER BY id", (cnpj_emp,)).fetchall()]
        conn.close()
        if not itens:
            messagebox.showwarning("Aviso", "Importe uma planilha ou carregue produtos do cadastro primeiro.")
            return

        ctx = {
            "data_base": ent_data_base.get().strip() or datetime.now().strftime("%Y-%m-%d"),
            "crt": crt_emp,
            "regime_carnes": cmb_carnes.get(),
            "premissa_origem": cmb_origem.get(),
            "operacao": "VENDA_INTERNA",
            "destinatario": "CONSUMIDOR_FINAL",
            "finalidade": "REVENDA",
        }
        prov = cmb_provedor.get()

        def worker():
            conn_w = conectar()
            cur_w = conn_w.cursor()
            total = len(itens)
            for idx, it in enumerate(itens, start=1):
                prod = {"descricao_original": it["descricao_original"], "ncm_cadastrado": it["ncm_original"]}
                res = analisar_produto_completo(prod, ctx, provedor_forcado=prov)
                ic = res["icms"]
                pc = res["pis_cofins"]
                cod_fiscal = ic["csosn"] if crt_emp in (1, 4) else ic["cst"]

                justificativa = " | ".join(res["regras_testadas"])
                if res.get("explicacao_ia"):
                    justificativa = f"[IA {prov}] {res['explicacao_ia']} || {justificativa}"
                if res["erros_validador"]:
                    justificativa = "⚠️ BLOQUEIO VALIDADOR: " + "; ".join(e["mensagem"] for e in res["erros_validador"]) + " || " + justificativa

                backup_json = json.dumps({
                    "ncm": it["ncm_original"],
                    "cst": it.get("cst_icms") or "",
                    "aliq": it.get("aliq_icms") or 0.0,
                    "cfop": it.get("cfop_saida") or "5102",
                    "cest": it.get("cest") or "",
                    "cbenef": it.get("cbenef") or "",
                }, ensure_ascii=False)

                cur_w.execute("""
                UPDATE saneamento_itens
                SET ncm_corrigido = ?, origem_sugerida = ?, cest = ?, cst_icms = ?,
                    aliq_icms = ?, aliq_nominal = ?, reducao_base_pct = ?, carga_efetiva = ?,
                    cfop_saida = ?, cbenef = ?, cst_pis = ?, cst_cofins = ?,
                    confianca_pct = ?, fontes_legais = ?, alertas_vigencia = ?,
                    backup_anterior_json = ?, status_auditoria = ?, observacao = ?
                WHERE id = ?
                """, (
                    res["ncm"]["sugerido"] or it["ncm_original"],
                    res["origem"]["origem"],
                    ic["cest"],
                    cod_fiscal,
                    ic["carga_efetiva"],
                    str(ic["aliquota_nominal"]),
                    str(ic["reducao_base_pct"]),
                    str(ic["carga_efetiva"]),
                    ic["cfop"],
                    ic["cbenef"],
                    pc["cst_pis"],
                    pc["cst_cofins"],
                    str(round(res["confianca"] * 100, 1)),
                    ", ".join(res["fontes_utilizadas"]),
                    " | ".join(res["alertas"]),
                    backup_json,
                    res["status"],
                    justificativa,
                    it["id"]
                ))
                if idx % 10 == 0 or idx == total:
                    conn_w.commit()
                    area_conteudo.after(0, lambda v=idx / total: prog_bar.set(v))

            conn_w.close()
            area_conteudo.after(0, lambda: (carregar_grade(), messagebox.showinfo("Concluído", f"Auditoria IA finalizada para {total} produtos!")))

        threading.Thread(target=worker, daemon=True).start()

    def aprovar_selecionados():
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Aviso", "Selecione um ou mais itens na grade para aprovar.")
            return
        ids = [tree.item(s)["values"][0] for s in sel]
        conn = conectar()
        cur = conn.cursor()
        aprovados = bloqueados = 0
        for item_id in ids:
            row = cur.execute("SELECT * FROM saneamento_itens WHERE id = ?", (item_id,)).fetchone()
            if not row:
                continue
            d = dict(row)
            if len(ids) > 1 and (d["status_auditoria"] == "REVISAO_MANUAL" or "ORIGEM_PRESUMIDA" in str(d.get("alertas_vigencia") or "")):
                bloqueados += 1
                continue

            cur.execute("UPDATE saneamento_itens SET status_auditoria = 'APROVADO', aprovado_por = ? WHERE id = ?", (str(usuario_id), item_id))
            cur.execute("""
            INSERT INTO produtos (empresa_cnpj, codigo_produto, descricao, ncm, cest)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(empresa_cnpj, codigo_produto) DO UPDATE SET
                ncm = excluded.ncm,
                cest = excluded.cest
            """, (cnpj_emp, d["codigo_produto"], d["descricao_original"], d["ncm_corrigido"], d["cest"]))
            aprovados += 1

        notificar_alteracao_banco(conn)
        conn.commit()
        conn.close()
        carregar_grade()
        msg = f"✅ {aprovados} produto(s) aprovado(s) e gravado(s) no cadastro!"
        if bloqueados:
            msg += f"\n⚠️ {bloqueados} item(ns) com REVISAO_MANUAL ou ORIGEM_PRESUMIDA foram bloqueados na aprovação em lote (aprove individualmente após conferir)."
        messagebox.showinfo("Aprovação Fiscal", msg)

    def desfazer_aprovacao():
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Aviso", "Selecione um item aprovado para desfazer (rollback).")
            return
        item_id = tree.item(sel[0])["values"][0]
        conn = conectar()
        cur = conn.cursor()
        row = cur.execute("SELECT * FROM saneamento_itens WHERE id = ?", (item_id,)).fetchone()
        if not row or not row["backup_anterior_json"]:
            conn.close()
            messagebox.showwarning("Aviso", "Sem versão anterior registrada para rollback.")
            return
        bk = json.loads(row["backup_anterior_json"])
        cur.execute("""
        UPDATE saneamento_itens
        SET ncm_corrigido = ?, cst_icms = ?, aliq_icms = ?, cfop_saida = ?, cest = ?, cbenef = ?, status_auditoria = 'DESFEITO'
        WHERE id = ?
        """, (bk["ncm"], bk["cst"], bk["aliq"], bk["cfop"], bk["cest"], bk["cbenef"], item_id))
        cur.execute("UPDATE produtos SET ncm = ?, cest = ? WHERE empresa_cnpj = ? AND codigo_produto = ?", (bk["ncm"], bk["cest"], cnpj_emp, row["codigo_produto"]))
        notificar_alteracao_banco(conn)
        conn.commit()
        conn.close()
        carregar_grade()
        messagebox.showinfo("Rollback Concluído", "Alteração desfeita e NCM/CEST originais restaurados!")

    def promover_a_caso_teste():
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Aviso", "Selecione um produto validado para salvar no dataset de testes.")
            return
        item_id = tree.item(sel[0])["values"][0]
        conn = conectar()
        row = conn.execute("SELECT * FROM saneamento_itens WHERE id = ?", (item_id,)).fetchone()
        conn.close()
        if not row:
            return
        d = dict(row)
        conn_b = conectar_base_fiscal()
        qtd = conn_b.execute("SELECT COUNT(*) FROM casos_teste_fiscais").fetchone()[0]
        cod_novo = f"USR-{qtd+1:04d}"
        conn_b.execute("""
        INSERT INTO casos_teste_fiscais (
            codigo_caso, categoria, descricao_produto, ncm_cadastrado, crt,
            regime_carnes, premissa_origem, data_base, ncm_esperado, origem_esperada,
            cst_csosn_esperado, carga_efetiva_esperada, cbenef_esperado, observacao_gabarito
        ) VALUES (?, 'Validado Escritório', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            cod_novo, d["descricao_original"], d["ncm_original"], crt_emp,
            cmb_carnes.get(), cmb_origem.get(), ent_data_base.get().strip(),
            d["ncm_corrigido"], d.get("origem_sugerida") or "REVENDA",
            d["cst_icms"], float(d["aliq_icms"] or 0.0), d["cbenef"] or "",
            f"Promovido da revisão fiscal ({agora_str()})"
        ))
        conn_b.commit()
        conn_b.close()
        messagebox.showinfo("Dataset Expandido", f"Caso '{cod_novo}' adicionado à suíte oficial de validação ({qtd+1} casos totais)!")

    def abrir_benchmark_ia():
        pop = ctk.CTkToplevel(area_conteudo)
        pop.title("⚖️ Benchmark Multi-Provedor & Suíte de Validação Fiscal")
        pop.geometry("960x500")

        conn_b = conectar_base_fiscal()
        total_casos = conn_b.execute("SELECT COUNT(*) FROM casos_teste_fiscais").fetchone()[0]
        conn_b.close()

        topo_b = ctk.CTkFrame(pop, fg_color="#1e2022")
        topo_b.pack(fill="x", padx=12, pady=10)
        ctk.CTkLabel(topo_b, text=f"Dataset Oficial: {total_casos} casos validados", font=("Arial", 13, "bold"), text_color="#68d391").pack(side="left", padx=12, pady=8)

        cols_b = ("prov", "casos", "acertos", "taxa", "abst", "bloq", "lat", "custo")
        tree_b = ttk.Treeview(pop, columns=cols_b, show="headings", height=6)
        for c, h, w in zip(cols_b, ["Provedor IA", "Casos", "Acertos", "Taxa Acerto %", "Abstenções OK", "Bloq. Validador", "Latência Média", "Custo Est./1k"], [170, 75, 80, 110, 115, 115, 120, 110]):
            tree_b.heading(c, text=h)
            tree_b.column(c, width=w, anchor="center")
        tree_b.pack(fill="x", padx=12, pady=6)

        txt_div = ctk.CTkTextbox(pop, height=160, font=("Arial", 11))
        txt_div.pack(fill="both", expand=True, padx=12, pady=6)

        def rodar_bench():
            for i in tree_b.get_children():
                tree_b.delete(i)
            txt_div.delete("1.0", "end")
            provs = ["DETERMINISTICO_LOCAL"]
            if cmb_provedor.get() != "DETERMINISTICO_LOCAL":
                provs.append(cmb_provedor.get())
            res = executar_benchmark_provedores(provs)
            for r in res:
                tree_b.insert("", "end", values=(
                    r["provedor"], r["total_casos"], r["acertos"], f"{r['taxa_acerto_pct']}%",
                    r["abstencoes_corretas"], r["bloqueios_validador"], f"{r['latencia_media_ms']} ms", f"US$ {r['custo_est_1k_usd']:.2f}"
                ))
                txt_div.insert("end", f"=== {r['provedor']} ({r['taxa_acerto_pct']}% acerto) ===\n")
                for d_err in r["divergencias"]:
                    txt_div.insert("end", f"  • {d_err}\n")

        def imp_gabarito():
            arq = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
            if arq:
                n = importar_casos_teste_planilha(arq)
                messagebox.showinfo("Dataset Atualizado", f"{n} casos importados para a suíte de testes!")

        ctk.CTkButton(topo_b, text="▶️ Executar Benchmark Agora", fg_color="#2b6cb0", command=rodar_bench).pack(side="right", padx=8, pady=6)
        ctk.CTkButton(topo_b, text="📥 Importar Casos (.xlsx)", fg_color="#2f855a", command=imp_gabarito).pack(side="right", padx=8, pady=6)

    ctk.CTkButton(acoes, text="📂 1. Importar Planilha", width=155, fg_color="#2b6cb0", command=importar_planilha_produtos).pack(side="left", padx=(0, 6))
    ctk.CTkButton(acoes, text="🤖 2. Auditar Lote com IA", width=175, fg_color="#6b46c1", command=executar_auditoria_ia).pack(side="left", padx=6)
    ctk.CTkButton(acoes, text="✅ 3. Aprovar Selecionados", width=175, fg_color="#2f855a", command=aprovar_selecionados).pack(side="left", padx=6)
    ctk.CTkButton(acoes, text="↩️ Desfazer (Rollback)", width=150, fg_color="#b7791f", command=desfazer_aprovacao).pack(side="left", padx=6)
    ctk.CTkButton(acoes, text="🧪 Promover Caso Teste", width=165, fg_color="gray35", command=promover_a_caso_teste).pack(side="right", padx=4)
    ctk.CTkButton(acoes, text="⚖️ Benchmark IA", width=135, fg_color="gray35", command=abrir_benchmark_ia).pack(side="right", padx=4)

    carregar_grade()
