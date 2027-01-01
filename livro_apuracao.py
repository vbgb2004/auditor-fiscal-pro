import os
import tempfile
import webbrowser
from tkinter import ttk
import customtkinter as ctk
from banco import conectar, obter_dados_apuracao_mensal

DESCRICOES_CFOP = {
    "1101": "Compra para industrialização (Interna)",
    "1102": "Compra para comercialização (Interna)",
    "2101": "Compra para industrialização (Interestadual)",
    "2102": "Compra para comercialização (Interestadual)",
    "1403": "Compra p/ comerc. com Subst. Tributária",
    "2403": "Compra p/ comerc. com ST (Interestadual)",
    "1556": "Compra de material para uso ou consumo",
    "2556": "Compra de material uso/consumo (Interestadual)",
    "5101": "Venda de produção do estabelecimento (Interna)",
    "5102": "Venda de mercadoria (Interna)",
    "5405": "Venda de mercadoria sujeita a ST (Substituído)",
    "6102": "Venda de mercadoria (Interestadual)",
    "5927": "Lançamento efetuado a título de baixa de estoque",
}

def _fmt_br(val):
    return f"{float(val or 0.0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def calcular_quadros_cfop(empresa_cnpj, competencia_aaaa_mm):
    conn = conectar()
    rows = conn.execute("""
    SELECT nf.tipo_operacao, it.cfop_escriturado AS cfop, it.cst_icms, it.cst_pis,
           it.p_icms, it.v_prod, it.v_bc_icms, it.v_icms
    FROM notas_itens it
    JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
    WHERE nf.empresa_cnpj = ? AND substr(nf.data_emissao, 1, 7) = ?
      AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
    """, (empresa_cnpj, competencia_aaaa_mm)).fetchall()
    conn.close()

    agrupado = {"ENTRADA": {}, "SAIDA": {}}
    for r in rows:
        op = r["tipo_operacao"]
        cfop = str(r["cfop"] or "").strip()
        if op not in agrupado or not cfop:
            continue
        if cfop not in agrupado[op]:
            agrupado[op][cfop] = {
                "cfop": cfop,
                "descricao": DESCRICOES_CFOP.get(cfop, f"Operação Fiscal CFOP {cfop}"),
                "v_contabil": 0.0,
                "v_bc": 0.0,
                "v_imposto": 0.0,
                "v_isentas": 0.0,
                "v_outras": 0.0,
                "v_st_das": 0.0,
                "v_mono_das": 0.0,
                "aliqs": {},
            }
        item = agrupado[op][cfop]
        vp = float(r["v_prod"] or 0.0)
        vbc = float(r["v_bc_icms"] or 0.0)
        vicms = float(r["v_icms"] or 0.0)
        aliq = float(r["p_icms"] or 0.0)
        cst = str(r["cst_icms"] or "")[-2:]
        cst_pis = str(r["cst_pis"] or "")

        item["v_contabil"] += vp
        item["v_bc"] += vbc
        item["v_imposto"] += vicms

        if cfop in ("5405", "6404") or cst == "60" or str(r["cst_icms"] or "") == "500":
            item["v_st_das"] += vp
        if cst_pis in ("04", "06"):
            item["v_mono_das"] += vp

        saldo_nao_trib = max(0.0, vp - vbc)
        if cst in ("30", "40", "41", "50"):
            item["v_isentas"] += saldo_nao_trib
        else:
            item["v_outras"] += saldo_nao_trib

        if aliq > 0:
            item["aliqs"][aliq] = item["aliqs"].get(aliq, 0.0) + vp

    resultado = {"ENTRADA": [], "SAIDA": []}
    for op in ("ENTRADA", "SAIDA"):
        for cfop in sorted(agrupado[op].keys()):
            d = agrupado[op][cfop]
            aliq_pred = "-"
            if d["aliqs"]:
                top_a = max(d["aliqs"].items(), key=lambda x: x[1])[0]
                aliq_pred = f"{top_a:g}%"
            d["cfop_fmt"] = f"{cfop[0]}.{cfop[1:]}" if len(cfop) == 4 else cfop
            d["aliq_pred"] = aliq_pred
            resultado[op].append(d)

    return resultado

