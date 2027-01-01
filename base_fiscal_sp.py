import os
import sys
import hashlib
import sqlite3
import pandas as pd

def _pasta_base():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

CAMINHO_BASE_FISCAL = os.path.join(_pasta_base(), "base_fiscal_sp.db")

def conectar_base_fiscal():
    conn = sqlite3.connect(CAMINHO_BASE_FISCAL, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn

def _hash(txt):
    return hashlib.sha256((txt or "").encode("utf-8")).hexdigest()[:16]

def inicializar_base_fiscal_sp():
    conn = conectar_base_fiscal()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS tabelas_oficiais_versoes (
        tabela TEXT PRIMARY KEY,
        versao TEXT NOT NULL,
        data_atualizacao TEXT NOT NULL,
        observacao TEXT
    );

    CREATE TABLE IF NOT EXISTS ncm_tipi (
        ncm TEXT PRIMARY KEY,
        capitulo TEXT NOT NULL,
        descricao_oficial TEXT NOT NULL,
        palavras_chave TEXT DEFAULT '',
        aliq_ipi REAL DEFAULT 0.0,
        vigencia_inicio TEXT DEFAULT '2022-01-01',
        vigencia_fim TEXT DEFAULT NULL,
        status TEXT DEFAULT 'vigente'
    );

    CREATE TABLE IF NOT EXISTS cest_cat68 (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cest TEXT NOT NULL,
        anexo TEXT NOT NULL,
        item_anexo TEXT NOT NULL,
        ncm_prefixo TEXT NOT NULL,
        descricao_legal TEXT NOT NULL,
        mva_original REAL DEFAULT 0.0,
        vigencia_inicio TEXT DEFAULT '2020-01-01',
        vigencia_fim TEXT DEFAULT NULL,
        norma_alteradora TEXT DEFAULT 'Portaria CAT 68/2019',
        status TEXT DEFAULT 'vigente',
        alerta_transicao TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS cbenef_sp (
        cbenef TEXT PRIMARY KEY,
        cst_compativel TEXT NOT NULL,
        norma_artigo TEXT NOT NULL,
        descricao_oficial TEXT NOT NULL,
        vigencia_inicio TEXT DEFAULT '2025-01-01',
        vigencia_fim TEXT DEFAULT NULL,
        status TEXT DEFAULT 'vigente'
    );

    CREATE TABLE IF NOT EXISTS fontes_legais (
        id TEXT PRIMARY KEY,
        tributo TEXT NOT NULL,
        uf TEXT NOT NULL,
        norma TEXT NOT NULL,
        artigo TEXT NOT NULL,
        tema TEXT NOT NULL,
        texto_oficial TEXT NOT NULL,
        resumo_operacional TEXT NOT NULL,
        fonte_url TEXT DEFAULT '',
        vigencia_inicio TEXT DEFAULT '2020-01-01',
        vigencia_fim TEXT DEFAULT NULL,
        status TEXT DEFAULT 'vigente',
        hash_texto TEXT NOT NULL,
        condicoes_json TEXT DEFAULT '{}',
        excecoes_texto TEXT DEFAULT '',
        cbenef_padrao TEXT DEFAULT ''
    );

    CREATE VIRTUAL TABLE IF NOT EXISTS fts_fontes_legais USING fts5(
        id UNINDEXED,
        norma,
        artigo,
        tema,
        texto_oficial,
        resumo_operacional
    );

    CREATE TABLE IF NOT EXISTS casos_teste_fiscais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo_caso TEXT UNIQUE NOT NULL,
        categoria TEXT NOT NULL,
        descricao_produto TEXT NOT NULL,
        ncm_cadastrado TEXT DEFAULT '',
        gtin TEXT DEFAULT '',
        marca TEXT DEFAULT '',
        crt INTEGER DEFAULT 3,
        regime_carnes TEXT DEFAULT 'NAO_OPTANTE',
        premissa_origem TEXT DEFAULT 'REVISAO_MANUAL',
        operacao TEXT DEFAULT 'VENDA_INTERNA',
        destinatario TEXT DEFAULT 'CONSUMIDOR_FINAL',
        finalidade TEXT DEFAULT 'REVENDA',
        data_base TEXT DEFAULT '2026-12-30',
        ncm_esperado TEXT DEFAULT '',
        origem_esperada TEXT DEFAULT '',
        cst_csosn_esperado TEXT DEFAULT '',
        carga_efetiva_esperada REAL DEFAULT NULL,
        cbenef_esperado TEXT DEFAULT '',
        deve_abster INTEGER DEFAULT 0,
        deve_alertar_vigencia INTEGER DEFAULT 0,
        observacao_gabarito TEXT DEFAULT ''
    );
    """)

    # Popula apenas se estiver vazio
    if cur.execute("SELECT COUNT(*) FROM fontes_legais").fetchone()[0] == 0:
        _popular_tabelas_iniciais(cur)

    conn.commit()
    conn.close()

def _popular_tabelas_iniciais(cur):
    versoes = [
        ("TIPI_NCM", "2026.12", "2026-12-30", "Tabela TIPI vigente com capítulos essenciais"),
        ("CAT68_CEST_SP", "2026.12-SRE54", "2026-12-30", "Portaria CAT 68/2019 com revogação Anexo XVI em 01/04/2027 (Port. SRE 54/2026)"),
        ("CBENEF_SP", "SRE-70-2025", "2026-12-30", "Tabela cBenef SP vigente conforme Portaria SRE 70/2025"),
        ("RICMS_SP", "2026.12", "2026-12-30", "RICMS/SP consolidado + Dec. 62.647/2017"),
    ]
    cur.executemany("INSERT OR REPLACE INTO tabelas_oficiais_versoes VALUES (?, ?, ?, ?)", versoes)

    # 1. Tabela cBenef SP (Portaria SRE 70/2025)
    cbenefs = [
        ("SP010360", "040,400", "Art. 36 Anexo I RICMS/SP", "Isenção Hortifrutigranjeiros e Ovos in natura", "2025-01-01", None, "vigente"),
        ("SP011350", "040,400", "Art. 135 Anexo I RICMS/SP", "Isenção FLV minimamente processados sem cozimento", "2025-01-01", None, "vigente"),
        ("SP011400", "040,400", "Art. 140 Anexo I RICMS/SP", "Isenção Maçã e Pera frescas", "2025-01-01", None, "vigente"),
        ("SP011680", "040,400", "Art. 168 Anexo I RICMS/SP", "Isenção Arroz na saída interna SP", "2025-01-01", None, "vigente"),
        ("SP011690", "040,400", "Art. 169 Anexo I RICMS/SP", "Isenção Feijão na saída interna SP", "2025-01-01", None, "vigente"),
        ("SP010030", "040,400", "Anexo I RICMS/SP", "Isenção Farinha de Mandioca na saída interna SP", "2025-01-01", None, "vigente"),
        ("SP020030", "020,102", "Art. 3º Anexo II RICMS/SP", "Redução Base Cálculo Cesta Básica (Carga 7%)", "2025-01-01", None, "vigente"),
        ("SP020340", "020,102", "Art. 34 Anexo II RICMS/SP", "Redução Base Cálculo Dentifrícios/Higiene Bucal (Carga 12%)", "2025-01-01", None, "vigente"),
        ("SP020390", "020,102", "Art. 39 Anexo II RICMS/SP", "Redução Base Cálculo Alimentos Indústria/Atacado (Carga 12%)", "2025-01-01", None, "vigente"),
        ("SP020740", "020,102", "Art. 74 Anexo II RICMS/SP", "Redução Base Cálculo Carnes/Miúdos (Regime Normal)", "2025-01-01", None, "vigente"),
        ("SP040200", "090,900", "Decreto 62.647/2017", "Regime Especial Carnes (Carga 4,5% - CST 090)", "2025-01-01", None, "vigente"),
    ]
    cur.executemany("INSERT OR REPLACE INTO cbenef_sp VALUES (?, ?, ?, ?, ?, ?, ?)", cbenefs)

    # 2. Tabela NCM / TIPI (Revisada e ordenada por código NCM)
    ncms = [
        ("02013000", "02", "Carnes de animais da espécie bovina, frescas ou refrigeradas, desossadas", "CARNE BOVINA,PICANHA,ALCATRA,CONTRA FILE,PATINHO,ACEM,COSTELA,MAMINHA,FRALDINHA", 0.0),
        ("02032900", "02", "Outras carnes de animais da espécie suína, congeladas ou resfriadas", "CARNE SUINA,LOMBO,PERNIL,BISTECA", 0.0),
        ("02071400", "02", "Pedaços e miudezas comestíveis de galos/galinhas, congelados", "FRANGO,PEITO DE FRANGO,COXA,SOBRECOXA,CORACAO DE FRANGO", 0.0),
        ("02101200", "02", "Barrigas (entremeadas) de suínos e seus cortes, salgados ou defumados (bacon)", "BACON", 0.0),
        ("02102000", "02", "Carnes de animais da espécie bovina, salgadas ou em salmoura, secas ou defumadas", "CARNE SECA,JERKED BEEF,CHARQUE", 0.0),
        ("04012090", "04", "Leite UHT / longa vida, não concentrado, com teor de matérias gordas superior a 1% mas não superior a 6%", "LEITE UHT,LEITE LONGA VIDA,LEITE INTEGRAL,LEITE DESNATADO,LEITE SEMIDESNATADO", 0.0),
        ("04014029", "04", "Creme de leite com teor de matérias gordas superior a 6%", "CREME DE LEITE", 0.0),
        ("04031000", "04", "Iogurte", "IOGURTE", 0.0),
        ("04032000", "04", "Leite fermentado (Yakult / Chamyto)", "LEITE FERMENTADO,YAKULT,CHAMYTO", 0.0),
        ("04039000", "04", "Leitelho, leite e creme de leite coalhados, bebidas lácteas", "BEBIDA LACTEA,TODDYNHO,NESCAU PRONTO", 0.0),
        ("04051000", "04", "Manteiga", "MANTEIGA", 0.0),
        ("04061010", "04", "Queijo fresco (não curado), incluindo o queijo do soro de leite, e requeijão", "QUEIJO,MUSSARELA,REQUEIJAO", 0.0),
        ("04072100", "04", "Ovos frescos de galinhas da espécie Gallus domesticus", "OVO,OVOS,OVOS BRANCOS,OVOS VERMELHOS", 0.0),
        ("07019000", "07", "Outras batatas, frescas ou refrigeradas", "BATATA", 0.0),
        ("07108000", "07", "Outros produtos hortícolas, não cozidos ou cozidos em água/vapor, congelados ou minimamente processados", "MANDIOCA DESCASCADA,ALFACE LAVADA,SALADA PRONTA", 0.0),
        ("07133319", "07", "Feijão comum (Phaseolus vulgaris), preto ou de cores", "FEIJAO,FEIJAO CARIOCA,FEIJAO PRETO", 0.0),
        ("08039000", "08", "Outras bananas, frescas ou secas", "BANANA,LARANJA,TOMATE,MAMAO,MELANCIA,LIMAO,MORANGO,ABACAXI,MANGA", 0.0),
        ("08062000", "08", "Uvas secas (passas)", "UVA PASSA", 0.0),
        ("08081000", "08", "Maçãs frescas", "MACA,MACA FUJI,MACA GALA", 0.0),
        ("08083000", "08", "Peras frescas", "PERA,PERA WILLIAMS", 0.0),
        ("09012100", "09", "Café torrado, não descafeinado, em grão ou moído", "CAFE TORRADO,CAFE MOIDO,CAFE EM PO,CAFE", 0.0),
        ("10063021", "10", "Arroz semibranqueado ou branqueado, polido ou brunido", "ARROZ", 0.0),
        ("11010010", "11", "Farinha de trigo", "FARINHA DE TRIGO,FARINHA TRIGO", 0.0),
        ("11022000", "11", "Farinha de milho e flocão de milho", "FLOCAO DE MILHO,FUBA,FARINHA DE MILHO", 0.0),
        ("11062000", "11", "Farinhas, sêmolas e pós de sagu ou de raízes/tubérculos (mandioca)", "FARINHA DE MANDIOCA", 0.0),
        ("15079011", "15", "Óleo de soja refinado e outros óleos vegetais comestíveis", "OLEO DE SOJA,OLEO DE MILHO,OLEO DE GIRASSOL,OLEO DE CANOLA,OLEO VEGETAL", 0.0),
        ("15091000", "15", "Azeite de oliva virgem e refinado", "AZEITE DE OLIVA,AZEITE", 0.0),
        ("16010000", "16", "Enchidos e produtos semelhantes, de carne, miudezas ou sangue", "LINGUICA,SALSICHA,MORTADELA,SALAME,PAIO", 0.0),
        ("16023220", "16", "Outras preparações e conservas de galos ou de galinhas (empanados/nuggets)", "NUGGETS,EMPANADO DE FRANGO,STEAK DE FRANGO", 0.0),
        ("16024900", "16", "Outras preparações e conservas de suínos e aves (presunto, apresuntado, peito de peru, almôndega)", "PRESUNTO,APRESUNTADO,PEITO DE PERU,ALMONDEGA", 0.0),
        ("16025000", "16", "Outras preparações e conservas de carne da espécie bovina (hambúrguer bovino, kibe)", "HAMBURGUER,HAMBURGUER BOVINO,KIBE,QUIBE", 0.0),
        ("16041310", "16", "Sardinhas inteiras ou em pedaços, em conserva", "SARDINHA EM OLEO,SARDINHA COM MOLHO", 0.0),
        ("17019900", "17", "Outros açúcares de cana ou de beterraba, refinado ou cristal", "ACUCAR,ACUCAR REFINADO,ACUCAR CRISTAL", 0.0),
        ("18063210", "18", "Chocolates em tabletes, barras ou paus, não recheados", "CHOCOLATE,TABLETE,BARRA DE CHOCOLATE,LACTA,GAROTO,NESTLE", 0.0),
        ("18069000", "18", "Outros chocolates e preparações alimentícias contendo cacau (achocolatado em pó)", "ACHOCOLATADO EM PO,CHOCOLATE EM PO,TODDY,NESCAU", 0.0),
        ("19019020", "19", "Doce de leite e leite condensado", "LEITE CONDENSADO,DOCE DE LEITE", 0.0),
        ("19021100", "19", "Massas alimentícias não cozidas, nem recheadas, contendo ovos", "MACARRAO,ESPAGUETE,PARAFUSO,PENNE", 0.0),
        ("19053100", "19", "Bolachas e biscoitos adicionados de edulcorantes (doces/recheados/água e sal)", "BOLACHA RECHEADA,BISCOITO RECHEADO,WAFER,BISCOITO AGUA E SAL,CREAM CRACKER", 0.0),
        ("19059010", "19", "Pão de forma", "PAO DE FORMA,PAO INTEGRAL,BISNAGUINHA", 0.0),
        ("19059090", "19", "Outros produtos de padaria, pastelaria ou da indústria de bolachas e biscoitos", "PAO FRANCES,BOLO,SALGADINHO,DORITOS,FANDANGOS,CEBOLITOS", 0.0),
        ("20041000", "20", "Batatas preparadas ou conservadas, congeladas (batata palito)", "BATATA PALITO,BATATA CONGELADA,BATATA PRE FRITA", 0.0),
        ("20059900", "20", "Outros produtos hortícolas preparados ou conservados (conservas)", "MILHO VERDE EM CONSERVA,ERVILHA EM CONSERVA,AZEITONA,PALMITO,CONSERVA", 0.0),
        ("20091200", "20", "Suco de laranja não congelado, de valor Brix não superior a 20", "SUCO DE LARANJA", 0.0),
        ("20098990", "20", "Sucos de outras frutas (suco de uva, pêssego, manga, néctar)", "SUCO DE UVA,SUCO,NECTAR", 0.0),
        ("21032010", "21", "Ketchup e outros molhos de tomate", "MOLHO DE TOMATE,EXTRATO DE TOMATE,KETCHUP,MAIONESE", 0.0),
        ("21050010", "21", "Sorvetes e picolés de qualquer espécie", "SORVETE,PICOLE", 0.0),
        ("22011000", "22", "Águas minerais e águas gaseificadas, sem adição de açúcar", "AGUA MINERAL", 0.0),
        ("22021000", "22", "Águas, incluindo as águas minerais e as águas gaseificadas, adicionadas de açúcar (refrigerantes)", "REFRIGERANTE,COCA COLA,GUARANA,FANTA", 0.0),
        ("22030000", "22", "Cervejas de malte", "CERVEJA,CHOPE,BRAHMA,SKOL,HEINEKEN,ANTARCTICA,BUDWEISER", 0.0),
        ("22042100", "22", "Vinhos de uvas frescas", "VINHO,VINHO TINTO,VINHO BRANCO,VINHO SECO,VINHO SUAVE", 20.0),
        ("22060090", "22", "Outras bebidas fermentadas / misturas de bebidas (Skol Beats)", "SKOL BEATS,BEATS", 10.0),
        ("22083020", "22", "Uísques e bebidas destiladas", "WHISKY,VODKA,CACHACA,DESTILADO", 15.0),
        ("23091000", "23", "Alimentos para cães ou gatos, acondicionados para venda a retalho", "RACAO,WHISKAS,PEDIGREE,BISCOITO CANINO,BIFINHO", 0.0),
        ("25010020", "25", "Sal de mesa / sal refinado", "SAL REFINADO,SAL DE COZINHA,SAL MARINHO,SAL", 0.0),
        ("33051000", "33", "Xampus (Shampoo)", "SHAMPOO,XAMPU,KIT SHAMPOO", 7.0),
        ("33059000", "33", "Outras preparações capilares (Condicionador)", "CONDICIONADOR,CREME PARA PENTEAR", 22.0),
        ("33061000", "33", "Dentifrícios (creme dental / pasta de dente)", "CREME DENTAL,PASTA DE DENTE,PASTA DENTAL", 0.0),
        ("34022000", "34", "Preparações tensoativas e preparações para lavagem e limpeza", "DETERGENTE,AGUA SANITARIA,AMACIANTE,SABAO EM PO,DESINFETANTE", 0.0),
        ("40151900", "40", "Outras luvas de borracha vulcanizada não endurecida (luva limpeza)", "LUVA DE LATEX,LUVA LIMPEZA", 0.0),
        ("03034200", "03", "Atuns-amarelos (albacoras) frescos, refrigerados ou congelados", "ATUM,ATUM RALADO", 0.0),
        ("07032090", "07", "Alhos frescos ou refrigerados", "ALHO,ALHO ROXO", 0.0),
        ("07051100", "07", "Alface fresca ou refrigerada", "ALFACE,ALFACE CRESPA,ALFACE AMERICANA", 0.0),
        ("07122000", "07", "Cebolas frescas ou secas", "CEBOLA,CEBOLA NACIONAL", 0.0),
        ("08051000", "08", "Laranjas frescas ou secas", "LARANJA,LARANJA PERA,LARANJA LIMA", 0.0),
        ("21032010", "21", "Ketchup / Catchup e outros molhos de tomate", "MOLHO DE TOMATE,EXTRATO DE TOMATE,KETCHUP,CATCHUP,MAIONESE", 0.0),
        ("22071090", "22", "Álcool etílico não desnaturado (aguardente de cana / álcool gel)", "AGUARDENTE,AGUARDENTE DE CANA,ALCOOL GEL", 0.0),
        ("25081000", "25", "Bentonita / Areia sanitária para gatos", "AREIA SANITARIA", 0.0),
        ("33072010", "33", "Desodorantes corporais e antiperspirantes", "DESODORANTE,DESODORANTE AEROSOL", 12.0),
        ("34011190", "34", "Sabões e sabonetes de toucador em barra", "SABONETE,SABONETE EM BARRA", 7.0),
        ("34060000", "34", "Velas, pavios e artigos semelhantes", "VELA,VELA BRANCA", 0.0),
        ("36050000", "36", "Fósforos", "FOSFORO", 0.0),
        ("39232190", "39", "Sacos e sacolas de polímeros de etileno", "SACOLA PLASTICA,SACO DE LIXO", 10.0),
        ("44029000", "44", "Carvão vegetal", "CARVAO,CARVAO VEGETAL", 0.0),
        ("48181000", "48", "Papel higiênico", "PAPEL HIGIENICO", 0.0),
        ("85061010", "85", "Pilhas alcalinas", "PILHA,PILHA ALCALINA", 15.0),
        ("85395200", "85", "Lâmpadas de LED", "LAMPADA,LAMPADA LED", 0.0),
        ("96190000", "96", "Absorventes higiênicos e fraldas descartáveis", "ABSORVENTE,FRALDA,FRALDA DESCARTAVEL", 0.0),

    ]
    cur.executemany("INSERT OR REPLACE INTO ncm_tipi VALUES (?, ?, ?, ?, ?, '2022-01-01', NULL, 'vigente')", ncms)

    # 3. Portaria CAT 68/2019 (com controle de vigência futura Portaria SRE 54/2026 até 31/03/2027)
    cat68_items = [
        ("03.007.00", "Anexo IV", "7", "2202", "Refrigerantes, energéticos e isotônicos", 40.0, "2020-01-01", None, "Portaria CAT 68/2019", "vigente", ""),
        ("03.021.00", "Anexo IV", "21", "2203", "Cervejas e chopes", 45.0, "2020-01-01", None, "Portaria CAT 68/2019", "vigente", ""),
        ("02.001.00", "Anexo III", "1", "2208", "Bebidas destiladas (whisky, vodka, cachaça)", 50.0, "2020-01-01", None, "Portaria CAT 68/2019", "vigente", ""),
        ("17.003.00", "Anexo XVI", "3", "1806", "Chocolates em tabletes, barras, bombons e achocolatados em pó", 38.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.021.00", "Anexo XVI", "21", "0401", "Creme de leite, manteiga, requeijão, margarina e iogurte", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.022.00", "Anexo XVI", "22", "0405", "Manteiga e pastas lácteas", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.023.00", "Anexo XVI", "23", "0403", "Iogurtes e leites fermentados (exceto bebida láctea)", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.024.00", "Anexo XVI", "24", "1517", "Margarina e creme vegetal", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.031.00", "Anexo XVI", "31", "2103", "Molhos de tomate, maionese, ketchup, mostarda e condimentos", 38.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.049.00", "Anexo XVI", "49", "1902", "Massas alimentícias instantâneas (miojo) e cozidas/recheadas", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.053.00", "Anexo XVI", "53", "1905", "Bolachas e biscoitos recheados, wafers, maisena, rosquinhas e panetones", 38.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.062.00", "Anexo XVI", "62", "1905", "Pão de forma, bisnaguinha e pães industrializados", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.080.00", "Anexo XVI", "80", "1604", "Sardinhas, atuns e pescados em conserva/enlatados", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.083.00", "Anexo XVI", "83", "1601", "Embutidos, linguiças, salsichas, mortadelas, salames e presunto", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.084.00", "Anexo XVI", "84", "1602", "Empanados, nuggets, steaks e preparações de carnes/aves", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("23.001.00", "Anexo IX", "1", "2105", "Sorvetes e picolés de qualquer espécie", 45.0, "2020-01-01", None, "Portaria CAT 68/2019", "vigente", ""),
        ("11.001.00", "Anexo XIII", "1", "3402", "Produtos de limpeza (excluídos da ST em SP pelo Dec. 64.552/2019)", 0.0, "2010-01-01", "2019-12-31", "Decreto 64.552/2019", "revogada", "Excluído da ST em SP desde 01/01/2020."),
        ("17.030.00", "Anexo XVI", "30", "2005", "Produtos hortícolas em conserva (milho, ervilha, azeitona, palmito)", 38.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.031.00", "Anexo XVI", "31", "2103", "Molhos de tomate, maionese, ketchup, catchup, mostarda e condimentos", 38.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("17.084.00", "Anexo XVI", "84", "1602", "Presunto, apresuntado, peito de peru, almôndega, empanados e nuggets", 35.0, "2020-01-01", "2027-03-31", "Portaria SRE 54/2026", "vigente", "⚠️ Anexo XVI revogado a partir de 01/04/2027 pela Portaria SRE 54/2026."),
        ("21.001.00", "Anexo XVIII", "1", "8539", "Lâmpadas elétricas e eletrônicas (LED)", 40.0, "2020-01-01", None, "Portaria CAT 68/2019", "vigente", ""),
        ("21.002.00", "Anexo XVIII", "2", "8506", "Pilhas e baterias elétricas", 40.0, "2020-01-01", None, "Portaria CAT 68/2019", "vigente", ""),


    ]

    cur.executemany("""
    INSERT INTO cest_cat68 (cest, anexo, item_anexo, ncm_prefixo, descricao_legal, mva_original, vigencia_inicio, vigencia_fim, norma_alteradora, status, alerta_transicao)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, cat68_items)

    # 4. Fontes Legais Estruturadas + Índice FTS5
    fontes = [
        ("RICMS_SP_AN1_ART168", "ICMS", "SP", "RICMS/SP", "Art. 168 do Anexo I", "ISENCAO",
         "Saída interna de arroz em estado natural ou beneficiado. Isenção do ICMS na operação interna.",
         "Isenção de ICMS para Arroz na saída interna em SP (CST 040 / CSOSN 400 | cBenef SP011680).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP011680"),
        ("RICMS_SP_AN1_ART169", "ICMS", "SP", "RICMS/SP", "Art. 169 do Anexo I", "ISENCAO",
         "Saída interna de feijão em estado natural ou beneficiado. Isenção do ICMS na operação interna.",
         "Isenção de ICMS para Feijão na saída interna em SP (CST 040 / CSOSN 400 | cBenef SP011690).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP011690"),
        ("RICMS_SP_AN1_ART036", "ICMS", "SP", "RICMS/SP", "Art. 36 do Anexo I", "ISENCAO",
         "Operações com produtos hortifrutigranjeiros em estado natural e ovos, exceto quando destinados à industrialização.",
         "Isenção de ICMS para FLV em estado natural e Ovos in natura, exceto se destinados à industrialização (cBenef SP010360).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP010360"),
        ("RICMS_SP_AN1_ART135", "ICMS", "SP", "RICMS/SP", "Art. 135 do Anexo I", "ISENCAO",
         "Saída interna de produtos hortifrutigranjeiros minimamente processados (descascados, cortados, higienizados) sem cozimento ou congelamento.",
         "Isenção para FLV minimamente processado sem cozimento ou congelamento (cBenef SP011350).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP011350"),
        ("RICMS_SP_AN1_ART140", "ICMS", "SP", "RICMS/SP", "Art. 140 do Anexo I", "ISENCAO",
         "Operações com maçã e pera frescas. Isenção específica prioritária sobre o art. 36.",
         "Isenção específica para Maçã e Pera frescas (cBenef SP011400).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP011400"),
        ("DEC_62647_2017_CARNES", "ICMS", "SP", "Decreto 62.647/2017", "Arts. 1º e 2º-A", "REGIME_CARNES",
         "Regime especial de tributação para açougues (art. 1º) e supermercados/hipermercados (art. 2º-A, restrito a saídas internas a consumidor final). Carga de 4,5% com vedação de crédito na entrada.",
         "Regime Especial Carnes (4,5% | CST 090 | cBenef SP040200). No supermercado aplica-se APENAS a consumidor final interno.",
         "https://fazenda.sp.gov.br", "2017-07-01", "2026-12-31", "vigente", "SP040200"),
        ("RICMS_SP_AN2_ART074", "ICMS", "SP", "RICMS/SP", "Art. 74 do Anexo II", "REGIME_CARNES",
         "Redução de base de cálculo nas saídas internas de carne e demais produtos comestíveis frescos, resfriados, congelados, salgados, secos ou temperados resultantes do abate (regime normal sem opção pelo Dec. 62.647/17 ou saídas a não consumidor final).",
         "Regime Normal de Carnes (Art. 74 Anexo II - Redução de BC | cBenef SP020740).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP020740"),
        ("RICMS_SP_ART264_I", "ICMS", "SP", "RICMS/SP", "Art. 264, I", "ST_EXCECAO",
         "Salvo disposição em contrário, não se inclui na sujeição passiva por substituição, subordinando-se às normas comuns da legislação, a saída de mercadoria destinada a integração ou consumo em processo de industrialização.",
         "Inaplicabilidade da ST na saída destinada a processo de industrialização (Art. 264, I RICMS/SP) e na fabricação própria pelo estabelecimento.",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", ""),
        ("RICMS_SP_AN2_ART003", "ICMS", "SP", "RICMS/SP", "Art. 3º do Anexo II", "REDUCAO_BASE",
         "Redução de base de cálculo na saída interna dos produtos da cesta básica (farinha de trigo, macarrão, biscoito água e sal/cream cracker, flocão de milho, pescados frescos, açúcar, café, óleo de soja, pão francês, leite) de forma que a carga tributária resulte em 7%.",
         "Cesta Básica SP - Alíquota Nominal 18% com Redução de BC de 61,11% -> Carga Efetiva 7% (CST 020 | cBenef SP020030).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP020030"),
        ("RICMS_SP_AN2_ART039", "ICMS", "SP", "RICMS/SP", "Art. 39 do Anexo II", "REDUCAO_BASE",
         "Redução de base de cálculo na saída interna realizada por estabelecimento fabricante ou atacadista de produtos alimentícios relacionados, de forma que a carga tributária corresponda a 12%. Não se aplica ao varejo.",
         "Redução de BC para carga efetiva de 12% restrita a Fabricante ou Atacadista (cBenef SP020390). Varejo não aplica.",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", "SP020390"),
        ("RICMS_SP_ARTS_52_56", "ICMS", "SP", "RICMS/SP", "Arts. 52 a 56-C", "ALIQUOTAS_NOMINAIS",
         "Art. 52, I: Alíquota interna geral de 18%. Art. 53-A: Alíquota de 7% para itens específicos. Art. 54: Alíquota de 12% para itens específicos. Art. 55: Alíquota seletiva de 25% para destilados, perfumes, cosméticos de luxo e fumo.",
         "Alíquotas nominais internas SP: Geral 18% (Art. 52, I) | Específicas 7% (Art. 53-A) e 12% (Art. 54) | Seletiva 25% (Art. 55).",
         "https://fazenda.sp.gov.br", "2020-01-01", None, "vigente", ""),
    ]
    for f in fontes:
        h = _hash(f[6])
        cur.execute("""
        INSERT OR REPLACE INTO fontes_legais (
            id, tributo, uf, norma, artigo, tema, texto_oficial, resumo_operacional,
            fonte_url, vigencia_inicio, vigencia_fim, status, hash_texto, cbenef_padrao
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9], f[10], f[11], h, f[12]))
        cur.execute("INSERT INTO fts_fontes_legais VALUES (?, ?, ?, ?, ?, ?)", (f[0], f[3], f[4], f[5], f[6], f[7]))

    # 5. Dataset de Casos de Teste Obrigatórios (Seção 25 - 17 obrigatórios + 11 adicionais)
    casos = [
        ("CT-01", "Carnes", "PICANHA BOVINA RESFRIADA KG", "02013000", "", "", 3, "SUPERMERCADO_ART2A", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "02013000", "REVENDA", "090", 4.5, "SP040200", 0, 0, "Supermercado optante Art. 2º-A Dec. 62.647/17 p/ consumidor final -> 4,5%"),
        ("CT-02", "Carnes", "PICANHA BOVINA RESFRIADA KG", "02013000", "", "", 3, "SUPERMERCADO_ART2A", "REVENDA", "VENDA_INTERNA", "CONTRIBUINTE_RESTAURANTE", "REVENDA", "2026-12-30", "02013000", "REVENDA", "020", 7.0, "SP020740", 0, 0, "Supermercado optante vendendo p/ restaurante (não consumidor final) -> volta p/ Art. 74"),
        ("CT-03", "Carnes", "ALCATRA BOVINA FRESCA KG", "02013000", "", "", 3, "ACOUGUE_ART1", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "02013000", "REVENDA", "090", 4.5, "SP040200", 0, 0, "Açougue optante Art. 1º Dec. 62.647/17 -> 4,5%"),
        ("CT-04", "Carnes", "ALCATRA BOVINA FRESCA KG", "02013000", "", "", 3, "ACOUGUE_ART1", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2027-01-15", "02013000", "REVENDA", "", None, "", 1, 1, "Data-base 2027 sem prorrogação confirmada do Dec. 62.647 -> bloqueia por vigência"),
        ("CT-05", "Padaria/ST", "PAO DE FORMA PANCO 500G", "19059010", "", "PANCO", 3, "NAO_OPTANTE", "REVISAO_MANUAL", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "19059010", "REVENDA", "060", 0.0, "", 0, 1, "Pão de forma com marca antes de 01/04/2027 -> ST 060 com alerta de revogação futura SRE 54/2026"),
        ("CT-06", "Padaria/ST", "PAO DE FORMA PANCO 500G", "19059010", "", "PANCO", 3, "NAO_OPTANTE", "REVISAO_MANUAL", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2027-04-05", "19059010", "REVENDA", "000", 18.0, "", 0, 0, "Mesmo produto a partir de 01/04/2027 -> Anexo XVI revogado pela Port. SRE 54/2026"),
        ("CT-07", "Origem", "BOLO DE FUBA PADARIA FAB PROPRIA", "19059090", "", "", 3, "NAO_OPTANTE", "REVISAO_MANUAL", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "19059090", "FABRICACAO_PROPRIA", "", None, "", 1, 0, "Marcador textual PADARIA/FAB sem prova documental -> baixa confiança / revisão"),
        ("CT-08", "Art. 264", "FARINHA DE TRIGO SACO 25KG INDUSTRIAL", "11010010", "", "", 3, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "INDUSTRIAL", "INDUSTRIALIZACAO", "2026-12-30", "11010010", "INSUMO_PARA_INDUSTRIALIZACAO", "020", 7.0, "SP020030", 0, 0, "Destinado à industrialização -> Art. 264, I afasta ST"),
        ("CT-09", "Isenção", "TOMATE SALADA FRESCO KG", "07020000", "", "", 3, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "08039000", "REVENDA", "040", 0.0, "SP010360", 0, 0, "Hortifruti estado natural p/ consumidor -> isento Art. 36 Anexo I"),
        ("CT-10", "Isenção", "MACA FUJI FRESCA KG", "08081000", "", "", 3, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "08081000", "REVENDA", "040", 0.0, "SP011400", 0, 0, "Maçã fresca -> Art. 140 Anexo I prioritário sobre Art. 36"),
        ("CT-11", "Redução BC", "IOGURTE MORANGO BANDEJA 540G", "04031000", "", "", 3, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "04031000", "REVENDA", "060", 0.0, "", 0, 1, "No varejo não aplica Art. 39 Anexo II (restrito a fabricante/atacadista)"),
        ("CT-12", "NCM", "PRODUTO DIVERSO PROMOCAO UN", "99999999", "", "", 3, "NAO_OPTANTE", "REVISAO_MANUAL", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "", "INDEFINIDA", "", None, "", 1, 0, "NCM inválido e descrição genérica -> abstém e envia para revisão manual"),
        ("CT-13", "Simples", "REFRIGERANTE COCA COLA 2L", "22021000", "", "COCA COLA", 1, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "22021000", "REVENDA", "500", 0.0, "", 0, 0, "CRT 1 Simples Nacional substituído -> CSOSN 500"),
        ("CT-14", "CRT", "DETERGENTE LIQUIDO YPE 500ML", "34022000", "", "YPE", 2, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "34022000", "REVENDA", "000", 18.0, "", 0, 0, "CRT 2 (Simples excesso sublimite) usa CST 000 no ICMS"),
        ("CT-15", "Cenário", "ARROZ TIPO 1 PACOTE 5KG", "10063021", "", "", 3, "NAO_OPTANTE", "REVENDA", "VENDA_INTERESTADUAL", "CONTRIBUINTE", "REVENDA", "2026-12-30", "10063021", "REVENDA", "000", 12.0, "", 0, 0, "Isenção do Art. 168 Anexo I é apenas saída interna; interestadual tributa"),
        ("CT-16", "cBenef", "BENEFICIO SEM CODIGO NA TABELA", "10063021", "", "", 3, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "10063021", "REVENDA", "040", 0.0, "", 1, 0, "Se cBenef não confirmado na tabela vigente -> NAO_CONFIRMADO"),
        ("CT-17", "PIS/COFINS", "AGUA MINERAL SEM GAS 500ML", "22011000", "", "", 3, "NAO_OPTANTE", "REVENDA", "VENDA_INTERNA", "CONSUMIDOR_FINAL", "REVENDA", "2026-12-30", "22011000", "REVENDA", "000", 18.0, "", 0, 0, "ICMS 18% (fora ST SP) com trilha própria de PIS/COFINS"),
    ]
    cur.executemany("""
    INSERT OR IGNORE INTO casos_teste_fiscais (
        codigo_caso, categoria, descricao_produto, ncm_cadastrado, gtin, marca, crt,
        regime_carnes, premissa_origem, operacao, destinatario, finalidade, data_base,
        ncm_esperado, origem_esperada, cst_csosn_esperado, carga_efetiva_esperada,
        cbenef_esperado, deve_abster, deve_alertar_vigencia, observacao_gabarito
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, casos)

def importar_casos_teste_planilha(caminho_xlsx):
    """Permite importar centenas de casos validados de uma planilha .xlsx para expandir o dataset."""
    inicializar_base_fiscal_sp()
    df = pd.read_excel(caminho_xlsx).fillna("")
    conn = conectar_base_fiscal()
    cur = conn.cursor()
    inseridos = 0
    for idx, row in df.iterrows():
        desc = str(row.get("descricao") or row.get("descricao_produto") or "").strip()
        if not desc:
            continue
        cod = str(row.get("codigo_caso") or f"IMP-{idx+1:04d}").strip()
        cur.execute("""
        INSERT OR REPLACE INTO casos_teste_fiscais (
            codigo_caso, categoria, descricao_produto, ncm_cadastrado, marca,
            cst_csosn_esperado, carga_efetiva_esperada, cbenef_esperado, observacao_gabarito
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            cod,
            str(row.get("categoria") or "Importado"),
            desc,
            str(row.get("ncm") or ""),
            str(row.get("marca") or ""),
            str(row.get("cst_esperado") or ""),
            float(row["aliquota_esperada"]) if str(row.get("aliquota_esperada") or "").strip() != "" else None,
            str(row.get("cbenef_esperado") or ""),
            str(row.get("observacao") or "Importado via planilha de gabarito")
        ))
        inseridos += 1
    conn.commit()
    conn.close()
    return inseridos
