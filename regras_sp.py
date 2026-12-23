# Catálogo Oficial de Regras Fiscais SP (RICMS/SP + Portaria CAT 68/2019 + Portaria SRE 70/2025)

TABELA_CBENEF_SRE_70_2025 = {
    "SP010360": "Art. 36 Anexo I - Isenção FLV em Geral (Frutas, Legumes e Verduras frescos)",
    "SP011350": "Art. 135 Anexo I - Isenção FLV Minimamente Processados (descascados/cortados)",
    "SP011400": "Art. 140 Anexo I - Isenção Maçã e Pera frescas",
    "SP011680": "Art. 168 Anexo I - Isenção Arroz (Saída Interna SP)",
    "SP011690": "Art. 169 Anexo I - Isenção Feijão (Saída Interna SP)",
    "SP020030": "Art. 3º Anexo II - Redução Base de Cálculo Cesta Básica e Farinha de Trigo (Carga 7%)",
    "SP020390": "Art. 39 Anexo II - Redução Base de Cálculo Produtos Alimentícios Indústria/Atacado (Carga 12%)",
    "SP020626": "Decreto 62.647/2017 - Regime Especial Carnes (Carga 4,5%)",
    "SP020710": "Art. 71 / Anexo III - Crédito Outorgado RICMS/SP",
}

# Ordem de prioridade: regras mais específicas devem ficar no topo!

