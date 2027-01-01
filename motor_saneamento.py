import re
import unicodedata
from datetime import datetime
from base_fiscal_sp import conectar_base_fiscal, inicializar_base_fiscal_sp

MARCAS_CONHECIDAS = {
    "PANCO", "WICKBOLD", "PULLMAN", "BAUDUCCO", "VISCONTI", "NUTRELLA", "PLUS VITA",
    "SEVEN BOYS", "BIMBO", "NESTLE", "GAROTO", "LACTA", "COCA COLA", "GUARANA ANTARCTICA",
    "FANTA", "PEPSI", "SADIA", "PERDIGAO", "SEARA", "FRIBOI", "AURORA", "YPE", "OMO",
    "TIXAN", "BRILHANTE", "COLGATE", "SORRISO", "ORAL B", "WHISKAS", "PEDIGREE",
    "DORITOS", "FANDANGOS", "CEBOLITOS", "CHEETOS", "RUFFLES", "MARILAN", "TRAKINAS",
    "TODDY", "NESCAU", "TODDYNHO", "ITALAC", "PIRACANJUBA", "PARMALAT", "ELEGE",
    "CAMIL", "TIO JOAO", "KICALDO", "QUAKER", "GOMES DA COSTA", "COQUEIRO", "HELLMANNS",
    "HEINZ", "FORNO DE MINAS", "SKOL", "BRAHMA", "HEINEKEN", "ANTARCTICA", "BUDWEISER"
}

def normalizar_texto_busca(txt):
    if not txt:
        return ""
    s = unicodedata.normalize("NFD", str(txt).upper())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9\s\.]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def extrair_atributos_descricao(descricao_original):
    norm = normalizar_texto_busca(descricao_original)
    atributos = {
        "marca_detectada": "",
        "peso_volume": "",
        "apresentacao": "normal",
        "negacoes": [],
        "marcadores_origem": [],
    }

    for m in MARCAS_CONHECIDAS:
        if re.search(r"\b" + re.escape(m) + r"\b", norm):
            atributos["marca_detectada"] = m
            atributos["marcadores_origem"].append({"tipo": "MARCA_COMERCIAL", "valor": m, "peso": 0.35})
            break

    m_peso = re.search(r"\b(\d+(?:[\.,]\d+)?\s*(?:KG|G|GR|ML|L|LT|UN|PCT|CX))\b", norm)
    if m_peso:
        atributos["peso_volume"] = m_peso.group(1)

    for termo_apres, rotulo in [
        ("CONGELAD", "congelado"), ("RESFRIAD", "resfriado"), ("FRESC", "fresco"),
        ("IN NATURA", "in_natura"), ("COZID", "cozido"), ("ENLATAD", "enlatado"),
        ("EM CONSERVA", "conserva"), ("DESCASCAD", "minimamente_processado"),
        ("PICAD", "minimamente_processado"), ("RALAD", "minimamente_processado"),
        ("PASSA", "seco_desidratado"), ("TORRAD", "torrado"), ("TEMPERAD", "temperado"),
        ("EM PO", "em_po"), ("INSTANTANE", "instantaneo"), ("RECHEAD", "recheado"),
    ]:
        if termo_apres in norm:
            atributos["apresentacao"] = rotulo
            break

    for neg in ("SEM", "NAO", "ZERO", "DIET", "LIGHT"):
        if re.search(r"\b" + neg + r"\b", norm):
            atributos["negacoes"].append(neg)

    if re.search(r"\b(?:FABRICACAO PROPRIA|FAB PROPRIA|PRODUCAO PROPRIA)\b", norm):
        atributos["marcadores_origem"].append({"tipo": "TERMO_FAB_PROPRIA", "valor": "FABRICACAO_PROPRIA", "peso": 0.45})
    elif re.search(r"\b(?:PADARIA|CONFEITARIA|ARTESANAL|FAB)\b", norm):
        atributos["marcadores_origem"].append({"tipo": "TERMO_PADARIA_FRACO", "valor": "PADARIA_OU_FAB", "peso": 0.25})

    return norm, atributos

