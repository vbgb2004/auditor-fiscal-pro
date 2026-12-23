import re
from tkinter import ttk, messagebox
import customtkinter as ctk
from banco import conectar, popular_regras_iniciais_sp, notificar_alteracao_banco

def montar_tela_regras(area_conteudo, empresa_ativa, usuario_logado):
    popular_regras_iniciais_sp()

    topo = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    topo.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(topo, text="📚 Matriz de Regras Tributárias SP (Estilo Excel)", font=("Arial", 20, "bold")).pack(side="left")

    def restaurar_matriz_codigo():
        if not messagebox.askyesno("Confirmar", "Substituir as regras atuais pela matriz padrão do código (regras_sp.py)?"):
            return
        popular_regras_iniciais_sp(forcar_reset=True)
        carregar_regras()
        messagebox.showinfo("Restaurado", "Matriz padrão recarregada do código!")

    ctk.CTkButton(topo, text="🔄 Recarregar Matriz do Código", fg_color="#b7791f", command=restaurar_matriz_codigo).pack(side="right", padx=8)


    # ==========================================================================
    # BARRA DE FILTROS ESTILO EXCEL
    # ==========================================================================
    barra_filtros = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=8)
    barra_filtros.pack(fill="x", pady=(0, 6))

    ctk.CTkLabel(barra_filtros, text="🔍 Busca Geral:", font=("Arial", 11, "bold")).pack(side="left", padx=(10, 4), pady=8)
    f_geral = ctk.CTkEntry(barra_filtros, width=190, placeholder_text="Palavra, Categoria, Obs...")
    f_geral.pack(side="left", padx=(0, 8), pady=8)

    ctk.CTkLabel(barra_filtros, text="NCM:", font=("Arial", 11)).pack(side="left", padx=(4, 4), pady=8)
    f_ncm = ctk.CTkEntry(barra_filtros, width=90, placeholder_text="Ex: 1601")
    f_ncm.pack(side="left", padx=(0, 8), pady=8)

    ctk.CTkLabel(barra_filtros, text="CEST:", font=("Arial", 11)).pack(side="left", padx=(4, 4), pady=8)
    f_cest = ctk.CTkEntry(barra_filtros, width=85, placeholder_text="Ex: 1708")
    f_cest.pack(side="left", padx=(0, 8), pady=8)

    ctk.CTkLabel(barra_filtros, text="CST:", font=("Arial", 11)).pack(side="left", padx=(4, 4), pady=8)
    f_cst = ctk.CTkEntry(barra_filtros, width=65, placeholder_text="060")
    f_cst.pack(side="left", padx=(0, 8), pady=8)

    ctk.CTkLabel(barra_filtros, text="Alíq %:", font=("Arial", 11)).pack(side="left", padx=(4, 4), pady=8)
    f_aliq = ctk.CTkEntry(barra_filtros, width=65, placeholder_text="4.5")
    f_aliq.pack(side="left", padx=(0, 8), pady=8)

    def limpar_filtros():
        for w in (f_geral, f_ncm, f_cest, f_cst, f_aliq):
            w.delete(0, "end")
        carregar_regras()

    ctk.CTkButton(barra_filtros, text="Filtrar", width=70, command=lambda: carregar_regras()).pack(side="left", padx=4, pady=8)
    ctk.CTkButton(barra_filtros, text="Limpar", width=65, fg_color="gray30", command=limpar_filtros).pack(side="left", padx=4, pady=8)

    ctk.CTkLabel(
        area_conteudo,
        text="💡 Clique no título de qualquer coluna para ordenar (▲ menor→maior / ▼ maior→menor). Regras com ID menor têm prioridade na leitura.",
        text_color="#63b3ed", font=("Arial", 11)
    ).pack(anchor="w", pady=(0, 4))

    # ==========================================================================
    # GRADE DE REGRAS COM ORDENAÇÃO POR COLUNA (ESTILO EXCEL)
    # ==========================================================================
    cols = ("id", "cat", "palavras", "excecoes", "ncm", "cest", "cst", "csosn", "aliq", "cfop", "cbenef", "pis", "cof", "obs")
    headers = ["Prior.(ID)", "Categoria / Artigo", "Palavras-Chave", "Exceções", "NCM", "CEST", "CST", "CSOSN", "Alíq %", "CFOP", "cBenef", "PIS", "COF", "Base Legal / Observação"]
    widths = [65, 165, 210, 130, 75, 70, 48, 52, 55, 52, 72, 42, 42, 230]

    tree = ttk.Treeview(area_conteudo, columns=cols, show="headings", height=10)
    ordem_estado = {"col": "id", "reverso": False}

    def ordenar_coluna(col_clicada):
        if ordem_estado["col"] == col_clicada:
            ordem_estado["reverso"] = not ordem_estado["reverso"]
        else:
            ordem_estado["col"] = col_clicada
            ordem_estado["reverso"] = False

        for c, h in zip(cols, headers):
            seta = (" ▼" if ordem_estado["reverso"] else " ▲") if c == col_clicada else ""
            tree.heading(c, text=h + seta)

        itens = [(tree.set(k, col_clicada), k) for k in tree.get_children("")]

        def chave_ord(par):
            val = par[0]
            if col_clicada in ("id", "aliq", "ncm", "cest", "cst", "csosn", "cfop"):
                try:
                    return float(str(val).replace(",", "."))
                except ValueError:
                    return 0.0
            return str(val).lower()

        itens.sort(key=chave_ord, reverse=ordem_estado["reverso"])
        for idx, (_, k) in enumerate(itens):
            tree.move(k, "", idx)

    for c, h, w in zip(cols, headers, widths):
        tree.heading(c, text=h, command=lambda col_c=c: ordenar_coluna(col_c))
        tree.column(c, width=w, anchor="center" if c not in ("cat", "palavras", "excecoes", "obs") else "w")
    tree.pack(fill="both", expand=True, pady=(0, 8))

    # ==========================================================================
    # PAINEL DE EDIÇÃO / CRIAÇÃO DE REGRAS E PALAVRAS-CHAVE
    # ==========================================================================
    painel = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=10)
    painel.pack(fill="x")

    ctk.CTkLabel(painel, text="✏️ Editor de Regra Tributária (Separe palavras-chave e exceções por vírgula):",
                 font=("Arial", 13, "bold"), text_color="#68d391").grid(row=0, column=0, columnspan=10, sticky="w", padx=12, pady=(8, 4))

    campos = {}
    defs = [
        ("id", "Prior.(ID):", 55, 1, 0),
        ("cat", "Categoria/Artigo:", 210, 1, 2),
        ("ncm", "NCM:", 85, 1, 4),
        ("cest", "CEST:", 80, 1, 6),
        ("aliq", "Alíq %:", 60, 1, 8),
        ("cst", "CST Normal:", 65, 2, 0),
        ("csosn", "CSOSN Simples:", 65, 2, 2),
        ("cfop", "CFOP Saída:", 65, 2, 4),
        ("cbenef", "cBenef SP:", 85, 2, 6),
        ("pis", "PIS:", 50, 2, 8),
    ]
    for k, rot, larg, r, c in defs:
        ctk.CTkLabel(painel, text=rot, font=("Arial", 11)).grid(row=r, column=c, padx=(8, 3), pady=4, sticky="e")
        ent = ctk.CTkEntry(painel, width=larg, height=28)
        ent.grid(row=r, column=c + 1, padx=(0, 6), pady=4, sticky="w")
        campos[k] = ent

    ctk.CTkLabel(painel, text="COFINS:", font=("Arial", 11)).grid(row=3, column=0, padx=(8, 3), pady=4, sticky="e")
    ent_cof = ctk.CTkEntry(painel, width=55, height=28)
    ent_cof.grid(row=3, column=1, padx=(0, 6), pady=4, sticky="w")
    campos["cof"] = ent_cof

    ctk.CTkLabel(painel, text="Palavras-Chave*:", font=("Arial", 11, "bold"), text_color="#63b3ed").grid(row=3, column=2, padx=(8, 3), pady=4, sticky="e")
    ent_palavras = ctk.CTkEntry(painel, width=360, height=28, placeholder_text="Ex: LINGUICA,SALSICHA,MORTADELA")
    ent_palavras.grid(row=3, column=3, columnspan=3, padx=(0, 6), pady=4, sticky="w")

    ctk.CTkLabel(painel, text="Exceções:", font=("Arial", 11, "bold"), text_color="#fc8181").grid(row=3, column=6, padx=(8, 3), pady=4, sticky="e")
    ent_excecoes = ctk.CTkEntry(painel, width=240, height=28, placeholder_text="Ex: TEMPERADA,ENLATADA")
    ent_excecoes.grid(row=3, column=7, columnspan=3, padx=(0, 6), pady=4, sticky="w")

    ctk.CTkLabel(painel, text="Base Legal / Obs:", font=("Arial", 11)).grid(row=4, column=0, padx=(8, 3), pady=4, sticky="e")
    ent_obs = ctk.CTkEntry(painel, width=560, height=28, placeholder_text="Ex: Portaria CAT 68/2019 - CEST 17.083.00")
    ent_obs.grid(row=4, column=1, columnspan=5, padx=(0, 6), pady=4, sticky="w")

    def carregar_regras():
        for i in tree.get_children():
            tree.delete(i)

        conn = conectar()
        rows = conn.execute("SELECT * FROM regras_fiscais_sp ORDER BY id ASC").fetchall()
        conn.close()

        t_geral = f_geral.get().strip().lower()
        t_ncm = f_ncm.get().strip()
        t_cest = f_cest.get().strip()
        t_cst = f_cst.get().strip()
        t_aliq = f_aliq.get().strip().replace(",", ".")

        for r in rows:
            if t_ncm and t_ncm not in str(r["ncm_sugerido"] or ""):
                continue
            if t_cest and t_cest not in str(r["cest_sugerido"] or ""):
                continue
            if t_cst and t_cst not in str(r["cst_icms_normal"] or "") and t_cst not in str(r["csosn_simples"] or ""):
                continue
            if t_aliq:
                try:
                    if abs(float(r["aliq_icms_saida"] or 0.0) - float(t_aliq)) > 0.01:
                        continue
                except ValueError:
                    pass

            linha = (
                r["id"], r["categoria"], r["palavras_chave"], r["excecoes_palavras"] or "",
                r["ncm_sugerido"] or "", r["cest_sugerido"] or "", r["cst_icms_normal"] or "",
                r["csosn_simples"] or "", f"{float(r['aliq_icms_saida'] or 0.0):.2f}",
                r["cfop_saida_sp"] or "", r["cbenef_sp"] or "", r["cst_pis_saida"] or "",
                r["cst_cofins_saida"] or "", r["observacao_legal"] or ""
            )
            if not t_geral or any(t_geral in str(v).lower() for v in linha):
                tree.insert("", "end", values=linha)

    def ao_selecionar(_event):
        sel = tree.selection()
        if not sel:
            return
        v = tree.item(sel[0])["values"]
        mapa = {"id": v[0], "cat": v[1], "ncm": v[4], "cest": v[5], "cst": v[6], "csosn": v[7], "aliq": v[8], "cfop": v[9], "cbenef": v[10], "pis": v[11], "cof": v[12]}
        for k, val in mapa.items():
            campos[k].delete(0, "end")
            campos[k].insert(0, str(val))
        ent_palavras.delete(0, "end")
        ent_palavras.insert(0, str(v[2]))
        ent_excecoes.delete(0, "end")
        ent_excecoes.insert(0, str(v[3]))
        ent_obs.delete(0, "end")
        ent_obs.insert(0, str(v[13]))

    def limpar_formulario():
        for k in campos:
            campos[k].delete(0, "end")
        for w in (ent_palavras, ent_excecoes, ent_obs):
            w.delete(0, "end")

    def salvar_regra(criar_nova=False):
        cat_v = campos["cat"].get().strip().upper()
        pal_v = ent_palavras.get().strip().upper()
        if not cat_v or not pal_v:
            messagebox.showwarning("Obrigatório", "Preencha a Categoria/Artigo e ao menos uma Palavra-Chave.")
            return

        exc_v = ent_excecoes.get().strip().upper()
        ncm_v = re.sub(r"\D", "", campos["ncm"].get())
        cest_v = re.sub(r"\D", "", campos["cest"].get())
        cst_v = campos["cst"].get().strip() or "000"
        csosn_v = campos["csosn"].get().strip() or "102"
        aliq_v = float(campos["aliq"].get().replace(",", ".") or 0.0)
        cfop_v = campos["cfop"].get().strip() or "5102"
        cbenef_v = campos["cbenef"].get().strip().upper()
        pis_v = campos["pis"].get().strip() or "01"
        cof_v = campos["cof"].get().strip() or "01"
        obs_v = ent_obs.get().strip()

        conn = conectar()
        cur = conn.cursor()
        id_txt = campos["id"].get().strip()

        if criar_nova or not id_txt:
            cur.execute("""
            INSERT INTO regras_fiscais_sp (
                categoria, palavras_chave, excecoes_palavras, ncm_sugerido, cest_sugerido,
                cst_icms_normal, csosn_simples, aliq_icms_saida, cfop_saida_sp, cbenef_sp,
                cst_pis_saida, cst_cofins_saida, observacao_legal
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (cat_v, pal_v, exc_v, ncm_v, cest_v, cst_v, csosn_v, aliq_v, cfop_v, cbenef_v, pis_v, cof_v, obs_v))
            msg = "Nova regra criada com sucesso!"
        else:
            cur.execute("""
            UPDATE regras_fiscais_sp
            SET categoria = ?, palavras_chave = ?, excecoes_palavras = ?, ncm_sugerido = ?, cest_sugerido = ?,
                cst_icms_normal = ?, csosn_simples = ?, aliq_icms_saida = ?, cfop_saida_sp = ?, cbenef_sp = ?,
                cst_pis_saida = ?, cst_cofins_saida = ?, observacao_legal = ?
            WHERE id = ?
            """, (cat_v, pal_v, exc_v, ncm_v, cest_v, cst_v, csosn_v, aliq_v, cfop_v, cbenef_v, pis_v, cof_v, obs_v, int(id_txt)))
            msg = f"Regra ID {id_txt} atualizada!"

        notificar_alteracao_banco(conn)
        conn.commit()
        conn.close()
        carregar_regras()
        messagebox.showinfo("Matriz Fiscal", msg)

    def excluir_regra():
        id_txt = campos["id"].get().strip()
        if not id_txt:
            messagebox.showwarning("Aviso", "Selecione uma regra na grade para excluir.")
            return
        if not messagebox.askyesno("Confirmar", f"Deseja excluir a regra ID {id_txt}?"):
            return
        conn = conectar()
        conn.execute("DELETE FROM regras_fiscais_sp WHERE id = ?", (int(id_txt),))
        notificar_alteracao_banco(conn)
        conn.commit()
        conn.close()

    btns = ctk.CTkFrame(painel, fg_color="transparent")
    btns.grid(row=4, column=6, columnspan=4, pady=6, sticky="e")
    ctk.CTkButton(btns, text="💾 Salvar Alteração", width=130, fg_color="#2f855a", command=lambda: salvar_regra(False)).pack(side="left", padx=4)
    ctk.CTkButton(btns, text="➕ Criar Nova Regra", width=130, fg_color="#2b6cb0", command=lambda: salvar_regra(True)).pack(side="left", padx=4)
    ctk.CTkButton(btns, text="🗑️ Excluir", width=80, fg_color="#9b2c2c", command=excluir_regra).pack(side="left", padx=4)
    ctk.CTkButton(btns, text="Limpar Campos", width=100, fg_color="gray30", command=limpar_formulario).pack(side="left", padx=4)

    for w in (f_geral, f_ncm, f_cest, f_cst, f_aliq):
        w.bind("<KeyRelease>", lambda _: carregar_regras())

    tree.bind("<<TreeviewSelect>>", ao_selecionar)
    carregar_regras()