MATRIZ_REGRAS_SP = [
    # 1. Ração e Petiscos Pet (sempre 18% - vem no topo para "Salmão", "Carne" ou "Biscoito" não desviarem)
    (
        "ART_52_RACAO_PET_18",
        "RACAO,PETISCO CAO,PETISCO GATO,BISCOITO CANINO,BIFINHO,ALIMENTO CAO,ALIMENTO GATO,WHISKAS,PEDIGREE,DOGCHOW,CAT CHOW",
        "",
        "23091000", "", "000", "102", 18.0, "5102", "", "01", "01",
        "Art. 52, I, RICMS/SP (Ração e Petiscos Pet excluídos da ST em SP - Tributação Integral 18%)."
    ),
    # 2. Bebida Láctea (sempre 18% - antes de "Toddynho", "Morango" ou "Chocolate")
    (
        "ART_52_BEBIDA_LACTEA_18",
        "BEBIDA LACTEA,TODDYNHO,NESCAU PRONTO",
        "",
        "04039000", "", "000", "102", 18.0, "5102", "", "01", "01",
        "Art. 52, I, RICMS/SP (Bebida Láctea - Tributação Integral 18% na saída interna)."
    ),
    # 3. Processados/Congelados/Conservas que perdem isenção do Anexo I -> 18%
    (
        "ART_52_PROCESSADOS_CONSERVAS_18",
        "BATATA PALITO,BATATA CONGELADA,BATATA PRE FRITA,BATATA CHIPS,BATATA PALHA,MANDIOCA CONGELADA,DESCASCADA CONGELADA,POLPA DE FRUTA,POLPA CONGELADA,UVA PASSA,FRUTA SECA,CASTANHA,CASTANHA DE CAJU,AMENDOIM TORRADO,OVOS DE CODORNA EM CONSERVA,OVO EM CONSERVA,CONSERVA",
        "SARDINHA,ATUM",
        "20041000", "", "000", "102", 18.0, "5102", "", "01", "01",
        "Art. 52, I, RICMS/SP (Produto congelado, seco, torrado ou em conserva não é in natura - Tributação Integral 18%)."
    ),
    # 4. Artigo 140 do Anexo I (Maçã e Pera frescas)
    (
        "ART_140_ANEXO_I_MACA_PERA",
        "MACA,MACA FUJI,MACA GALA,MACA ARGENTINA,PERA,PERA WILLIAMS",
        "SUCO,DOCE,DESIDRATADA,COMPOTA,TORTA,VINAGRE,MACARRAO,CONGELADA",
        "08081000", "", "040", "400", 0.0, "5102", "SP011400", "06", "06",
        "Art. 140 Anexo I RICMS/SP (Isenção Maçã e Pera frescas) | cBenef SP011400 | PIS/COFINS Zero."
    ),
    # 5. Artigo 135 do Anexo I (FLV Minimamente Processados - apenas frescos/resfriados, SEM congelar)
    (
        "ART_135_ANEXO_I_FLV_PROCESSADO",
        "MANDIOCA DESCASCADA,ALFACE LAVADA,ALFACE PICADA,SALADA PRONTA,ABOBORA CORTADA,COUVE PICADA,CENOURA RALADA,HIGIENIZADO",
        "COZIDO,TEMPERADO,CONGELADO,CONGELADA,PALITO,PRE FRITA",
        "07108000", "", "040", "400", 0.0, "5102", "SP011350", "06", "06",
        "Art. 135 Anexo I RICMS/SP (Isenção FLV minimamente processado sem cozimento/congelamento) | cBenef SP011350."
    ),
    # 6. Artigo 36 do Anexo I (FLV em Geral e Ovos in natura -> Isenção)
    (
        "ART_36_ANEXO_I_FLV_E_OVOS",
        "BANANA,LARANJA,TOMATE,ALFACE,BATATA,CEBOLA,MAMAO,UVA,MELANCIA,LIMAO,CENOURA,MORANGO,ABACAXI,MANGA,GOIABA,PEPINO,ABOBRINHA,BROCOLIS,COUVE,OVO,OVOS,OVOS BRANCOS,OVOS VERMELHOS",
        "POLPA,SUCO,CONGELADO,CONGELADA,FRITA,PALITO,PALHA,DOCE,MOLHO,EXTRATO,MACARRAO,ESPAGUETE,PASSA,CONSERVA,CODORNA",
        "08039000", "", "040", "400", 0.0, "5102", "SP010360", "06", "06",
        "Art. 36 Anexo I RICMS/SP (Isenção FLV em geral e Ovos in natura) | cBenef SP010360 | PIS/COFINS Zero."
    ),
    # 7. Isenção Arroz, Feijão e Farinha de Mandioca (Anexo I RICMS/SP)
    (
        "ART_168_ANEXO_I_ARROZ_ISENTO",
        "ARROZ",
        "DOCE,INTEGRAL TEMPERADO,PRONTO,RISOTO",
        "10063021", "", "040", "400", 0.0, "5102", "SP011680", "06", "06",
        "Art. 168 Anexo I RICMS/SP (Isenção de ICMS para Arroz na saída interna) | cBenef SP011680 | PIS/COFINS Zero."
    ),
    (
        "ART_169_ANEXO_I_FEIJAO_ISENTO",
        "FEIJAO",
        "FEIJOADA PRONTA,TEMPERADO,ENLATADO",
        "07133319", "", "040", "400", 0.0, "5102", "SP011690", "06", "06",
        "Art. 169 Anexo I RICMS/SP (Isenção de ICMS para Feijão na saída interna) | cBenef SP011690 | PIS/COFINS Zero."
    ),
    (
        "ANEXO_I_FARINHA_MANDIOCA_ISENTO",
        "FARINHA DE MANDIOCA,FARINHA MANDIOCA",
        "TEMPERADA,FAROFA PRONTA",
        "11062000", "", "040", "400", 0.0, "5102", "SP010030", "06", "06",
        "Anexo I RICMS/SP (Isenção de ICMS para Farinha de Mandioca na saída interna) | cBenef SP010030 | PIS/COFINS Zero."
    ),

    # 8. Portaria CAT 68/2019 (Pescados Enlatados/Conserva: Sardinha em Óleo, Atum -> ST 060)
    (
        "PORT_CAT68_ST_PESCADOS_ENLATADOS",
        "SARDINHA EM OLEO,SARDINHA COM MOLHO,ATUM RALADO,ATUM SOLIDO,ATUM EM OLEO",
        "",
        "16041310", "1708000", "060", "500", 0.0, "5405", "", "01", "01",
        "Portaria CAT 68/2019 SP (ST Pescados em Conserva/Enlatados - CST 060 | Entrada 1403 / Saída 5405)."
    ),
    # 9. Artigo 3º Anexo II (Cesta Básica, Biscoito Água e Sal/Cream Cracker, Flocão de Milho, Macarrão, Farinha de Trigo e Pescados Frescos -> Carga 7%)
    (
        "ART_3_ANEXO_II_CARGA_7_GERAL",
        "BISCOITO AGUA E SAL,AGUA E SAL,CREAM CRACKER,BISCOITO CREAM CRACKER,FLOCAO DE MILHO,FLOCAO,FUBA,FARINHA DE MILHO,MACARRAO,ESPAGUETE,PARAFUSO,PENNE,MASSA ALIMENTICIA,FARINHA DE TRIGO,FARINHA TRIGO,TILAPIA,FILE DE TILAPIA,PESCADO,PEIXE,SALMAO,MERLUZA,SARDINHA,ACUCAR CRISTAL,ACUCAR REFINADO,CAFE TORRADO,CAFE MOIDO,OLEO DE SOJA,PAO FRANCES,LEITE UHT,LEITE LONGA VIDA,SAL REFINADO",
        "INSTANTANEO,MIOJO,TEMPERADO,RECHEADO,RECHEADA,WAFER,ACHOCOLATADO,ENLATADO,EM OLEO,BOLO,MISTURA,RACAO,CANINO",
        "19053100", "", "020", "102", 7.0, "5102", "SP020030", "06", "06",
        "Art. 3º Anexo II RICMS/SP (Cesta Básica, Biscoito Água e Sal/Cream Cracker, Flocão de Milho, Macarrão, Farinha de Trigo e Pescados - Carga 7%) | cBenef SP020030."
    ),

    # 10. Portaria CAT 68/2019 (Laticínios ST: Creme de Leite, Manteiga, Requeijão, Margarina, Iogurte -> ST 060)
    (
        "PORT_CAT68_ST_LATICINIOS",
        "CREME DE LEITE,MANTEIGA,REQUEIJAO,MARGARINA,IOGURTE",
        "",
        "04014029", "1702100", "060", "500", 0.0, "5405", "", "01", "01",
        "Portaria CAT 68/2019 SP (ST Laticínios: Creme de Leite, Manteiga, Requeijão, Margarina e Iogurte - CST 060)."
    ),
    # 11. Portaria CAT 68/2019 (Chocolates em Tablete/Barra e Achocolatado em Pó -> ST 060)
    (
        "PORT_CAT68_ST_CHOCOLATES_ACHOCOLATADO",
        "CHOCOLATE,TABLETE,BARRA DE CHOCOLATE,BOMBOM,LACTA,GAROTO,NESTLE,ACHOCOLATADO EM PO,CHOCOLATE EM PO,TODDY,NESCAU",
        "BEBIDA LACTEA,PRONTO PARA BEBER,LIQUIDO,BISCOITO,BOLACHA,WAFER,IOGURTE,SORVETE",
        "18063210", "1700300", "060", "500", 0.0, "5405", "", "01", "01",
        "Portaria CAT 68/2019 SP (ST Chocolates em Tablete/Barra e Achocolatado em Pó - CEST 17.003.00 | CST 060)."
    ),
    # 12. Portaria CAT 68/2019 (Pão de Forma Industrializado, Bolachas Recheadas e Biscoitos Especiais -> ST 060)
    (
        "PORT_CAT68_ST_PANIFICADOS_BISCOITOS",
        "PAO DE FORMA,PAO INTEGRAL,BISNAGUINHA,PAO DE HAMBURGUER,PAO DE HOT DOG,BOLACHA RECHEADA,BISCOITO RECHEADO,WAFER,BISCOITO MAISENA,ROSQUINHA,PANETONE,MACARRAO INSTANTANEO,MIOJO",
        "FABRICACAO PROPRIA,ARTESANAL,PAO FRANCES,CANINO,AGUA E SAL,CREAM CRACKER",
        "19059010", "1706200", "060", "500", 0.0, "5405", "", "01", "01",
        "Portaria CAT 68/2019 SP (ST Pão de Forma Industrializado e Bolachas/Biscoitos Recheados - CST 060)."
    ),

    # 13. Portaria CAT 68/2019 (Molhos, Maionese, Ketchup, Mostarda -> ST 060)
    (
        "PORT_CAT68_ST_MOLHOS_CONDIMENTOS",
        "MOLHO DE TOMATE,EXTRATO DE TOMATE,POLPA DE TOMATE,MAIONESE,KETCHUP,CATCHUP,MOSTARDA,MOLHO SHOYU,MOLHO INGLES,MOLHO PIMENTA,MOLHO BARBECUE",
        "",
        "21032010", "1703100", "060", "500", 0.0, "5405", "", "01", "01",
        "Portaria CAT 68/2019 SP (ST Molhos/Maionese/Ketchup - CEST 17.031.00 | CST 060)."
    ),
    # 14. Portaria CAT 68/2019 (Embutidos, Enchidos e Empanados/Nuggets -> ST 060)
    (
        "PORT_CAT68_ST_EMBUTIDOS_EMPANADOS",
        "LINGUICA,SALSICHA,MORTADELA,SALAME,PAIO,PRESUNTO,NUGGETS,EMPANADO DE FRANGO,STEAK DE FRANGO,HAMBURGUER INDUSTRIALIZADO",
        "",
        "16010000", "1708300", "060", "500", 0.0, "5405", "", "01", "01",
        "Portaria CAT 68/2019 SP (ST Embutidos, Enchidos e Empanados/Nuggets - CST 060 | Entrada 1403 / Saída 5405)."
    ),
    # 15. Decreto 62.647/2017 (Carnes Frescas/Resfriadas/Congeladas/Temperadas/Miúdos/Carne Seca Cap. 02 - Carga 4,5%)
    (
        "DEC_62647_CARNES_SP",
        "CARNE,CARNE SECA,JERKED BEEF,PICANHA,ALCATRA,CONTRA FILE,ACEM,PATINHO,COSTELA,LOMBO,FRANGO,PEITO DE FRANGO,COXA,SOBRECOXA,CORACAO DE FRANGO,CORACAO,BISTECA,MAMINHA,FRALDINHA",
        "LINGUICA,SALSICHA,MORTADELA,SALAME,NUGGETS,EMPANADO,ENLATADA,RACAO,MOLHO,TEMPERO,CALDO,SOPA",
        "02013000", "", "020", "102", 4.5, "5102", "SP020626", "06", "06",
        "Decreto 62.647/2017 SP (Regime Especial Carnes e Miúdos Cap. 02, inclusive temperados e carne seca - Saída 4,5%) | cBenef SP020626."
    ),
    # 16. Artigo 34 Anexo II / Art. 54 RICMS/SP (Dentifrícios: Creme Dental, Pasta de Dente, Escova Dental -> 12%)
    (
        "ART_34_DENTIFRICIOS_12",
        "CREME DENTAL,PASTA DE DENTE,PASTA DENTAL,ESCOVA DENTAL,ESCOVA DE DENTE,FIO DENTAL",
        "",
        "33061000", "2002300", "020", "102", 12.0, "5102", "SP020340", "01", "01",
        "Art. 34 Anexo II / Art. 54 RICMS/SP (Dentifrícios e Escovas Dentais - Carga efetiva de 12% na saída interna)."
    ),
    # 17. Artigo 39 do Anexo II (Suco de Laranja -> Carga 12%)
    (
        "ART_39_SUCO_LARANJA_12",
        "SUCO DE LARANJA,SUCO LARANJA",
        "PO,XAROPE",
        "20091200", "", "020", "102", 12.0, "5102", "SP020390", "01", "01",
        "Art. 39 Anexo II RICMS/SP (Suco de Laranja - Carga efetiva de 12% na saída interna) | cBenef SP020390."
    ),
    # 18. Portaria CAT 68/2019 (Substituição Tributária - Bebidas, EXCETO Água Mineral)
    (
        "PORT_CAT68_ST_BEBIDAS",
        "REFRIGERANTE,COCA COLA,GUARANA,FANTA,CERVEJA,ENERGETICO",
        "AGUA MINERAL,PO,XAROPE",
        "22021000", "0300700", "060", "500", 0.0, "5405", "", "04", "04",
        "Portaria CAT 68/2019 SP (ST Bebidas - CEST 03.007.00 | Entrada CFOP 1403 / Saída 5405) | PIS/COFINS Monofásico."
    ),
    # 19. Artigo 52, I RICMS/SP (Itens Tributados Integralmente a 18% em SP)
    (
        "ART_52_TRIBUTADO_INTEGRAL_18",
        "QUEIJO,MUSSARELA,QUEIJO PRATO,PARMESAO,PROVOLONE,AGUA MINERAL,SUCO,NECTAR,SALGADINHO,DORITOS,FANDANGOS,CEBOLITOS,CHEETOS,RUFFLES,DETERGENTE,AGUA SANITARIA,AMACIANTE,SABAO EM PO,DESINFETANTE,ESPONJA ACO,LIMPADOR MULTIUSO,ALVEJANTE,LUVA DE LATEX,LUVA LIMPEZA,BOBINA,SACOLA PLASTICA,CAIXA PAPELAO,FILME STRETCH,ETIQUETA ADESIVA,BANDEJA ISOPOR,COPO DESCARTAVEL",
        "SUCO DE LARANJA,SUCO LARANJA,PAO DE QUEIJO",
        "04061010", "", "000", "102", 18.0, "5102", "", "01", "01",
        "Art. 52, I, RICMS/SP (Tributação Integral 18% na saída interna em SP - sem ST)."
    ),
    # 20. Artigo 55 RICMS/SP (Alíquota Seletiva 25% - Supérfluos / Destilados / Cosméticos)
    (
        "ART_55_RICMS_ALIQ_25",
        "WHISKY,VODKA,CACHACA,DESTILADO,PERFUME,EAU DE TOILETTE,COSMETICO,MAQUIAGEM,CIGARRO",
        "",
        "22083020", "0200100", "060", "500", 25.0, "5405", "", "04", "04",
        "Art. 55 RICMS/SP (Alíquota Seletiva 25% Supérfluos/Destilados/Cosméticos) + Portaria CAT 68/2019."
    ),
]


import re
import unicodedata

def _normalizar_texto(txt):
    s = unicodedata.normalize("NFKD", str(txt or "")).encode("ASCII", "ignore").decode("ASCII")
    s = re.sub(r"[^A-Z0-9\s]", " ", s.upper())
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

def _contem_termo(termo_norm, lista_palavras):
    for p in lista_palavras:
        padrao = r"\b" + re.escape(p) + r"\b"
        if re.search(padrao, termo_norm):
            return True
    return False

def classificar_produto_por_descricao(descricao, ncm_atual, regime_tributario, conn):
    termo_norm = _normalizar_texto(descricao)
    eh_simples = (regime_tributario == "Simples Nacional")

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

    regras = conn.execute("SELECT * FROM regras_fiscais_sp ORDER BY id ASC").fetchall()
    for r in regras:
        palavras = [p.strip() for p in r["palavras_chave"].split(",") if p.strip()]
        excecoes = [e.strip() for e in (r["excecoes_palavras"] or "").split(",") if e.strip()]

        if _contem_termo(termo_norm, palavras) and not _contem_termo(termo_norm, excecoes):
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
