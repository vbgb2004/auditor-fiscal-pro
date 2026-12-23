import re
from banco import conectar, limpar_numeros

PERFIS_EMPRESA = [
    "Supermercado / Varejo Alimentício",
    "Distribuidora de Carnes / Açougue (SP)",
    "Distribuidora de Embalagens e Descartáveis",
    "Distribuidora de Hortifrúti (Frutas/Verduras)",
    "Padaria / Indústria Alimentícia",
]

# Vocabulário exclusivo para leitura das NOTAS DE ENTRADA (independente do saneamento de saída)
NCMS_EMBALAGEM = ("3923", "4819", "3920", "3921", "4821", "7612", "7010")
PALAVRAS_EMBALAGEM = ("BOBINA", "SACOLA", "EMBALAGEM", "ETIQUETA", "FILME STRETCH", "CAIXA PAPELAO", "BANDEJA ISOPOR", "COPO DESCARTAVEL")
PALAVRAS_LIMPEZA_CONSUMO = ("DETERGENTE", "AGUA SANITARIA", "VASSOURA", "RODO", "PAPEL HIGIENICO", "TONER", "CARTUCHO", "ESPONJA", "SACO LIXO")
NCMS_CARNE = ("0201", "0202", "0203", "0204", "0205", "0206", "0207", "0208", "0209", "0210")
PALAVRAS_CARNE = ("CARNE", "BOVINA", "SUINA", "FRANGO", "PICANHA", "ALCATRA", "COSTELA", "ACEM", "PATINHO", "CONTRA FILE", "COXAO", "MAMINHA", "FRALDINHA")
NCMS_HORTIFRUTI = ("0701", "0702", "0703", "0704", "0705", "0706", "0707", "0708", "0709", "0801", "0802", "0803", "0804", "0805", "0806", "0807", "0808", "0809", "0810")
PALAVRAS_CESTA_BASICA = ("ARROZ", "FEIJAO", "ACUCAR", "CAFE", "OLEO DE SOJA", "LEITE UHT", "FARINHA DE MANDIOCA", "MACARRAO")
PALAVRAS_ST_CAT68 = ("REFRIGERANTE", "COCA COLA", "GUARANA", "CERVEJA", "AGUA MINERAL", "LINGUICA", "SALSICHA", "MORTADELA", "FARINHA DE TRIGO")
PALAVRAS_TRIGO_INSUMO = ("TRIGO", "FARINHA DE TRIGO", "FARINHA TRIGO")
PALAVRAS_LEITE_INSUMO = ("LEITE", "LATICINIO", "CREME DE LEITE")

def _so_digitos(txt):
    return re.sub(r"\D", "", str(txt or ""))

