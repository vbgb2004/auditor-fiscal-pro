from tkinter import ttk, messagebox
import re
from tkinter import ttk, messagebox
import customtkinter as ctk
import customtkinter as ctk
from banco import (
    conectar, SITUACOES_NF, alterar_item_nota,
    atualizar_cabecalho_nota, adicionar_item_nota, excluir_item_nota,
)

ROTULO_POR_COD = {v: k for k, v in SITUACOES_NF.items()}

def _num(texto):
    txt = str(texto or "").strip().replace(",", ".")
    return float(txt) if txt else 0.0

def abrir_ficha_auditavel_nota(janela_pai, chave_acesso, usuario_id, callback_atualizar):
    conn = conectar()
    nf = conn.execute("SELECT * FROM notas_fiscais WHERE chave_acesso = ?", (chave_acesso,)).fetchone()
    conn.close()
    if not nf:
        return

    modal = ctk.CTkToplevel(janela_pai)
    modal.title(f"Auditoria da Nota Fiscal nº {nf['numero']} ({nf['tipo_operacao']})")
    modal.geometry("1600x900")

    cab = ctk.CTkFrame(modal, fg_color="#1e2022", corner_radius=10)
    cab.pack(fill="x", padx=14, pady=10)

    ctk.CTkLabel(
        cab,
        text=f"NF {nf['numero']} (Série {nf['serie'] or '1'} • Mod. {nf['modelo']}) — {nf['tipo_operacao']} | Emissão: {nf['data_emissao']}",
        font=("Arial", 16, "bold"),
        text_color="#63b3ed",
    ).pack(anchor="w", padx=14, pady=(10, 4))

    linha_cab = ctk.CTkFrame(cab, fg_color="transparent")
    linha_cab.pack(fill="x", padx=14, pady=4)

    ctk.CTkLabel(linha_cab, text="Operação:").pack(side="left", padx=(0, 4))
    cmb_op = ctk.CTkComboBox(linha_cab, width=110, values=["ENTRADA", "SAIDA"])
    cmb_op.set(nf["tipo_operacao"] or "SAIDA")
    cmb_op.pack(side="left", padx=(0, 10))

    ctk.CTkLabel(linha_cab, text="Emissão:").pack(side="left", padx=(0, 4))
    ent_dt = ctk.CTkEntry(linha_cab, width=105)
    ent_dt.insert(0, nf["data_emissao"] or "")
    ent_dt.pack(side="left", padx=(0, 10))

    ctk.CTkLabel(linha_cab, text="CPF/CNPJ:").pack(side="left", padx=(0, 4))
    ent_part = ctk.CTkEntry(linha_cab, width=155)
    ent_part.insert(0, nf["participante_cnpj"] or "")
    ent_part.pack(side="left", padx=(0, 10))

    ctk.CTkLabel(linha_cab, text="Situação:").pack(side="left", padx=(0, 4))
    cmb_sit = ctk.CTkComboBox(linha_cab, width=210, values=list(SITUACOES_NF.keys()))
    cod_atual = nf["cod_sit"] if "cod_sit" in nf.keys() and nf["cod_sit"] else "00"
    cmb_sit.set(ROTULO_POR_COD.get(cod_atual, "00 - Regular"))
    cmb_sit.pack(side="left", padx=(0, 10))

    def salvar_cab():
        try:
            nova_ch = atualizar_cabecalho_nota(
                estado_nota["chave"], usuario_id, ent_part.get(), SITUACOES_NF[cmb_sit.get()],
                data_emissao=ent_dt.get(), tipo_operacao=cmb_op.get(), nova_chave=ent_chave.get(),
            )
            estado_nota["chave"] = nova_ch
            ent_chave.delete(0, "end")
            ent_chave.insert(0, nova_ch)
            carregar()
            callback_atualizar()
            messagebox.showinfo("Auditado", "Cabeçalho e chave da nota atualizados.")
        except Exception as ex:
            messagebox.showerror("Erro", str(ex))

    ctk.CTkButton(linha_cab, text="Salvar Cabeçalho", width=140, command=salvar_cab).pack(side="left")

    estado_nota = {"chave": chave_acesso}

    linha_chave = ctk.CTkFrame(cab, fg_color="transparent")
    linha_chave.pack(fill="x", padx=14, pady=(2, 4))

    ctk.CTkLabel(linha_chave, text="Chave Eletrônica:").pack(side="left", padx=(0, 6))
    ent_chave = ctk.CTkEntry(linha_chave, width=410)
    ent_chave.insert(0, re.sub(r"\D", "", chave_acesso))
    ent_chave.pack(side="left", padx=(0, 8))

    def copiar_chave():
        modal.clipboard_clear()
        modal.clipboard_append(ent_chave.get().strip())
        modal.update()
        messagebox.showinfo("Copiado", "Chave eletrônica copiada para a área de transferência!")

    ctk.CTkButton(linha_chave, text="📋 Copiar Chave", width=130, fg_color="#2b6cb0", command=copiar_chave).pack(side="left")


    lbl_aud = ctk.CTkLabel(cab, text="", font=("Arial", 11, "bold"), text_color="#f6ad55")
    lbl_aud.pack(anchor="w", padx=14, pady=(2, 8))

    cols_it = ("id", "num", "cod", "nome_prod", "cfop_esc", "cst_icms", "qtd", "v_prod", "bc_icms", "aliq", "v_icms", "cst_pis", "v_pis", "cst_cof", "v_cof")
    tree_it = ttk.Treeview(modal, columns=cols_it, show="headings", height=9)
    headers_it = ["ID", "Item", "Cód.", "Produto", "CFOP", "CST", "Qtd", "V. Prod.", "Base ICMS", "Alíq %", "V. ICMS", "CST PIS", "V. PIS", "CST COF", "V. COF."]
    widths_it = [40, 38, 75, 170, 58, 50, 58, 78, 78, 55, 75, 58, 65, 58, 68]
    for c, h, w in zip(cols_it, headers_it, widths_it):
        tree_it.heading(c, text=h)
        tree_it.column(c, width=w, anchor="center")
    tree_it.pack(fill="both", expand=True, padx=14, pady=6)

    painel = ctk.CTkFrame(modal, fg_color="#1e2022", corner_radius=10)
    painel.pack(fill="x", padx=14, pady=(4, 12))

    # Carrega produtos cadastrados para selecionar por nome
    conn_p = conectar()
    prods_db = conn_p.execute(
        "SELECT DISTINCT codigo_produto, COALESCE(descricao, '') AS descricao FROM produtos WHERE empresa_cnpj = ? ORDER BY descricao, codigo_produto",
        (nf["empresa_cnpj"],),
    ).fetchall()
    conn_p.close()

    cod_por_rotulo = {}
    rotulo_por_cod = {}
    for p in prods_db:
        cod = p["codigo_produto"]
        desc = (p["descricao"] or cod).strip()
        rot = f"{desc} [{cod}]"
        cod_por_rotulo[rot] = cod
        if cod not in rotulo_por_cod:
            rotulo_por_cod[cod] = rot

    ctk.CTkLabel(painel, text="Produto (nome):", font=("Arial", 11)).grid(row=0, column=0, padx=(12, 4), pady=6, sticky="e")
    cmb_prod = ctk.CTkComboBox(painel, width=360, values=list(cod_por_rotulo.keys()) or ["PROD_MANUAL"])
    cmb_prod.grid(row=0, column=1, columnspan=3, padx=(0, 8), pady=6, sticky="w")

    campos = {}
    defs = [
        ("id", "ID Item:", 60, 0, 4), ("cfop", "CFOP:", 75, 0, 6),
        ("cst_icms", "CST ICMS:", 70, 1, 0), ("qtd", "Qtd:", 75, 1, 2),
        ("v_prod", "V. Produto:", 95, 1, 4), ("bc_icms", "Base ICMS:", 95, 1, 6),
        ("aliq", "Alíq. ICMS %:", 75, 2, 0), ("v_icms", "Valor ICMS:", 95, 2, 2),
        ("cst_pis", "CST PIS:", 65, 2, 4), ("v_pis", "Valor PIS:", 85, 2, 6),
        ("cst_cof", "CST COF:", 65, 3, 0), ("v_cof", "Valor COF:", 85, 3, 2),
    ]
    for k, rot, larg, r, c in defs:
        ctk.CTkLabel(painel, text=rot, font=("Arial", 11)).grid(row=r, column=c, padx=(12, 4), pady=5, sticky="e")
        ent = ctk.CTkEntry(painel, width=larg, height=30)
        ent.grid(row=r, column=c + 1, padx=(0, 8), pady=5, sticky="w")
        campos[k] = ent

    def _codigo_escolhido():
        txt = cmb_prod.get().strip()
        if txt in cod_por_rotulo:
            return cod_por_rotulo[txt]
        if "[" in txt and txt.endswith("]"):
            return txt.rsplit("[", 1)[1][:-1].strip()
        return txt or "PROD_MANUAL"

    def recalcular_icms(_event=None):
        try:
            icms = round(_num(campos["bc_icms"].get()) * _num(campos["aliq"].get()) / 100.0, 2)
        except ValueError:
            return
        campos["v_icms"].delete(0, "end")
        campos["v_icms"].insert(0, f"{icms:.2f}")

    campos["bc_icms"].bind("<KeyRelease>", recalcular_icms)
    campos["aliq"].bind("<KeyRelease>", recalcular_icms)

    def carregar():
        for i in tree_it.get_children():
            tree_it.delete(i)
        conn_m = conectar()
        itens = conn_m.execute("SELECT * FROM notas_itens WHERE chave_acesso = ? ORDER BY num_item, id", (estado_nota["chave"],)).fetchall()
        nf_at = conn_m.execute("SELECT * FROM notas_fiscais WHERE chave_acesso = ?", (estado_nota["chave"],)).fetchone()

        conn_m.close()

        for it in itens:
            qtd = it["quantidade"] if "quantidade" in it.keys() and it["quantidade"] is not None else 1.0
            rot_p = rotulo_por_cod.get(it["codigo_produto"], it["codigo_produto"])
            nome_curto = rot_p.rsplit(" [", 1)[0][:28]
            tree_it.insert(
                "", "end",
                values=(
                    it["id"], it["num_item"], it["codigo_produto"], nome_curto, it["cfop_escriturado"], it["cst_icms"],
                    f"{qtd:.2f}", f"{it['v_prod']:.2f}", f"{it['v_bc_icms']:.2f}", f"{it['p_icms']:.2f}",
                    f"{it['v_icms']:.2f}", it["cst_pis"], f"{it['v_pis']:.2f}", it["cst_cofins"], f"{it['v_cofins']:.2f}",
                ),
            )
        lbl_aud.configure(
            text=f"Importado Usr [{nf_at['usuario_importacao_id']}] em {nf_at['data_importacao']} | "
                 f"Alt. Usr [{nf_at['usuario_alteracao_id'] or '-'}] em {nf_at['data_alteracao'] or '-'} | Total NF: R$ {nf_at['valor_total']:.2f}"
        )
        filhos = tree_it.get_children()
        if filhos:
            tree_it.selection_set(filhos[0])
            ao_selecionar(None)

    def ao_selecionar(_event):
        sel = tree_it.selection()
        if not sel:
            return
        v = tree_it.item(sel[0])["values"]
        cmb_prod.set(rotulo_por_cod.get(str(v[2]), str(v[2])))
        mapa = {
            "id": v[0], "cfop": v[4], "cst_icms": v[5], "qtd": v[6],
            "v_prod": v[7], "bc_icms": v[8], "aliq": v[9], "v_icms": v[10],
            "cst_pis": v[11], "v_pis": v[12], "cst_cof": v[13], "v_cof": v[14],
        }
        for k, val in mapa.items():
            campos[k].delete(0, "end")
            campos[k].insert(0, str(val))

    def salvar_item():
        if not campos["id"].get().strip():
            return
        try:
            item_id = int(campos["id"].get())
            cod_novo = _codigo_escolhido()
            bc = _num(campos["bc_icms"].get())
            aliq = _num(campos["aliq"].get())
            icms = round(bc * aliq / 100.0, 2)

            conn_u = conectar()
            conn_u.execute("UPDATE notas_itens SET codigo_produto = ? WHERE id = ?", (cod_novo, item_id))
            conn_u.commit()
            conn_u.close()

            alterar_item_nota(
                item_id=item_id, usuario_id=usuario_id,
                novo_cfop=campos["cfop"].get().strip(), novo_cst_icms=campos["cst_icms"].get().strip(),
                nova_qtd=_num(campos["qtd"].get()), novo_v_prod=_num(campos["v_prod"].get()),
                nova_bc_icms=bc, nova_aliq_icms=aliq, novo_v_icms=icms,
                novo_cst_pis=campos["cst_pis"].get().strip(), novo_v_pis=_num(campos["v_pis"].get()),
                novo_cst_cofins=campos["cst_cof"].get().strip(), novo_v_cofins=_num(campos["v_cof"].get()),
            )
            carregar()
            callback_atualizar()
        except Exception as ex:
            messagebox.showerror("Erro", str(ex))

    def novo_item():
        try:
            bc = _num(campos["bc_icms"].get())
            aliq = _num(campos["aliq"].get())
            icms = round(bc * aliq / 100.0, 2)
            adicionar_item_nota(
                chave_acesso=estado_nota["chave"], usuario_id=usuario_id,
                codigo_produto=_codigo_escolhido(),
                cfop=campos["cfop"].get() or "5102",
                cst_icms=campos["cst_icms"].get() or "000",
                quantidade=_num(campos["qtd"].get()) or 1.0,
                v_prod=_num(campos["v_prod"].get()),
                v_bc_icms=bc, p_icms=aliq, v_icms=icms,
                cst_pis=campos["cst_pis"].get() or "01", v_pis=_num(campos["v_pis"].get()),
                cst_cofins=campos["cst_cof"].get() or "01", v_cofins=_num(campos["v_cof"].get()),
            )
            carregar()
            callback_atualizar()
        except Exception as ex:
            messagebox.showerror("Erro", str(ex))

    def apagar_item():
        if not campos["id"].get().strip():
            return
        excluir_item_nota(int(campos["id"].get()), usuario_id)
        carregar()
        callback_atualizar()

    ctk.CTkButton(painel, text="Salvar Item", width=115, fg_color="#2f855a", command=salvar_item).grid(row=3, column=4, padx=4, pady=8)
    ctk.CTkButton(painel, text="+ Adicionar Item", width=125, fg_color="#2b6cb0", command=novo_item).grid(row=3, column=5, columnspan=2, padx=4, pady=8)
    ctk.CTkButton(painel, text="Excluir Item", width=115, fg_color="#9b2c2c", command=apagar_item).grid(row=3, column=7, padx=4, pady=8)

    tree_it.bind("<<TreeviewSelect>>", ao_selecionar)
    carregar()
    modal.lift()
    modal.focus_force()
    modal.update_idletasks()
