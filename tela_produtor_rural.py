from tkinter import ttk, messagebox
import customtkinter as ctk
from banco import (
    conectar, limpar_numeros, listar_notas_produtor_rural, definir_produtor_rural_sp
)

# Principais municípios de SP para facilitar o preenchimento do Registro 1400
MUNICIPIOS_SP_COMUNS = {
    "3549904 - São José dos Campos": "3549904",
    "3550308 - São Paulo": "3550308",
    "3524402 - Jacareí": "3524402",
    "3554102 - Taubaté": "3554102",
    "3509502 - Campinas": "3509502",
    "3543402 - Ribeirão Preto": "3543402",
    "3548500 - Santos": "3548500",
    "3552205 - Sorocaba": "3552205",
    "3549805 - São José do Rio Preto": "3549805",
    "3506003 - Bauru": "3506003",
}

def montar_tela_produtor_rural(area_conteudo, empresa_ativa, competencia_topo):
    if not empresa_ativa:
        ctk.CTkLabel(area_conteudo, text="⚠️ Selecione uma empresa no topo para apurar Produtor Rural SP.", font=("Arial", 16)).pack(pady=50)
        return

    topo = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    topo.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(topo, text=f"🌾 Apuração Produtor Rural SP (Registro 1400 PVA) • {empresa_ativa['razao_social']}", font=("Arial", 19, "bold")).pack(side="left")

    # ==========================================================================
    # PAINEL SUPERIOR: MARCAR CNPJ COMO PRODUTOR RURAL DE SP
    # ==========================================================================
    painel_cad = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=10)
    painel_cad.pack(fill="x", pady=(0, 8))

    ctk.CTkLabel(
        painel_cad,
        text="☑️ Identificar Fornecedor com CNPJ de SP como Produtor Rural (Portaria CAT 147/2009 — DIPAM-B):",
        font=("Arial", 13, "bold"), text_color="#68d391"
    ).grid(row=0, column=0, columnspan=8, sticky="w", padx=12, pady=(8, 4))

    conn = conectar()
    fornecedores_sp = conn.execute("""
    SELECT DISTINCT nf.participante_cnpj AS doc,
           COALESCE(p.nome, 'PARTICIPANTE ' || nf.participante_cnpj) AS nome,
           COALESCE(NULLIF(p.uf, ''), CASE WHEN substr(nf.chave_acesso, 1, 2) = '35' THEN 'SP' ELSE 'OUTRO' END) AS uf,
           COALESCE(p.cod_mun, '') AS cod_mun,
           COALESCE(p.eh_produtor_rural_sp, 0) AS marcado
    FROM notas_fiscais nf
    LEFT JOIN participantes p ON p.cnpj_cpf = nf.participante_cnpj AND p.empresa_cnpj = nf.empresa_cnpj
    WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'ENTRADA'
    ORDER BY nome
    """, (empresa_ativa["cnpj"],)).fetchall()
    conn.close()

    lista_forn_txt = [f"{f['doc']} | {f['nome'][:35]} ({f['uf']})" for f in fornecedores_sp]

    ctk.CTkLabel(painel_cad, text="Fornecedor (Entrada):").grid(row=1, column=0, padx=(12, 4), pady=6, sticky="e")
    cmb_forn = ctk.CTkComboBox(painel_cad, width=350, values=lista_forn_txt if lista_forn_txt else ["Nenhum fornecedor na entrada"])
    cmb_forn.grid(row=1, column=1, columnspan=2, padx=(0, 8), pady=6, sticky="w")

    ctk.CTkLabel(painel_cad, text="UF:").grid(row=1, column=3, padx=(4, 4), pady=6, sticky="e")
    ent_uf = ctk.CTkEntry(painel_cad, width=50)
    ent_uf.insert(0, "SP")
    ent_uf.grid(row=1, column=4, padx=(0, 8), pady=6, sticky="w")

    ctk.CTkLabel(painel_cad, text="Cód. Município IBGE SP:").grid(row=1, column=5, padx=(4, 4), pady=6, sticky="e")
    cmb_mun = ctk.CTkComboBox(painel_cad, width=220, values=list(MUNICIPIOS_SP_COMUNS.keys()))
    cmb_mun.grid(row=1, column=6, padx=(0, 8), pady=6, sticky="w")

    def ao_escolher_forn(escolha):
        doc_sel = escolha.split("|")[0].strip()
        for f in fornecedores_sp:
            if f["doc"] == doc_sel:
                ent_uf.delete(0, "end")
                ent_uf.insert(0, f["uf"] if f["uf"] != "OUTRO" else "")
                if f["cod_mun"]:
                    cmb_mun.set(f["cod_mun"])
                break

    cmb_forn.configure(command=ao_escolher_forn)

    def alternar_marcacao(marcar):
        sel_txt = cmb_forn.get().strip()
        if "|" not in sel_txt:
            messagebox.showwarning("Aviso", "Selecione um fornecedor válido na lista.")
            return
        doc = limpar_numeros(sel_txt.split("|")[0])
        nome = sel_txt.split("|")[1].split("(")[0].strip()
        uf_val = ent_uf.get().strip().upper()
        mun_raw = cmb_mun.get().strip()
        cod_mun = MUNICIPIOS_SP_COMUNS.get(mun_raw, limpar_numeros(mun_raw))

        try:
            definir_produtor_rural_sp(empresa_ativa["cnpj"], doc, marcar, uf=uf_val, cod_mun=cod_mun, nome=nome)
            atualizar_tabelas()
            messagebox.showinfo(
                "Produtor Rural SP",
                "CNPJ marcado como Produtor Rural de SP (irá para o Registro 1400 do PVA)!" if marcar else "Marcação removida."
            )
        except Exception as ex:
            messagebox.showerror("Regra Fiscal SP", str(ex))

    btns_cad = ctk.CTkFrame(painel_cad, fg_color="transparent")
    btns_cad.grid(row=2, column=0, columnspan=8, pady=(2, 10))
    ctk.CTkButton(btns_cad, text="☑️ Marcar como Produtor Rural SP (Vai p/ PVA)", fg_color="#2f855a", width=290, command=lambda: alternar_marcacao(True)).pack(side="left", padx=8)
    ctk.CTkButton(btns_cad, text="⬜ Desmarcar Produtor", fg_color="gray35", width=180, command=lambda: alternar_marcacao(False)).pack(side="left", padx=8)

    # ==========================================================================
    # ABAS: 1. PRODUTORES RURAIS SP (PVA 1400) | 2. OUTROS ESTADOS (NÃO VÃO P/ PVA)
    # ==========================================================================
    tabs = ctk.CTkTabview(area_conteudo)
    tabs.pack(fill="both", expand=True)
    tab_sp = tabs.add("✅ Produtores Rurais SP (Vão para o Registro 1400 PVA)")
    tab_outros = tabs.add("📋 Produtores de Outros Estados / CPF (Apenas Conferência - Não vão p/ PVA)")

    lbl_tot_sp = ctk.CTkLabel(tab_sp, text="Total Valor Agregado SP (Registro 1400): R$ 0,00", font=("Arial", 14, "bold"), text_color="#68d391")
    lbl_tot_sp.pack(anchor="w", padx=10, pady=(6, 4))

    cols_sp = ("pva", "cnpj", "nome", "uf", "mun", "nf", "emissao", "valor")
    tree_sp = ttk.Treeview(tab_sp, columns=cols_sp, show="headings", height=8)
    for c, h, w in zip(cols_sp, ["Vai p/ PVA", "CNPJ Produtor SP", "Nome / Fazenda", "UF", "Cód. Mun. IBGE", "Nº NF", "Emissão", "Valor Agregado (R$)"], [85, 135, 270, 45, 115, 80, 95, 140]):
        tree_sp.heading(c, text=h)
        tree_sp.column(c, width=w, anchor="center" if c != "nome" else "w")
    tree_sp.pack(fill="both", expand=True, padx=8, pady=6)

    def ao_clicar_linha_sp(_event):
        sel = tree_sp.selection()
        if not sel:
            return
        v = tree_sp.item(sel[0])["values"]
        cmb_forn.set(f"{v[1]} | {v[2]} ({v[3]})")
        ent_uf.delete(0, "end")
        ent_uf.insert(0, str(v[3]))
        if v[4]:
            cmb_mun.set(str(v[4]))

    tree_sp.bind("<<TreeviewSelect>>", ao_clicar_linha_sp)

    # Aba 2: Produtores de Outros Estados (Mostra CPF/CNPJ, Nota e Valores, sempre desmarcado)
    ctk.CTkLabel(
        tab_outros,
        text="ℹ️ Operações com produtores de outros estados ou identificados apenas por CPF: exibidos para conferência contábil, porém NÃO marcados para o Registro 1400 do PVA.",
        text_color="#f6ad55", font=("Arial", 11)
    ).pack(anchor="w", padx=10, pady=(6, 4))

    cols_out = ("pva", "doc", "nome", "uf", "nf", "emissao", "valor")
    tree_out = ttk.Treeview(tab_outros, columns=cols_out, show="headings", height=8)
    for c, h, w in zip(cols_out, ["Vai p/ PVA", "CPF / CNPJ", "Nome Produtor", "UF", "Nº NF", "Emissão", "Valor da Nota (R$)"], [95, 135, 310, 50, 85, 100, 145]):
        tree_out.heading(c, text=h)
        tree_out.column(c, width=w, anchor="center" if c != "nome" else "w")
    tree_out.pack(fill="both", expand=True, padx=8, pady=6)

    def atualizar_tabelas():
        for i in tree_sp.get_children():
            tree_sp.delete(i)
        for i in tree_out.get_children():
            tree_out.delete(i)

        registros = listar_notas_produtor_rural(empresa_ativa["cnpj"], competencia_topo)
        soma_sp = 0.0

        for r in registros:
            doc = r["doc_emitente"]
            uf = r["uf_emitente"] or "-"
            eh_sp_marcado = (r["eh_produtor_rural_sp"] == 1 and uf == "SP" and len(doc) == 14)

            if eh_sp_marcado:
                soma_sp += float(r["valor_total"] or 0.0)
                tree_sp.insert("", "end", values=(
                    "☑️ SIM", doc, r["nome_emitente"], uf, r["cod_mun"] or "⚠️ Informar IBGE",
                    r["nf_num"], r["data_emissao"], f"R$ {r['valor_total']:,.2f}"
                ))
            else:
                tree_out.insert("", "end", values=(
                    "⬜ NÃO (Fora SP/CPF)", doc, r["nome_emitente"], uf,
                    r["nf_num"], r["data_emissao"], f"R$ {r['valor_total']:,.2f}"
                ))

        lbl_tot_sp.configure(text=f"💰 Total Valor Agregado Produtor Rural SP (Registro 1400 PVA): R$ {soma_sp:,.2f}")

    atualizar_tabelas()