def executar_auditoria_entradas(empresa_cnpj, perfil_selecionado, competencia_aaaa_mm=None):
    """
    Motor exclusivo de Auditoria Automática de Entradas.
    Não altera nem lê regras de saída; consulta apenas gatilhos de saída (4,5% carne)
    e ajustes de crédito outorgado lançados na apuração mensal.
    """
    cnpj = limpar_numeros(empresa_cnpj)
    conn = conectar()

    filtro_comp = ""
    params_comp = [cnpj]
    if competencia_aaaa_mm and competencia_aaaa_mm != "Todas":
        filtro_comp = " AND substr(nf.data_emissao, 1, 7) = ?"
        params_comp.append(competencia_aaaa_mm)

    # --------------------------------------------------------------------------
    # GATILHO 1: Verifica se há saídas de carne a 4,5% (Decreto 62.647/2017 - SP)
    # --------------------------------------------------------------------------
    saidas_carne_45 = conn.execute(
        f"""
        SELECT COUNT(it.id) AS qtd
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'SAIDA'
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
          AND ABS(it.p_icms - 4.5) < 0.05
          {filtro_comp}
        """,
        params_comp,
    ).fetchone()["qtd"]

    # --------------------------------------------------------------------------
    # GATILHO 2: Verifica Ajustes de Crédito Outorgado na Apuração Mensal (Art. 71 / Anexo III)
    # --------------------------------------------------------------------------
    filtro_aj = " AND competencia = ?" if (competencia_aaaa_mm and competencia_aaaa_mm != "Todas") else ""
    ajustes_outorgados = conn.execute(
        f"""
        SELECT codigo_ajuste, descricao, valor
        FROM apuracoes_ajustes
        WHERE empresa_cnpj = ? AND tributo = 'ICMS' AND tipo_ajuste = 'OUTRO_CREDITO'
          AND (codigo_ajuste LIKE 'SP02071%' OR UPPER(descricao) LIKE '%OUTORGADO%')
          {filtro_aj}
        """,
        params_comp,
    ).fetchall()

    tem_outorgado_trigo = any("TRIGO" in str(a["descricao"]).upper() or a["codigo_ajuste"] == "SP020718" for a in ajustes_outorgados)
    tem_outorgado_leite = any("LEITE" in str(a["descricao"]).upper() or a["codigo_ajuste"] == "SP020719" for a in ajustes_outorgados)
    tem_outorgado_geral = len(ajustes_outorgados) > 0

    # --------------------------------------------------------------------------
    # INCONSISTÊNCIA ESTRUTURAL: Notas de Entrada SEM NENHUM PRODUTO cadastrado
    # --------------------------------------------------------------------------
    notas_vazias = conn.execute(
        f"""
        SELECT nf.chave_acesso, nf.numero, nf.data_emissao, nf.participante_cnpj, nf.valor_total
        FROM notas_fiscais nf
        LEFT JOIN notas_itens it ON it.chave_acesso = nf.chave_acesso
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'ENTRADA'
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
          {filtro_comp}
        GROUP BY nf.chave_acesso
        HAVING COUNT(it.id) = 0
        """,
        params_comp,
    ).fetchall()

    # --------------------------------------------------------------------------
    # VARREDURA DOS ITENS DAS NOTAS DE ENTRADA
    # --------------------------------------------------------------------------
    itens_entrada = conn.execute(
        f"""
        SELECT it.id AS item_id, nf.chave_acesso, nf.numero AS nf_num, nf.data_emissao,
               nf.participante_cnpj, it.codigo_produto, it.cfop_escriturado, it.cst_icms,
               it.v_prod, it.v_bc_icms, it.p_icms, it.v_icms,
               COALESCE(pr.descricao, it.codigo_produto) AS descricao,
               COALESCE(pr.ncm, '') AS ncm
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        LEFT JOIN produtos pr ON pr.codigo_produto = it.codigo_produto AND pr.empresa_cnpj = nf.empresa_cnpj
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'ENTRADA'
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
          {filtro_comp}
        ORDER BY nf.data_emissao, nf.numero, it.num_item
        """,
        params_comp,
    ).fetchall()
    conn.close()

    divergencias = []

    # 1. Registra notas sem produtos logo no topo do diagnóstico
    for nv in notas_vazias:
        divergencias.append({
            "item_id": 0,
            "chave_acesso": nv["chave_acesso"],
            "nf": nv["numero"],
            "emissao": nv["data_emissao"],
            "produto": "⚠️ NOTA SEM PRODUTOS / ITENS",
            "ncm": "-",
            "cfop_atual": "-",
            "icms_indevido": 0.0,
            "cfop_sugerido": "-",
            "cst_sugerido": "-",
            "motivo": f"Inconsistência estrutural: NF {nv['numero']} (R$ {nv['valor_total']:.2f}) não possui nenhum item lançado. Abra a ficha para lançar ou exclua a nota.",
        })

    # 2. Analisa cada item das notas de entrada
    for it in itens_entrada:
        desc_up = str(it["descricao"] or "").upper()
        ncm_dig = _so_digitos(it["ncm"])
        cfop = str(it["cfop_escriturado"] or "").strip()
        v_bc = float(it["v_bc_icms"] or 0.0)
        aliq = float(it["p_icms"] or 0.0)
        v_icms = float(it["v_icms"] or 0.0)

        eh_embalagem = ncm_dig.startswith(NCMS_EMBALAGEM) or any(p in desc_up for p in PALAVRAS_EMBALAGEM)
        eh_limpeza = any(p in desc_up for p in PALAVRAS_LIMPEZA_CONSUMO)
        eh_carne = ncm_dig.startswith(NCMS_CARNE) or any(p in desc_up for p in PALAVRAS_CARNE)
        eh_hortifruti = ncm_dig.startswith(NCMS_HORTIFRUTI)
        eh_cesta = any(p in desc_up for p in PALAVRAS_CESTA_BASICA)
        eh_st_cat68 = any(p in desc_up for p in PALAVRAS_ST_CAT68)

        # A) Inconsistência de CFOP de Saída em Nota de Entrada
        if cfop and cfop[0] in ("5", "6", "7"):
            divergencias.append({
                "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                "cfop_atual": cfop, "icms_indevido": 0.0,
                "cfop_sugerido": ("1" + cfop[1:]) if cfop.startswith("5") else ("2" + cfop[1:]),
                "cst_sugerido": it["cst_icms"] or "000",
                "motivo": f"Inconsistência: Nota de ENTRADA escriturada com CFOP de saída ({cfop}).",
            })
            continue

        # B) Divergência matemática (Base ICMS x Alíquota != Valor ICMS)
        icms_calc = round(v_bc * aliq / 100.0, 2)
        if v_bc > 0 and abs(icms_calc - v_icms) > 0.05:
            divergencias.append({
                "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                "cfop_atual": cfop, "icms_indevido": max(0.0, round(v_icms - icms_calc, 2)),
                "cfop_sugerido": cfop, "cst_sugerido": it["cst_icms"] or "000",
                "motivo": f"Divergência de cálculo na entrada: Base R$ {v_bc:.2f} x {aliq:.2f}% = R$ {icms_calc:.2f} (escriturado R$ {v_icms:.2f}).",
            })
            continue

        # C) Gatilho Crédito Outorgado (Art. 71 / Anexo III RICMS/SP) -> Estorno de crédito nos insumos
        if v_icms > 0 and tem_outorgado_geral:
            bate_trigo = tem_outorgado_trigo and any(p in desc_up for p in PALAVRAS_TRIGO_INSUMO)
            bate_leite = tem_outorgado_leite and any(p in desc_up for p in PALAVRAS_LEITE_INSUMO)
            if bate_trigo or bate_leite:
                divergencias.append({
                    "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                    "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                    "cfop_atual": cfop, "icms_indevido": v_icms,
                    "cfop_sugerido": "1101" if cfop.startswith("1") else "2101",
                    "cst_sugerido": "090",
                    "motivo": f"Crédito Outorgado ativo na Apuração Mensal (Art. 71/Anexo III): vedado aproveitamento de crédito normal (R$ {v_icms:.2f}) na entrada deste insumo.",
                })
                continue

        # D) Gatilho Saída Carne a 4,5% (Decreto 62.647/2017 - SP) -> Vedação de crédito na entrada
        if eh_carne and v_icms > 0 and (saidas_carne_45 > 0 or "Carnes" in perfil_selecionado):
            divergencias.append({
                "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                "cfop_atual": cfop, "icms_indevido": v_icms,
                "cfop_sugerido": "1403" if cfop.startswith("1") else "2403",
                "cst_sugerido": "060",
                "motivo": f"Saídas a 4,5% detectadas (Decreto 62.647/2017 - SP): vedado crédito de ICMS (R$ {v_icms:.2f}) na entrada de carne (não aplica Art. 74).",
            })
            continue

        # E) Regras Específicas por Perfil de Empresa (Embalagens / Bobinas / Limpeza)
        if eh_embalagem:
            if "Embalagens" in perfil_selecionado:
                if cfop in ("1556", "2556"):
                    divergencias.append({
                        "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                        "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                        "cfop_atual": cfop, "icms_indevido": 0.0,
                        "cfop_sugerido": "1102" if cfop.startswith("1") else "2102",
                        "cst_sugerido": "000",
                        "motivo": "Perfil Distribuidora de Embalagens: mercadoria destinada à revenda (permite crédito de ICMS no CFOP 1102/2102).",
                    })
            else:
                if v_icms > 0 or cfop in ("1102", "2102", "1101", "2101"):
                    divergencias.append({
                        "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                        "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                        "cfop_atual": cfop, "icms_indevido": v_icms,
                        "cfop_sugerido": "1556" if cfop.startswith("1") else "2556",
                        "cst_sugerido": "090",
                        "motivo": f"Perfil '{perfil_selecionado.split('/')[0].strip()}' não revende bobinas/embalagens: vedado crédito (R$ {v_icms:.2f}). Lançar como Uso/Consumo.",
                    })
            continue

        if eh_limpeza and "Supermercado" not in perfil_selecionado and (v_icms > 0 or cfop in ("1102", "2102")):
            divergencias.append({
                "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                "cfop_atual": cfop, "icms_indevido": v_icms,
                "cfop_sugerido": "1556" if cfop.startswith("1") else "2556",
                "cst_sugerido": "090",
                "motivo": "Material de limpeza/consumo interno: vedado aproveitamento de crédito de ICMS.",
            })
            continue

        # F) Hortifrúti Isento (Arts. 36, 135 e 140 Anexo I RICMS/SP)
        if "Hortifrúti" in perfil_selecionado and eh_hortifruti and v_icms > 0:
            divergencias.append({
                "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                "cfop_atual": cfop, "icms_indevido": v_icms,
                "cfop_sugerido": "1102" if cfop.startswith("1") else "2102",
                "cst_sugerido": "040",
                "motivo": f"Hortifrúti isento (Arts. 36/135/140 Anexo I SP): crédito de ICMS (R$ {v_icms:.2f}) indevido na entrada.",
            })
            continue

        # G) Produtos sujeitos à ST (Portaria CAT 68/2019) entrados com crédito normal
        if eh_st_cat68 and v_icms > 0 and cfop in ("1102", "2102"):
            divergencias.append({
                "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                "cfop_atual": cfop, "icms_indevido": v_icms,
                "cfop_sugerido": "1403" if cfop.startswith("1") else "2403",
                "cst_sugerido": "060",
                "motivo": f"Item sujeito à ST (Portaria CAT 68/2019): na entrada para revenda deve usar CFOP 1403/2403 sem crédito de ICMS (R$ {v_icms:.2f}).",
            })
            continue

        # H) Cesta Básica (Art. 3º Anexo II RICMS/SP) - Estorno de crédito acima de 7%
        if eh_cesta and aliq > 7.0 and v_icms > 0:
            icms_permitido = round(v_bc * 0.07, 2)
            excedente = round(v_icms - icms_permitido, 2)
            if excedente > 0:
                divergencias.append({
                    "item_id": it["item_id"], "chave_acesso": it["chave_acesso"], "nf": it["nf_num"],
                    "emissao": it["data_emissao"], "produto": it["descricao"][:35], "ncm": ncm_dig or "-",
                    "cfop_atual": cfop, "icms_indevido": excedente,
                    "cfop_sugerido": cfop, "cst_sugerido": "020",
                    "motivo": f"Cesta Básica (Art. 3º Anexo II SP): saída interna com carga de 7%. Estornar crédito excedente de R$ {excedente:.2f} (entrada {aliq:.2f}% > 7%).",
                })

    return {
        "saidas_carne_45": saidas_carne_45,
        "tem_outorgado": tem_outorgado_geral,
        "notas_sem_itens": len(notas_vazias),
        "total_itens_analisados": len(itens_entrada),
        "divergencias": divergencias,
    }