def validar_e_sugerir_ncm(descricao_norm, ncm_cadastrado, data_base="2026-12-30"):
    inicializar_base_fiscal_sp()
    ncm_limpo = re.sub(r"\D", "", str(ncm_cadastrado or ""))
    conn = conectar_base_fiscal()

    ncm_valido_tipi = False
    desc_oficial_atual = ""
    if len(ncm_limpo) == 8:
        row = conn.execute("SELECT * FROM ncm_tipi WHERE ncm = ? AND status = 'vigente'", (ncm_limpo,)).fetchone()
        if row:
            ncm_valido_tipi = True
            desc_oficial_atual = row["descricao_oficial"]

    candidatos = []
    todos_ncms = conn.execute("SELECT * FROM ncm_tipi WHERE status = 'vigente'").fetchall()
    conn.close()

    for r in todos_ncms:
        pals = [p.strip() for p in (r["palavras_chave"] or "").split(",") if p.strip()]
        score = 0
        evid = []
        for p in pals:
            if re.search(r"\b" + re.escape(p) + r"\b", descricao_norm):
                score += len(p.split()) * 2
                evid.append(p)
        if score > 0:
            candidatos.append({
                "codigo": r["ncm"],
                "descricao_oficial": r["descricao_oficial"],
                "score": score,
                "confianca": min(0.95, 0.60 + (score * 0.08)),
                "evidencias": evid,
            })

    candidatos.sort(key=lambda x: x["score"], reverse=True)
    top_candidatos = candidatos[:3]

    precisa_revisao = False
    ncm_sugerido = ncm_limpo if ncm_valido_tipi else ""
    motivo = ""

    if not ncm_valido_tipi:
        if top_candidatos and top_candidatos[0]["confianca"] >= 0.75:
            ncm_sugerido = top_candidatos[0]["codigo"]
            motivo = f"NCM cadastrado '{ncm_limpo}' corrigido pela TIPI para {ncm_sugerido} ({top_candidatos[0]['descricao_oficial']})."
        elif len(ncm_limpo) == 8 and ncm_limpo not in ("00000000", "99999999") and len(descricao_norm.split()) >= 2:
            ncm_valido_tipi = True
            ncm_sugerido = ncm_limpo
        else:
            precisa_revisao = True
            motivo = f"NCM cadastrado '{ncm_limpo}' inválido e descrição sem correspondência unívoca na TIPI."
    elif top_candidatos and top_candidatos[0]["codigo"][:4] != ncm_limpo[:4]:
        if len(top_candidatos) > 1 and top_candidatos[0]["score"] == top_candidatos[1]["score"]:
            precisa_revisao = True
            motivo = f"Conflito entre candidatos de NCM ({top_candidatos[0]['codigo']} vs {top_candidatos[1]['codigo']})."
        else:
            ncm_sugerido = top_candidatos[0]["codigo"]
            motivo = f"NCM cadastrado ({ncm_limpo}) diverge da descrição; corrigido pela TIPI para {ncm_sugerido}."

    return {
        "cadastrado": ncm_limpo,
        "valido_tipi": ncm_valido_tipi,
        "descricao_tipi_atual": desc_oficial_atual,
        "sugerido": ncm_sugerido,
        "candidatos": top_candidatos,
        "precisa_revisao": precisa_revisao,
        "motivo": motivo,
    }

