from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk
import pandas as pd
from banco import conectar, limpar_numeros

def montar_tela_relatorios(area_conteudo, empresa_ativa):
    if not empresa_ativa:
        ctk.CTkLabel(area_conteudo, text="⚠️ Selecione uma empresa no topo para gerar relatórios.", font=("Arial", 16)).pack(pady=50)
        return

    ctk.CTkLabel(area_conteudo, text="📈 Central de Relatórios Fiscais & Gerenciais", font=("Arial", 20, "bold")).pack(anchor="w", pady=(0, 8))

    # Painel de Filtros
    painel_filtros = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=10)
    painel_filtros.pack(fill="x", pady=(0, 10))

    # Linha 1 de Filtros: Operação, Padrão de Relatório e Modelo
    ctk.CTkLabel(painel_filtros, text="Operação*:", font=("Arial", 11, "bold")).grid(row=0, column=0, padx=(12, 4), pady=8, sticky="e")
    cmb_op = ctk.CTkComboBox(painel_filtros, width=120, values=["ENTRADA", "SAIDA"])
    cmb_op.set("SAIDA")
    cmb_op.grid(row=0, column=1, padx=(0, 12), pady=8, sticky="w")

    ctk.CTkLabel(painel_filtros, text="Padrão de Relatório:", font=("Arial", 11, "bold")).grid(row=0, column=2, padx=(8, 4), pady=8, sticky="e")
    cmb_padrao = ctk.CTkComboBox(
        painel_filtros, width=250,
        values=[
            "1 - Analítico por Item de Nota",
            "2 - Consolidado por CFOP",
            "3 - Consolidado por CST e Alíquota",
            "4 - Consolidado por Cliente / Fornecedor"
        ]
    )
    cmb_padrao.grid(row=0, column=3, padx=(0, 12), pady=8, sticky="w")

    ctk.CTkLabel(painel_filtros, text="Modelo:", font=("Arial", 11, "bold")).grid(row=0, column=4, padx=(8, 4), pady=8, sticky="e")
    cmb_mod = ctk.CTkComboBox(painel_filtros, width=110, values=["Todos", "55", "65"])
    cmb_mod.grid(row=0, column=5, padx=(0, 12), pady=8, sticky="w")

    # Linha 2 de Filtros: Datas, CFOP, CST, Alíquota e Participante
    ctk.CTkLabel(painel_filtros, text="Data Inicial:", font=("Arial", 11)).grid(row=1, column=0, padx=(12, 4), pady=6, sticky="e")
    ent_dt_ini = ctk.CTkEntry(painel_filtros, width=110, placeholder_text="AAAA-MM-DD")
    ent_dt_ini.grid(row=1, column=1, padx=(0, 12), pady=6, sticky="w")

    ctk.CTkLabel(painel_filtros, text="Data Final:", font=("Arial", 11)).grid(row=1, column=2, padx=(8, 4), pady=6, sticky="e")
    ent_dt_fim = ctk.CTkEntry(painel_filtros, width=110, placeholder_text="AAAA-MM-DD")
    ent_dt_fim.grid(row=1, column=3, padx=(0, 12), pady=6, sticky="w")

    ctk.CTkLabel(painel_filtros, text="CFOP:", font=("Arial", 11)).grid(row=1, column=4, padx=(8, 4), pady=6, sticky="e")
    ent_cfop = ctk.CTkEntry(painel_filtros, width=90, placeholder_text="Ex: 5102")
    ent_cfop.grid(row=1, column=5, padx=(0, 12), pady=6, sticky="w")

    # Linha 3 de Filtros: CST, Alíquota, CPF/CNPJ e Botões
    ctk.CTkLabel(painel_filtros, text="CST ICMS:", font=("Arial", 11)).grid(row=2, column=0, padx=(12, 4), pady=8, sticky="e")
    ent_cst = ctk.CTkEntry(painel_filtros, width=90, placeholder_text="Ex: 000")
    ent_cst.grid(row=2, column=1, padx=(0, 12), pady=8, sticky="w")

    ctk.CTkLabel(painel_filtros, text="Alíquota %:", font=("Arial", 11)).grid(row=2, column=2, padx=(8, 4), pady=8, sticky="e")
    ent_aliq = ctk.CTkEntry(painel_filtros, width=90, placeholder_text="Ex: 18")
    ent_aliq.grid(row=2, column=3, padx=(0, 12), pady=8, sticky="w")

    ctk.CTkLabel(painel_filtros, text="CPF/CNPJ Part.:", font=("Arial", 11)).grid(row=2, column=4, padx=(8, 4), pady=8, sticky="e")
    ent_part = ctk.CTkEntry(painel_filtros, width=150, placeholder_text="Somente números")
    ent_part.grid(row=2, column=5, padx=(0, 12), pady=8, sticky="w")

    # Barra de Ações
    barra_acoes = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    barra_acoes.pack(fill="x", pady=(0, 8))

    dados_relatorio = {"colunas": [], "linhas": []}

    frame_tabela = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    frame_tabela.pack(fill="both", expand=True)

    def gerar_visualizacao():
        for w in frame_tabela.winfo_children():
            w.destroy()

        sql_where = ["nf.empresa_cnpj = ?", "nf.tipo_operacao = ?"]
        params = [empresa_ativa["cnpj"], cmb_op.get()]

        if cmb_mod.get() != "Todos":
            sql_where.append("nf.modelo = ?")
            params.append(cmb_mod.get())

        if ent_dt_ini.get().strip():
            sql_where.append("nf.data_emissao >= ?")
            params.append(ent_dt_ini.get().strip())

        if ent_dt_fim.get().strip():
            sql_where.append("nf.data_emissao <= ?")
            params.append(ent_dt_fim.get().strip())

        if ent_cfop.get().strip():
            sql_where.append("it.cfop_escriturado LIKE ?")
            params.append(f"%{ent_cfop.get().strip()}%")

        if ent_cst.get().strip():
            sql_where.append("it.cst_icms LIKE ?")
            params.append(f"%{ent_cst.get().strip()}%")

        if ent_aliq.get().strip():
            try:
                aliq_val = float(ent_aliq.get().strip().replace(",", "."))
                sql_where.append("it.p_icms = ?")
                params.append(aliq_val)
            except ValueError:
                messagebox.showerror("Erro", "Alíquota inválida. Digite apenas números.")
                return

        if ent_part.get().strip():
            part_limpo = limpar_numeros(ent_part.get())
            sql_where.append("nf.participante_cnpj LIKE ?")
            params.append(f"%{part_limpo}%")

        where_str = " AND ".join(sql_where)
        padrao = cmb_padrao.get()

        conn = conectar()
        if padrao.startswith("1"):
            colunas = ["NF", "Mod", "Emissão", "CNPJ/CPF", "Participante", "Produto (Descrição)", "CFOP", "CST", "Qtd", "V. Prod", "Base ICMS", "Alíq %", "V. ICMS", "V. PIS", "V. COFINS"]
            query = f"""
            SELECT nf.numero, nf.modelo, nf.data_emissao, nf.participante_cnpj,
                   COALESCE(pt.nome, 'NÃO CADASTRADO') AS nome_part,
                   COALESCE((SELECT descricao FROM produtos WHERE codigo_produto = it.codigo_produto AND empresa_cnpj = nf.empresa_cnpj LIMIT 1), it.codigo_produto) AS desc_prod,
                   it.cfop_escriturado, it.cst_icms,
                   COALESCE(it.quantidade, 1.0), it.v_prod, it.v_bc_icms, it.p_icms, it.v_icms, it.v_pis, it.v_cofins
            FROM notas_itens it
            JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
            LEFT JOIN participantes pt ON pt.cnpj_cpf = nf.participante_cnpj AND pt.empresa_cnpj = nf.empresa_cnpj
            WHERE {where_str}
            ORDER BY nf.data_emissao, nf.numero, it.num_item
            """
        elif padrao.startswith("2"):
            colunas = ["NFs", "CFOP", "Qtd Itens", "Valor Contábil", "Base ICMS", "Valor ICMS", "Valor PIS", "Valor COFINS"]
            query = f"""
            SELECT GROUP_CONCAT(DISTINCT nf.numero), it.cfop_escriturado, COUNT(it.id),
                   SUM(it.v_prod), SUM(it.v_bc_icms), SUM(it.v_icms), SUM(it.v_pis), SUM(it.v_cofins)
            FROM notas_itens it
            JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
            WHERE {where_str}
            GROUP BY it.cfop_escriturado
            ORDER BY it.cfop_escriturado
            """
        elif padrao.startswith("3"):
            colunas = ["NF", "CST ICMS", "Alíquota %", "Produto (Descrição)", "Valor Contábil", "Base ICMS", "Valor ICMS"]
            query = f"""
            SELECT nf.numero, it.cst_icms, it.p_icms,
                   COALESCE((SELECT descricao FROM produtos WHERE codigo_produto = it.codigo_produto AND empresa_cnpj = nf.empresa_cnpj LIMIT 1), it.codigo_produto) AS desc_prod,
                   it.v_prod, it.v_bc_icms, it.v_icms
            FROM notas_itens it
            JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
            WHERE {where_str}
            ORDER BY it.cst_icms, it.p_icms, nf.numero, it.num_item
            """
        else:
            colunas = ["NFs", "CPF/CNPJ", "Razão Social", "Qtd Notas", "Valor Total", "Base ICMS", "Valor ICMS", "Valor PIS + COFINS"]
            query = f"""
            SELECT GROUP_CONCAT(DISTINCT nf.numero), nf.participante_cnpj, COALESCE(pt.nome, 'NÃO CADASTRADO'),
                   COUNT(DISTINCT nf.chave_acesso), SUM(it.v_prod), SUM(it.v_bc_icms), SUM(it.v_icms), SUM(it.v_pis + it.v_cofins)
            FROM notas_itens it
            JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
            LEFT JOIN participantes pt ON pt.cnpj_cpf = nf.participante_cnpj AND pt.empresa_cnpj = nf.empresa_cnpj
            WHERE {where_str}
            GROUP BY nf.participante_cnpj, pt.nome
            ORDER BY SUM(it.v_prod) DESC
            """

        rows = conn.execute(query, params).fetchall()
        conn.close()

        dados_relatorio["colunas"] = colunas
        dados_relatorio["linhas"] = [tuple(r) for r in rows]

        tree = ttk.Treeview(frame_tabela, columns=colunas, show="headings")
        for c in colunas:
            tree.heading(c, text=c)
            tree.column(c, width=115, anchor="center")
        tree.pack(fill="both", expand=True)

        for r in rows:
            vals_fmt = [f"{v:.2f}" if isinstance(v, float) else (v or "-") for v in r]
            tree.insert("", "end", values=vals_fmt)

        lbl_status.configure(text=f"Registros encontrados: {len(rows)}")

    def exportar_arquivo(formato):
        if not dados_relatorio["linhas"]:
            messagebox.showwarning("Aviso", "Gere o relatório na tela antes de exportar.")
            return
        ext = ".xlsx" if formato == "EXCEL" else ".csv"
        caminho = filedialog.asksaveasfilename(
            defaultextension=ext,
            initialfile=f"Relatorio_{cmb_op.get()}_{empresa_ativa['cnpj']}{ext}",
            filetypes=[("Excel", "*.xlsx")] if formato == "EXCEL" else [("CSV", "*.csv")]
        )
        if not caminho:
            return
        df = pd.DataFrame(dados_relatorio["linhas"], columns=dados_relatorio["colunas"])
        if formato == "EXCEL":
            df.to_excel(caminho, index=False)
        else:
            df.to_csv(caminho, index=False, sep=";", decimal=",")
        messagebox.showinfo("Exportado", f"Relatório salvo com sucesso em:\n{caminho}")

    ctk.CTkButton(barra_acoes, text="🔍 Gerar Relatório", fg_color="#2b6cb0", command=gerar_visualizacao).pack(side="left", padx=(0, 8))
    ctk.CTkButton(barra_acoes, text="📥 Exportar Excel (.xlsx)", fg_color="#2f855a", hover_color="#276749", command=lambda: exportar_arquivo("EXCEL")).pack(side="left", padx=4)
    ctk.CTkButton(barra_acoes, text="📄 Exportar CSV (.csv)", fg_color="#b7791f", hover_color="#975a16", command=lambda: exportar_arquivo("CSV")).pack(side="left", padx=4)

    lbl_status = ctk.CTkLabel(barra_acoes, text="", text_color="#63b3ed", font=("Arial", 12, "bold"))
    lbl_status.pack(side="right", padx=10)