def abrir_janela_impressao_apuracao(parent, empresa_ativa, competencia_aaaa_mm, _dados_icms=None, _dados_pis=None):
    regime = empresa_ativa.get("regime_tributario", "Lucro Presumido")
    eh_simples_puro = (regime == "Simples Nacional Puro")
    quadros = calcular_quadros_cfop(empresa_ativa["cnpj"], competencia_aaaa_mm)
    ap_icms = obter_dados_apuracao_mensal(empresa_ativa["cnpj"], competencia_aaaa_mm, "ICMS")
    ap_pis = obter_dados_apuracao_mensal(empresa_ativa["cnpj"], competencia_aaaa_mm, "PIS_COFINS")

    pop = ctk.CTkToplevel(parent)
    pop.title(f"Demonstrativo de Apuração • {empresa_ativa['razao_social']} ({regime})")
    pop.geometry("1160x680")

    topo = ctk.CTkFrame(pop, fg_color="#1e2022", corner_radius=8)
    topo.pack(fill="x", padx=14, pady=10)

    ctk.CTkLabel(
        topo,
        text=f"🖨️ Demonstrativo Fiscal • {empresa_ativa['razao_social']} | Regime: {regime} | Comp.: {competencia_aaaa_mm}",
        font=("Arial", 14, "bold"), text_color="#63b3ed"
    ).pack(side="left", padx=12, pady=10)

    def gerar_html_impressao():
        if eh_simples_puro:
            # Layout exclusivo Simples Nacional Puro (Segregação de Receitas PGDAS-D)
            linhas_das = ""
            tot_bruto = tot_st = tot_mono = tot_trib = 0.0
            for d in quadros["SAIDA"]:
                trib_normal = max(0.0, d["v_contabil"] - d["v_st_das"])
                tot_bruto += d["v_contabil"]
                tot_st += d["v_st_das"]
                tot_mono += d["v_mono_das"]
                tot_trib += trib_normal
                linhas_das += f"""
                <tr>
                    <td><b>{d['cfop_fmt']}</b></td>
                    <td>{d['descricao']}</td>
                    <td class="num">{_fmt_br(d['v_contabil'])}</td>
                    <td class="num">{_fmt_br(d['v_st_das'])}</td>
                    <td class="num">{_fmt_br(d['v_mono_das'])}</td>
                    <td class="num">{_fmt_br(trib_normal)}</td>
                </tr>"""
            linhas_das += f"""
            <tr class="total">
                <td><b>TOTAL</b></td>
                <td><b>Segregação PGDAS-D (Base do DAS)</b></td>
                <td class="num"><b>{_fmt_br(tot_bruto)}</b></td>
                <td class="num"><b>{_fmt_br(tot_st)}</b></td>
                <td class="num"><b>{_fmt_br(tot_mono)}</b></td>
                <td class="num"><b>{_fmt_br(tot_trib)}</b></td>
            </tr>"""

            corpo_html = f"""
            <h3>SEGREGAÇÃO DE RECEITAS — SIMPLES NACIONAL PURO (PGDAS-D / DAS)</h3>
            <p>Apuração unificada no DAS (sem confronto de débito e crédito de ICMS ou PIS/COFINS próprio):</p>
            <table>
                <tr><th>CFOP Saída</th><th>Descrição da Receita</th><th class="num">Receita Bruta (R$)</th><th class="num">(-) Com ICMS-ST (R$)</th><th class="num">(-) Monofásico/Zero PIS-COF (R$)</th><th class="num">Base Tributada Integral DAS (R$)</th></tr>
                {linhas_das}
            </table>
            <h3>RESUMO DAS ENTRADAS NO PERÍODO (CONFERÊNCIA DE COMPRAS)</h3>
            <table>
                <tr><th>CFOP Entrada</th><th>Descrição</th><th class="num">Valor Contábil (R$)</th></tr>
                {''.join(f"<tr><td><b>{e['cfop_fmt']}</b></td><td>{e['descricao']}</td><td class='num'>{_fmt_br(e['v_contabil'])}</td></tr>" for e in quadros['ENTRADA'])}
            </table>"""
        else:
            # Layout RPA (Lucro Real, Lucro Presumido e Simples Nacional Híbrido)
            def linhas_rpa(lista, rotulo_total):
                html_rows = ""
                tot_c = tot_bc = tot_imp = tot_ise = tot_out = 0.0
                for d in lista:
                    tot_c += d["v_contabil"]
                    tot_bc += d["v_bc"]
                    tot_imp += d["v_imposto"]
                    tot_ise += d["v_isentas"]
                    tot_out += d["v_outras"]
                    html_rows += f"""
                    <tr>
                        <td><b>{d['cfop_fmt']}</b></td>
                        <td>{d['descricao']}</td>
                        <td class="num">{_fmt_br(d['v_contabil'])}</td>
                        <td class="num">{_fmt_br(d['v_bc'])}</td>
                        <td class="cen">{d['aliq_pred']}</td>
                        <td class="num">{_fmt_br(d['v_imposto'])}</td>
                        <td class="num">{_fmt_br(d['v_isentas'])}</td>
                        <td class="num">{_fmt_br(d['v_outras'])}</td>
                    </tr>"""
                html_rows += f"""
                <tr class="total">
                    <td><b>TOTAL</b></td>
                    <td><b>{rotulo_total}</b></td>
                    <td class="num"><b>{_fmt_br(tot_c)}</b></td>
                    <td class="num"><b>{_fmt_br(tot_bc)}</b></td>
                    <td class="cen">-</td>
                    <td class="num"><b>{_fmt_br(tot_imp)}</b></td>
                    <td class="num"><b>{_fmt_br(tot_ise)}</b></td>
                    <td class="num"><b>{_fmt_br(tot_out)}</b></td>
                </tr>"""
                return html_rows

            if regime == "Simples Nacional Híbrido":
                das_p = ap_pis.get("das_info") or {}
                rodape_pis = f"""
                <h3>3. PIS / COFINS — SIMPLES NACIONAL HÍBRIDO (RECOLHIDO NO DAS / PGDAS-D)</h3>
                <p>Como a empresa está no <b>Simples Nacional Híbrido</b>, o ICMS é apurado acima no RPA, enquanto PIS e COFINS são recolhidos unificados no DAS:</p>
                <p><b>Receita Bruta:</b> R$ {_fmt_br(das_p.get('receita_bruta'))} &nbsp;|&nbsp; <b>(-) Monofásico/Zero:</b> R$ {_fmt_br(das_p.get('receita_mono'))} &nbsp;|&nbsp; <b>(=) Base PIS/COFINS DAS:</b> R$ {_fmt_br(max(0.0, float(das_p.get('receita_bruta') or 0) - float(das_p.get('receita_mono') or 0)))}</p>"""
            elif regime == "Lucro Presumido":
                mp = ap_pis["mov"]
                rodape_pis = f"""
                <h3>3. APURAÇÃO PIS / COFINS — LUCRO PRESUMIDO (REGIME CUMULATIVO 0,65% / 3,00%)</h3>
                <p>Regime Cumulativo (sem aproveitamento de crédito pelas entradas):</p>
                <p><b>PIS Devido (0,65%):</b> R$ {_fmt_br(mp['deb_pis'])} &nbsp;|&nbsp; <b>COFINS Devida (3,00%):</b> R$ {_fmt_br(mp['deb_cofins'])} &nbsp;|&nbsp; <b>Total PIS/COFINS:</b> R$ {_fmt_br(mp['deb_pis'] + mp['deb_cofins'])}</p>"""
            else:
                mp = ap_pis["mov"]
                rodape_pis = f"""
                <h3>3. APURAÇÃO PIS / COFINS — LUCRO REAL (NÃO CUMULATIVO 1,65% / 7,60%)</h3>
                <p><b>PIS:</b> Débito R$ {_fmt_br(mp['deb_pis'])} (-) Crédito R$ {_fmt_br(mp['cred_pis'])} = <b>R$ {_fmt_br(max(0.0, mp['deb_pis'] - mp['cred_pis']))}</b></p>
                <p><b>COFINS:</b> Débito R$ {_fmt_br(mp['deb_cofins'])} (-) Crédito R$ {_fmt_br(mp['cred_cofins'])} = <b>R$ {_fmt_br(max(0.0, mp['deb_cofins'] - mp['cred_cofins']))}</b></p>"""

            corpo_html = f"""
            <h3>1. LIVRO DE ENTRADAS POR CFOP (ICMS)</h3>
            <table>
                <tr><th>CFOP</th><th>Descrição Resumida da Operação</th><th class="num">Valor Contábil (R$)</th><th class="num">Base de Cálculo (R$)</th><th class="cen">Alíq. Pred.</th><th class="num">Imposto Creditado (R$)</th><th class="num">Isentas / Não Trib. (R$)</th><th class="num">Outras (R$)</th></tr>
                {linhas_rpa(quadros['ENTRADA'], 'Total das Entradas')}
            </table>
            <h3>2. LIVRO DE SAÍDAS POR CFOP (ICMS)</h3>
            <table>
                <tr><th>CFOP</th><th>Descrição Resumida da Operação</th><th class="num">Valor Contábil (R$)</th><th class="num">Base de Cálculo (R$)</th><th class="cen">Alíq. Pred.</th><th class="num">Imposto Debitado (R$)</th><th class="num">Isentas / Não Trib. (R$)</th><th class="num">Outras (R$)</th></tr>
                {linhas_rpa(quadros['SAIDA'], 'Total das Saídas')}
            </table>
            {rodape_pis}"""

        html = f"""<!DOCTYPE html>
        <html lang="pt-BR"><head><meta charset="utf-8">
        <title>Apuração Fiscal - {empresa_ativa['razao_social']}</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 24px; color: #111; font-size: 12px; }}
            h2 {{ margin-bottom: 4px; }}
            .cab {{ border-bottom: 2px solid #222; padding-bottom: 8px; margin-bottom: 16px; }}
            table {{ width: 100%; border-collapse: collapse; margin-bottom: 20px; }}
            th, td {{ border-bottom: 1px solid #ccc; padding: 7px 6px; text-align: left; }}
            th {{ background: #f0f2f5; font-weight: bold; }}
            .num {{ text-align: right; }}
            .cen {{ text-align: center; }}
            .total td {{ border-top: 2px solid #222; background: #f8f9fa; }}
            @media print {{ .no-print {{ display: none; }} }}
        </style></head><body>
        <div class="no-print" style="margin-bottom:14px;">
            <button onclick="window.print()" style="padding:8px 16px;font-size:14px;cursor:pointer;">🖨️ Imprimir / Salvar PDF</button>
        </div>
        <div class="cab">
            <h2>DEMONSTRATIVO DE APURAÇÃO FISCAL — {empresa_ativa['razao_social']}</h2>
            <div>CNPJ: <b>{empresa_ativa['cnpj']}</b> | IE: <b>{empresa_ativa.get('ie', '')}</b> | Regime: <b>{regime}</b> | Competência: <b>{competencia_aaaa_mm}</b></div>
        </div>
        {corpo_html}
        </body></html>"""

        arq_html = os.path.join(tempfile.gettempdir(), f"Apuracao_{empresa_ativa['cnpj']}_{competencia_aaaa_mm}.html")
        with open(arq_html, "w", encoding="utf-8") as f:
            f.write(html)
        webbrowser.open(f"file://{arq_html}")

    ctk.CTkButton(topo, text="🖨️ Imprimir / Gerar PDF (Navegador)", fg_color="#2b6cb0", command=gerar_html_impressao).pack(side="right", padx=12, pady=8)

    if eh_simples_puro:
        ctk.CTkLabel(
            pop,
            text="📌 DEMONSTRATIVO SIMPLES NACIONAL PURO (SEGREGAÇÃO PGDAS-D / DAS — SEM DÉBITO E CRÉDITO DE ICMS)",
            font=("Arial", 13, "bold"), text_color="#68d391"
        ).pack(anchor="w", padx=16, pady=(4, 4))

        cols_s = ("cfop", "desc", "bruto", "st", "mono", "trib")
        tree_s = ttk.Treeview(pop, columns=cols_s, show="headings", height=10)
        headers_s = ["CFOP Saída", "Descrição da Receita", "Receita Bruta (R$)", "(-) Com ICMS-ST (R$)", "(-) Monofásico/Zero (R$)", "Base Tributada DAS (R$)"]
        widths_s = [90, 340, 155, 165, 175, 175]
        for c, h, w in zip(cols_s, headers_s, widths_s):
            tree_s.heading(c, text=h)
            tree_s.column(c, width=w, anchor="center" if c == "cfop" else ("w" if c == "desc" else "e"))
        tree_s.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        tot_b = tot_st = tot_m = tot_t = 0.0
        for d in quadros["SAIDA"]:
            trib = max(0.0, d["v_contabil"] - d["v_st_das"])
            tot_b += d["v_contabil"]
            tot_st += d["v_st_das"]
            tot_m += d["v_mono_das"]
            tot_t += trib
            tree_s.insert("", "end", values=(
                d["cfop_fmt"], d["descricao"], _fmt_br(d["v_contabil"]), _fmt_br(d["v_st_das"]), _fmt_br(d["v_mono_das"]), _fmt_br(trib)
            ))
        tree_s.insert("", "end", values=("TOTAL", "Total Segregação DAS", _fmt_br(tot_b), _fmt_br(tot_st), _fmt_br(tot_m), _fmt_br(tot_t)))
    else:
        for titulo_sec, lista_op, col_imp in [
            ("📥 ENTRADAS POR CFOP", quadros["ENTRADA"], "Imposto Creditado (R$)"),
            ("📤 SAÍDAS POR CFOP", quadros["SAIDA"], "Imposto Debitado (R$)"),
        ]:
            ctk.CTkLabel(pop, text=titulo_sec, font=("Arial", 13, "bold"), text_color="#68d391").pack(anchor="w", padx=16, pady=(4, 2))
            cols = ("cfop", "desc", "vc", "bc", "aliq", "imp", "ise", "out")
            tree = ttk.Treeview(pop, columns=cols, show="headings", height=6)
            headers = ["CFOP", "Descrição Resumida da Operação", "Valor Contábil (R$)", "Base de Cálculo (R$)", "Alíq. Média/Pred.", col_imp, "Isentas / Não Trib. (R$)", "Outras (R$)"]
            widths = [75, 290, 125, 125, 110, 135, 140, 120]
            for c, h, w in zip(cols, headers, widths):
                tree.heading(c, text=h)
                tree.column(c, width=w, anchor="center" if c in ("cfop", "aliq") else ("w" if c == "desc" else "e"))
            tree.pack(fill="x", padx=14, pady=(0, 8))

            tot_c = tot_bc = tot_imp = tot_ise = tot_out = 0.0
            for d in lista_op:
                tot_c += d["v_contabil"]
                tot_bc += d["v_bc"]
                tot_imp += d["v_imposto"]
                tot_ise += d["v_isentas"]
                tot_out += d["v_outras"]
                tree.insert("", "end", values=(
                    d["cfop_fmt"], d["descricao"], _fmt_br(d["v_contabil"]), _fmt_br(d["v_bc"]),
                    d["aliq_pred"], _fmt_br(d["v_imposto"]), _fmt_br(d["v_isentas"]), _fmt_br(d["v_outras"])
                ))
            tree.insert("", "end", values=(
                "TOTAL", "Total do Período", _fmt_br(tot_c), _fmt_br(tot_bc), "-",
                _fmt_br(tot_imp), _fmt_br(tot_ise), _fmt_br(tot_out)
            ))

    pop.lift()
    pop.focus_force()