def determinar_origem_mercadoria(atributos, contexto):
    evidencias = list(atributos.get("marcadores_origem") or [])
    conflitos = []

    if contexto.get("fabricante_igual_empresa"):
        evidencias.append({"tipo": "FABRICANTE_PROPRIO", "valor": "CNPJ_EMPRESA", "peso": 0.90})
    if contexto.get("ordem_producao"):
        evidencias.append({"tipo": "ORDEM_PRODUCAO", "valor": contexto["ordem_producao"], "peso": 0.90})
    if contexto.get("fornecedor_terceiro") or contexto.get("gtin_terceiro"):
        evidencias.append({"tipo": "FORNECEDOR_TERCEIRO", "valor": "COMPRA_REVENDA", "peso": 0.80})

    score_revenda = sum(e["peso"] for e in evidencias if e["tipo"] in ("MARCA_COMERCIAL", "FORNECEDOR_TERCEIRO"))
    score_fab = sum(e["peso"] for e in evidencias if e["tipo"] in ("FABRICANTE_PROPRIO", "ORDEM_PRODUCAO", "TERMO_FAB_PROPRIA", "TERMO_PADARIA_FRACO"))

    if score_revenda > 0 and score_fab > 0:
        conflitos.append("Conflito entre marca comercial de terceiro e marcador textual de fabricação própria.")
        return {"origem": "INDEFINIDA", "confianca": 0.30, "evidencias": evidencias, "conflitos": conflitos, "presumida": False}

    if contexto.get("finalidade") == "INDUSTRIALIZACAO":
        return {"origem": "INSUMO_PARA_INDUSTRIALIZACAO", "confianca": 0.85, "evidencias": evidencias, "conflitos": [], "presumida": False}

    if score_fab >= 0.70:
        return {"origem": "FABRICACAO_PROPRIA", "confianca": min(0.95, score_fab), "evidencias": evidencias, "conflitos": [], "presumida": False}

    if score_revenda >= 0.35:
        return {"origem": "REVENDA", "confianca": min(0.95, 0.50 + score_revenda), "evidencias": evidencias, "conflitos": [], "presumida": False}

    premissa = contexto.get("premissa_origem", "REVISAO_MANUAL")
    if premissa == "PRESUMIR_REVENDA":
        return {"origem": "REVENDA", "confianca": 0.40, "evidencias": evidencias, "conflitos": ["Origem definida por premissa da tela (ORIGEM_PRESUMIDA)."], "presumida": True}
    if premissa == "PRESUMIR_FAB_PROPRIA":
        return {"origem": "FABRICACAO_PROPRIA", "confianca": 0.40, "evidencias": evidencias, "conflitos": ["Origem definida por premissa da tela (ORIGEM_PRESUMIDA)."], "presumida": True}

    return {"origem": "INDEFINIDA", "confianca": 0.25, "evidencias": evidencias, "conflitos": ["Evidência insuficiente para afirmar origem sem revisão humana."], "presumida": False}

def derivar_cst_csosn(crt, tratamento, eh_substituto=False):
    crt = int(crt or 3)
    if crt in (1, 4):
        mapa_csosn = {
            "TRIBUTADO_INTEGRAL": "102",
            "REDUCAO_BASE": "102",
            "ISENTO": "400",
            "NAO_TRIBUTADO": "400",
            "IMUNE": "300",
            "ST": "202" if eh_substituto else "500",
            "REGIME_ESPECIAL": "900",
        }
        return "", mapa_csosn.get(tratamento, "102")
    else:
        mapa_cst = {
            "TRIBUTADO_INTEGRAL": "000",
            "REDUCAO_BASE": "020",
            "ISENTO": "040",
            "NAO_TRIBUTADO": "041",
            "ST": "010" if eh_substituto else "060",
            "REGIME_ESPECIAL": "090",
        }
        return mapa_cst.get(tratamento, "000"), ""

def executar_matriz_decisao_sp(produto, contexto):
    inicializar_base_fiscal_sp()
    data_base = contexto.get("data_base") or datetime.now().strftime("%Y-%m-%d")
    crt = int(contexto.get("crt") or 3)
    operacao = contexto.get("operacao") or "VENDA_INTERNA"
    destinatario = contexto.get("destinatario") or "CONSUMIDOR_FINAL"
    finalidade = contexto.get("finalidade") or "REVENDA"
    regime_carnes = contexto.get("regime_carnes") or "NAO_OPTANTE"
    papel = contexto.get("papel_empresa") or "VAREJISTA"

    desc_orig = produto.get("descricao_original") or ""
    desc_norm, atributos = extrair_atributos_descricao(desc_orig)
    res_ncm = validar_e_sugerir_ncm(desc_norm, produto.get("ncm_cadastrado"), data_base=data_base)
    res_origem = determinar_origem_mercadoria(atributos, contexto)

    ncm_final = res_ncm["sugerido"] or res_ncm["cadastrado"]
    erros_validador = []
    alertas = []
    regras_testadas = []
    fontes_usadas = []

    if res_ncm["precisa_revisao"]:
        erros_validador.append({"codigo": "NCM_AMBIGUO_OU_INVALIDO", "mensagem": res_ncm["motivo"], "campo": "ncm"})

    if res_origem["origem"] == "INDEFINIDA":
        erros_validador.append({"codigo": "ORIGEM_INDEFINIDA", "mensagem": "Origem da mercadoria não comprovada; requer revisão humana.", "campo": "origem"})
    elif res_origem["presumida"]:
        alertas.append("ORIGEM_PRESUMIDA: Origem definida apenas por premissa padrão (aprovação em lote bloqueada).")

    conn = conectar_base_fiscal()

    tratamento = "TRIBUTADO_INTEGRAL"
    aliq_nominal = 18.0
    red_base_pct = 0.0
    carga_efetiva = 18.0
    cest_final = ""
    cbenef_final = ""
    cfop_final = "5102" if operacao == "VENDA_INTERNA" else "6102"
    cst_pis, cst_cof = ("01", "01")

    apres = atributos["apresentacao"]
    eh_interna = (operacao == "VENDA_INTERNA")
    eh_industrializacao = (finalidade == "INDUSTRIALIZACAO")

    # 1. Isenções Anexo I RICMS/SP
    if eh_interna and not eh_industrializacao and apres not in ("congelado", "cozido", "conserva", "enlatado", "seco_desidratado", "torrado"):
        if re.search(r"\bARROZ\b", desc_norm) and "DOCE" not in desc_norm:
            tratamento, aliq_nominal, carga_efetiva, cbenef_final = "ISENTO", 0.0, 0.0, "SP011680"
            cst_pis, cst_cof = "06", "06"
            fontes_usadas.append("RICMS_SP_AN1_ART168")
            regras_testadas.append("APROVADA: Art. 168 Anexo I RICMS/SP (Isenção Arroz)")
        elif re.search(r"\bFEIJAO\b", desc_norm):
            tratamento, aliq_nominal, carga_efetiva, cbenef_final = "ISENTO", 0.0, 0.0, "SP011690"
            cst_pis, cst_cof = "06", "06"
            fontes_usadas.append("RICMS_SP_AN1_ART169")
            regras_testadas.append("APROVADA: Art. 169 Anexo I RICMS/SP (Isenção Feijão)")
        elif re.search(r"\b(MACA|PERA)\b", desc_norm) and not re.search(r"\b(MACARRAO|LARANJA PERA)\b", desc_norm):
            tratamento, aliq_nominal, carga_efetiva, cbenef_final = "ISENTO", 0.0, 0.0, "SP011400"
            cst_pis, cst_cof = "06", "06"
            fontes_usadas.append("RICMS_SP_AN1_ART140")
            regras_testadas.append("APROVADA: Art. 140 Anexo I RICMS/SP (Isenção Maçã e Pera)")
        elif re.search(r"\bFARINHA DE MANDIOCA\b", desc_norm):
            tratamento, aliq_nominal, carga_efetiva, cbenef_final = "ISENTO", 0.0, 0.0, "SP010030"
            cst_pis, cst_cof = "06", "06"
            regras_testadas.append("APROVADA: Anexo I RICMS/SP (Isenção Farinha de Mandioca)")
        elif apres == "minimamente_processado" and re.search(r"\b(MANDIOCA|ALFACE|SALADA|ABOBORA|COUVE|CENOURA)\b", desc_norm):
            tratamento, aliq_nominal, carga_efetiva, cbenef_final = "ISENTO", 0.0, 0.0, "SP011350"
            cst_pis, cst_cof = "06", "06"
            fontes_usadas.append("RICMS_SP_AN1_ART135")
            regras_testadas.append("APROVADA: Art. 135 Anexo I RICMS/SP (FLV minimamente processado)")
        elif re.search(r"\b(BANANA|LARANJA|TOMATE|ALFACE|BATATA|CEBOLA|ALHO|MAMAO|UVA|MELANCIA|LIMAO|CENOURA|MORANGO|ABACAXI|MANGA|OVO|OVOS)\b", desc_norm) and not re.search(r"\b(PALITO|CHIPS|PALHA|MACARRAO|ESPAGUETE|CODORNA|MOLHO|EXTRATO|POLPA|KETCHUP|CATCHUP|SUCO)\b", desc_norm):
            tratamento, aliq_nominal, carga_efetiva, cbenef_final = "ISENTO", 0.0, 0.0, "SP010360"
            cst_pis, cst_cof = "06", "06"
            fontes_usadas.append("RICMS_SP_AN1_ART036")
            regras_testadas.append("APROVADA: Art. 36 Anexo I RICMS/SP (Hortifruti e Ovos in natura)")

    # 2. Carnes Cap. 02 (Exclui Bacon, Presunto, Apresuntado, Peito de Peru, Almôndega, Nuggets)
    if tratamento == "TRIBUTADO_INTEGRAL" and ncm_final.startswith("02") and not re.search(r"\b(RACAO|BISCOITO|BIFINHO|NUGGETS|EMPANADO|LINGUICA|SALSICHA|BACON|PRESUNTO|APRESUNTADO|PEITO DE PERU|ALMONDEGA)\b", desc_norm):
        f_carne = conn.execute("SELECT * FROM fontes_legais WHERE id = 'DEC_62647_2017_CARNES'").fetchone()
        vig_fim_carne = f_carne["vigencia_fim"] if f_carne else "2026-12-31"
        elegivel_45 = (
            eh_interna and (
                regime_carnes == "ACOUGUE_ART1"
                or (regime_carnes == "SUPERMERCADO_ART2A" and destinatario == "CONSUMIDOR_FINAL")
            )
        )
        if elegivel_45:
            if vig_fim_carne and data_base > vig_fim_carne:
                erros_validador.append({
                    "codigo": "BENEFICIO_VIGENCIA_NAO_CONFIRMADA",
                    "mensagem": f"Decreto 62.647/2017 com vigência até {vig_fim_carne} sem prorrogação confirmada na data-base {data_base}.",
                    "campo": "icms.beneficio"
                })
                fontes_usadas.append("DEC_62647_2017_CARNES")
            else:
                tratamento, aliq_nominal, red_base_pct, carga_efetiva, cbenef_final = "REGIME_ESPECIAL", 18.0, 75.0, 4.5, "SP040200"
                cst_pis, cst_cof = "06", "06"
                fontes_usadas.append("DEC_62647_2017_CARNES")
                regras_testadas.append(f"APROVADA: Decreto 62.647/2017 ({regime_carnes}) -> Carga 4,5%")
        else:
            tratamento, aliq_nominal, red_base_pct, carga_efetiva, cbenef_final = "REDUCAO_BASE", 18.0, 61.11, 7.0, "SP020740"
            cst_pis, cst_cof = "06", "06"
            fontes_usadas.append("RICMS_SP_AN2_ART074")
            regras_testadas.append("APROVADA: Art. 74 Anexo II RICMS/SP (Saída não elegível ao 4,5% -> Regime Normal)")

    # 3. Candidatos Normativos (ST CAT 68, Redução Anexo II e Arts. 52-56)
    candidatos_normativos = []

    # 3A. Substituição Tributária (Portaria CAT 68/2019)
    if ncm_final and res_origem["origem"] == "REVENDA" and not eh_industrializacao:
        cat_rows = conn.execute("SELECT * FROM cest_cat68").fetchall()
        for cr in cat_rows:
            bate_ncm = (cr["ncm_prefixo"] == ncm_final[:4])
            bate_desc = False
            if cr["cest"] == "17.021.00" and re.search(r"\b(CREME DE LEITE|REQUEIJAO)\b", desc_norm):
                bate_desc = True
            elif cr["cest"] == "17.022.00" and re.search(r"\bMANTEIGA\b", desc_norm):
                bate_desc = True
            elif cr["cest"] == "17.023.00" and re.search(r"\b(IOGURTE|LEITE FERMENTADO|YAKULT)\b", desc_norm):
                bate_desc = True
            elif cr["cest"] == "17.024.00" and re.search(r"\bMARGARINA\b", desc_norm):
                bate_desc = True
            elif cr["cest"] in ("17.083.00", "17.084.00") and re.search(r"\b(LINGUICA|SALSICHA|MORTADELA|SALAME|PAIO|PRESUNTO|APRESUNTADO|PEITO DE PERU|ALMONDEGA|NUGGETS|EMPANADO|HAMBURGUER|KIBE|QUIBE)\b", desc_norm):
                bate_desc = True
            elif cr["cest"] == "17.049.00" and re.search(r"\b(MACARRAO INSTANTANEO|MIOJO)\b", desc_norm):
                bate_desc = True
            elif cr["cest"] == "17.031.00" and re.search(r"\b(MOLHO|EXTRATO DE TOMATE|MAIONESE|KETCHUP|CATCHUP|MOSTARDA)\b", desc_norm):
                bate_desc = True
            elif cr["cest"] == "17.030.00" and re.search(r"\b(CONSERVA|AZEITONA|PALMITO)\b", desc_norm) and "OVO" not in desc_norm:
                bate_desc = True
            elif cr["cest"] == "03.021.00" and re.search(r"\b(CERVEJA|CHOPE)\b", desc_norm):
                bate_desc = True

            if not (bate_ncm or bate_desc):
                continue

            if cr["status"] == "revogada" or (cr["vigencia_fim"] and data_base > cr["vigencia_fim"]):
                regras_testadas.append(f"REJEITADA ST ({cr['cest']}): Revogada em {cr['vigencia_fim']} ({cr['norma_alteradora']}).")
                continue

            if cr["cest"] == "03.021.00" and re.search(r"\b(SKOL BEATS|BEATS)\b", desc_norm):
                regras_testadas.append("REJEITADA ST (03.021.00): Skol Beats / Beats (NCM 2206) excluída da ST de cervejas -> Tributada 18%.")
                continue
            if cr["cest"] == "17.080.00" and re.search(r"\bATUM\b", desc_norm) and not re.search(r"\b(OLEO|CONSERVA|ENLATADO|MOLHO)\b", desc_norm):
                regras_testadas.append("REJEITADA ST (17.080.00): Atum in natura/fresco segue Cesta Básica (Art. 3º Anexo II - 7%).")
                continue
            if cr["cest"] in ("17.053.00", "17.062.00") and re.search(r"\b(AGUA E SAL|CREAM CRACKER|PAO FRANCES)\b", desc_norm):
                regras_testadas.append(f"REJEITADA ST ({cr['cest']}): Item pertence à Cesta Básica (Art. 3º Anexo II - 7%).")
                continue
            if cr["cest"] == "17.049.00" and not re.search(r"\b(INSTANTANEO|MIOJO|RECHEADO|LASANHA PRONTA)\b", desc_norm):
                regras_testadas.append("REJEITADA ST (17.049.00): Massa alimentícia seca comum pertence à Cesta Básica (Art. 3º Anexo II - 7%).")
                continue
            if cr["cest"] == "17.003.00" and re.search(r"\b(BEBIDA LACTEA|TODDYNHO|NESCAU PRONTO)\b", desc_norm):
                regras_testadas.append("REJEITADA ST (17.003.00): Bebida láctea não integra ST de chocolates (Tributada 18%).")
                continue
            if cr["cest"] == "03.007.00" and re.search(r"\bAGUA MINERAL\b", desc_norm):
                regras_testadas.append("REJEITADA ST (03.007.00): Água mineral excluída da ST em SP (Tributada 18%).")
                continue
            if re.search(r"\bBACON\b", desc_norm):
                continue

            candidatos_normativos.append({
                "prioridade": 2,
                "tratamento": "ST",
                "aliq_nominal": 0.0,
                "red_base": 0.0,
                "carga_efetiva": 0.0,
                "cest": cr["cest"].replace(".", ""),
                "cfop": "5405" if eh_interna else "6404",
                "cbenef": "",
                "fonte": "PORT_CAT68_2019",
                "regra_txt": f"Portaria CAT 68/2019 ({cr['anexo']} item {cr['item_anexo']} | CEST {cr['cest']})",
                "alerta": cr["alerta_transicao"],
            })
            break

    # 3B. Redução de Base de Cálculo (Anexo II RICMS/SP)
    if eh_interna:
        eh_oleo_cesta = re.search(r"\b(OLEO DE SOJA|OLEO DE MILHO|OLEO DE GIRASSOL|OLEO DE CANOLA|OLEO VEGETAL)\b", desc_norm) and not re.search(r"\b(OLIVA|AZEITE)\b", desc_norm)
        eh_sal_cesta = re.search(r"\b(SAL|SAL REFINADO|SAL DE COZINHA|SAL MARINHO)\b", desc_norm) and not re.search(r"\b(SALGADINHO|SALAME|SALMAO|AGUA E SAL)\b", desc_norm)
        eh_cesta_geral = re.search(r"\b(ARROZ|FEIJAO|MACARRAO|ESPAGUETE|PARAFUSO|PENNE|FARINHA DE TRIGO|FLOCAO DE MILHO|FLOCAO|FUBA|BISCOITO AGUA E SAL|CREAM CRACKER|TILAPIA|PESCADO|PEIXE|ATUM|ACUCAR|CAFE|PAO FRANCES|LEITE UHT)\b", desc_norm) and not re.search(r"\b(RACAO|ENLATADO|EM OLEO|CONSERVA|INSTANTANEO|MIOJO|RECHEADO|RECHEADA)\b", desc_norm)

        if eh_oleo_cesta or eh_sal_cesta or eh_cesta_geral:
            candidatos_normativos.append({
                "prioridade": 3,
                "tratamento": "REDUCAO_BASE",
                "aliq_nominal": 18.0,
                "red_base": 61.11,
                "carga_efetiva": 7.0,
                "cest": "",
                "cfop": "5102",
                "cbenef": "SP020030",
                "fonte": "RICMS_SP_AN2_ART003",
                "regra_txt": "Art. 3º, IV Anexo II RICMS/SP (Cesta Básica: Óleos Vegetais exceto Oliva, Sal, Pescados Frescos -> 7%)",
                "alerta": "",
            })
        elif re.search(r"\b(CREME DENTAL|PASTA DE DENTE|ESCOVA DENTAL|ESCOVA DE DENTE)\b", desc_norm):
            candidatos_normativos.append({
                "prioridade": 3,
                "tratamento": "REDUCAO_BASE",
                "aliq_nominal": 18.0,
                "red_base": 33.33,
                "carga_efetiva": 12.0,
                "cest": "",
                "cfop": "5102",
                "cbenef": "SP020340",
                "fonte": "RICMS_SP_AN2_ART034",
                "regra_txt": "Art. 34 Anexo II RICMS/SP (Dentifrícios -> Carga Efetiva 12%)",
                "alerta": "",
            })
        elif re.search(r"\b(SUCO DE LARANJA|SUCO LARANJA)\b", desc_norm):
            candidatos_normativos.append({
                "prioridade": 3,
                "tratamento": "REDUCAO_BASE",
                "aliq_nominal": 18.0,
                "red_base": 33.33,
                "carga_efetiva": 12.0,
                "cest": "",
                "cfop": "5102",
                "cbenef": "SP020390",
                "fonte": "RICMS_SP_AN2_ART039",
                "regra_txt": "Art. 39 Anexo II / Art. 54 RICMS/SP (Suco de Laranja -> Carga 12%)",
                "alerta": "",
            })

    # 3C. Alíquotas Nominais (Arts. 52 a 56-C RICMS/SP)
    eh_bebida_art55 = (
        (ncm_final.startswith(("2204", "2205", "2208")) and not ncm_final.startswith(("22084002", "22084003")))
        or re.search(r"\b(VINHO|WHISKY|VODKA|DESTILADO)\b", desc_norm)
    )
    eh_condicionador_25 = (
        (ncm_final.startswith("330590") or re.search(r"\bCONDICIONADOR\b", desc_norm))
        and not re.search(r"\b(KIT|SHAMPOO|XAMPU)\b", desc_norm)
    )

    if not eh_interna:
        candidatos_normativos.append({
            "prioridade": 4, "tratamento": "TRIBUTADO_INTEGRAL", "aliq_nominal": 12.0, "red_base": 0.0,
            "carga_efetiva": 12.0, "cest": "", "cfop": "6102", "cbenef": "", "fonte": "RICMS_SP_ARTS_52_56",
            "regra_txt": "Alíquota Interestadual 12%", "alerta": ""
        })
    elif eh_bebida_art55 or eh_condicionador_25 or ncm_final.startswith(("3303", "3304", "2402")) or re.search(r"\b(PERFUME|COSMETICO|CIGARRO)\b", desc_norm):
        candidatos_normativos.append({
            "prioridade": 4, "tratamento": "TRIBUTADO_INTEGRAL", "aliq_nominal": 25.0, "red_base": 0.0,
            "carga_efetiva": 25.0, "cest": "", "cfop": "5102", "cbenef": "", "fonte": "RICMS_SP_ARTS_52_56",
            "regra_txt": "Art. 55, II RICMS/SP (Alíquota Seletiva 25% — Vinhos 2204/Destilados/Condicionador)", "alerta": ""
        })
    else:
        candidatos_normativos.append({
            "prioridade": 4, "tratamento": "TRIBUTADO_INTEGRAL", "aliq_nominal": 18.0, "red_base": 0.0,
            "carga_efetiva": 18.0, "cest": "", "cfop": "5102", "cbenef": "", "fonte": "RICMS_SP_ARTS_52_56",
            "regra_txt": "Art. 52, I RICMS/SP (Alíquota Interna Padrão 18%)", "alerta": ""
        })

    # 4. Resolução de Sobreposição
    if tratamento == "TRIBUTADO_INTEGRAL" and candidatos_normativos:
        candidatos_normativos.sort(key=lambda x: x["prioridade"])
        vencedor = candidatos_normativos[0]
        tratamento = vencedor["tratamento"]
        aliq_nominal = vencedor["aliq_nominal"]
        red_base_pct = vencedor["red_base"]
        carga_efetiva = vencedor["carga_efetiva"]
        cest_final = vencedor["cest"]
        cfop_final = vencedor["cfop"]
        cbenef_final = vencedor["cbenef"]
        fontes_usadas.append(vencedor["fonte"])
        regras_testadas.append(f"APROVADA: {vencedor['regra_txt']}")
        if vencedor["alerta"]:
            alertas.append(vencedor["alerta"])

        if len(candidatos_normativos) > 1:
            perdedores = " | ".join(c["regra_txt"] for c in candidatos_normativos[1:])
            regras_testadas.append(f"SOBREPOSIÇÃO RESOLVIDA: Prevaleceu sobre [{perdedores}]")

    # 5. Validador Final cBenef & CRT
    cst_icms, csosn_icms = derivar_cst_csosn(crt, tratamento)
    if cbenef_final:
        cb_row = conn.execute("SELECT * FROM cbenef_sp WHERE cbenef = ? AND status = 'vigente'", (cbenef_final,)).fetchone()
        if not cb_row:
            erros_validador.append({"codigo": "CBENEF_NAO_CONFIRMADO", "mensagem": f"cBenef '{cbenef_final}' não localizado na tabela vigente.", "campo": "cbenef"})
        else:
            cod_crt_ativo = csosn_icms if crt in (1, 4) else cst_icms
            if cod_crt_ativo not in cb_row["cst_compativel"].split(","):
                alertas.append(f"cBenef {cbenef_final} exige revisão para CRT {crt} ({cod_crt_ativo}).")

    conn.close()

    if erros_validador:
        status_sugestao = "REVISAO_MANUAL"
        confianca_geral = 0.35
    elif alertas:
        status_sugestao = "CONCLUIDA_COM_ALERTAS"
        confianca_geral = 0.80
    else:
        status_sugestao = "CONCLUIDA"
        confianca_geral = 0.95

    return {
        "descricao_original": desc_orig,
        "descricao_normalizada": desc_norm,
        "atributos": atributos,
        "ncm": res_ncm,
        "origem": res_origem,
        "icms": {
            "tratamento": tratamento,
            "cst": cst_icms,
            "csosn": csosn_icms,
            "cfop": cfop_final,
            "cest": cest_final,
            "aliquota_nominal": aliq_nominal,
            "reducao_base_pct": red_base_pct,
            "carga_efetiva": carga_efetiva,
            "cbenef": cbenef_final,
        },
        "pis_cofins": {
            "cst_pis": cst_pis,
            "cst_cofins": cst_cof,
        },
        "status": status_sugestao,
        "confianca": confianca_geral,
        "regras_testadas": regras_testadas,
        "fontes_utilizadas": list(dict.fromkeys(fontes_usadas)),
        "erros_validador": erros_validador,
        "alertas": alertas,
    }
