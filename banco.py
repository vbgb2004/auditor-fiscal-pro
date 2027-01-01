import os
import sys
import sqlite3
import re
import hashlib
from datetime import datetime

if getattr(sys, "frozen", False):
    PASTA_BASE = os.path.dirname(sys.executable)
else:
    PASTA_BASE = os.path.dirname(os.path.abspath(__file__))

CAMINHO_BANCO = os.path.join(PASTA_BASE, "auditor_fiscal.db")

def conectar():
    conn = sqlite3.connect(CAMINHO_BANCO, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    return conn

def limpar_numeros(texto):
    return re.sub(r'\D', '', texto or '')

def agora_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def gerar_hash_senha(senha):
    return hashlib.sha256(senha.encode('utf-8')).hexdigest()

def inicializar_banco():
    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        login TEXT UNIQUE NOT NULL,
        senha_hash TEXT NOT NULL,
        ativo INTEGER DEFAULT 1
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS empresas (
        codigo_interno INTEGER PRIMARY KEY,
        cnpj TEXT UNIQUE NOT NULL,
        inscricao_estadual TEXT,
        razao_social TEXT NOT NULL,
        nome_fantasia TEXT,
        uf TEXT NOT NULL,
        regime_tributario TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS participantes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        empresa_cnpj TEXT NOT NULL,
        codigo_participante TEXT,
        cnpj_cpf TEXT NOT NULL,
        nome TEXT,
        uf TEXT,
        ie TEXT,
        UNIQUE(empresa_cnpj, cnpj_cpf)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS produtos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        empresa_cnpj TEXT NOT NULL,
        participante_cnpj TEXT NOT NULL,
        codigo_produto TEXT NOT NULL,
        descricao TEXT,
        ncm TEXT,
        finalidade TEXT DEFAULT 'REVENDA',
        UNIQUE(empresa_cnpj, participante_cnpj, codigo_produto)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS notas_fiscais (
        chave_acesso TEXT PRIMARY KEY,
        empresa_cnpj TEXT NOT NULL,
        tipo_operacao TEXT NOT NULL,
        modelo TEXT,
        numero TEXT,
        serie TEXT,
        data_emissao TEXT,
        participante_cnpj TEXT,
        valor_total REAL,
        usuario_importacao_id INTEGER NOT NULL,
        data_importacao TEXT NOT NULL,
        usuario_alteracao_id INTEGER,
        data_alteracao TEXT,
        FOREIGN KEY (usuario_importacao_id) REFERENCES usuarios(id),
        FOREIGN KEY (usuario_alteracao_id) REFERENCES usuarios(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS notas_itens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chave_acesso TEXT NOT NULL,
        num_item INTEGER,
        codigo_produto TEXT,
        cfop_xml TEXT,
        cfop_escriturado TEXT,
        cst_icms TEXT,
        v_prod REAL,
        v_bc_icms REAL,
        p_icms REAL,
        v_icms REAL,
        cst_pis TEXT,
        v_pis REAL,
        cst_cofins TEXT,
        v_cofins REAL,
        usuario_importacao_id INTEGER NOT NULL,
        data_importacao TEXT NOT NULL,
        usuario_alteracao_id INTEGER,
        data_alteracao TEXT,
        FOREIGN KEY (chave_acesso) REFERENCES notas_fiscais(chave_acesso),
        FOREIGN KEY (usuario_importacao_id) REFERENCES usuarios(id),
        FOREIGN KEY (usuario_alteracao_id) REFERENCES usuarios(id)
    )
    """)
    for ddl in (
        "ALTER TABLE notas_fiscais ADD COLUMN cod_sit TEXT DEFAULT '00'",
        "ALTER TABLE notas_itens ADD COLUMN quantidade REAL DEFAULT 1.0",
    ):
        try:
            cursor.execute(ddl)
        except sqlite3.OperationalError:
            pass
            cursor.execute("""
    CREATE TABLE IF NOT EXISTS apuracoes_mensais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        empresa_cnpj TEXT NOT NULL,
        competencia TEXT NOT NULL,
        tributo TEXT NOT NULL,
        saldo_credor_anterior REAL DEFAULT 0.0,
        debitos_apurados REAL DEFAULT 0.0,
        creditos_apurados REAL DEFAULT 0.0,
        outros_debitos REAL DEFAULT 0.0,
        outros_creditos REAL DEFAULT 0.0,
        deducoes REAL DEFAULT 0.0,
        valor_a_recolher REAL DEFAULT 0.0,
        saldo_credor_transportar REAL DEFAULT 0.0,
        valor_cofins_recolher REAL DEFAULT 0.0,
        saldo_credor_cofins_transp REAL DEFAULT 0.0,
        status TEXT DEFAULT 'ABERTO',
        usuario_fechamento_id INTEGER,
        data_fechamento TEXT,
        UNIQUE(empresa_cnpj, competencia, tributo)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS apuracoes_ajustes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        empresa_cnpj TEXT NOT NULL,
        competencia TEXT NOT NULL,
        tributo TEXT NOT NULL,
        tipo_ajuste TEXT NOT NULL,
        codigo_ajuste TEXT,
        descricao TEXT NOT NULL,
        valor REAL NOT NULL,
        usuario_id INTEGER,
        data_lancamento TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS regras_fiscais_sp (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        categoria TEXT NOT NULL,
        palavras_chave TEXT NOT NULL,
        excecoes_palavras TEXT DEFAULT '',
        ncm_sugerido TEXT,
        cest_sugerido TEXT DEFAULT '',
        cst_icms_normal TEXT,
        csosn_simples TEXT,
        aliq_icms_saida REAL DEFAULT 0.0,
        cfop_saida_sp TEXT,
        cbenef_sp TEXT DEFAULT '',
        cst_pis_saida TEXT DEFAULT '01',
        cst_cofins_saida TEXT DEFAULT '01',
        observacao_legal TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS historico_aprendizado (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        termo_normalizado TEXT UNIQUE NOT NULL,
        ncm_validado TEXT,
        cest_validado TEXT,
        cst_icms_validado TEXT,
        aliq_icms_validada REAL,
        cfop_validado TEXT,
        cbenef_validado TEXT,
        cst_pis_validado TEXT,
        cst_cofins_validado TEXT,
        usuario_id INTEGER,
        data_validacao TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS saneamento_itens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        empresa_cnpj TEXT NOT NULL,
        codigo_produto TEXT,
        descricao_original TEXT NOT NULL,
        ncm_original TEXT,
        ncm_corrigido TEXT,
        cest TEXT,
        cst_icms TEXT,
        aliq_icms REAL DEFAULT 0.0,
        cfop_saida TEXT,
        cbenef TEXT,
        cst_pis TEXT,
        cst_cofins TEXT,
        status_auditoria TEXT, -- 'MEMORIA_OK', 'AUTO_OK', 'REVISAR', 'VALIDADO_MANUAL'
        observacao TEXT,
        dados_originais_json TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sistema_sincronia (
        chave TEXT PRIMARY KEY,
        versao INTEGER DEFAULT 1,
        ultima_alteracao TEXT
    )
    """)
    cursor.execute("INSERT OR IGNORE INTO sistema_sincronia (chave, versao, ultima_alteracao) VALUES ('GLOBAL', 1, '')")

    cols_part = [r[1] for r in cursor.execute("PRAGMA table_info(participantes)").fetchall()]
    if "uf" not in cols_part:
        cursor.execute("ALTER TABLE participantes ADD COLUMN uf TEXT DEFAULT ''")
    if "cod_mun" not in cols_part:
        cursor.execute("ALTER TABLE participantes ADD COLUMN cod_mun TEXT DEFAULT ''")
    if "eh_produtor_rural_sp" not in cols_part:
        cursor.execute("ALTER TABLE participantes ADD COLUMN eh_produtor_rural_sp INTEGER DEFAULT 0")
    cols_emp = [r[1] for r in cursor.execute("PRAGMA table_info(empresas)").fetchall()]
    for col_nova in ("endereco", "municipio", "cod_mun_ibge", "cnae_principal", "cnaes_secundarios", "situacao_cadastral", "porte_empresa", "socios"):
        if col_nova not in cols_emp:
            cursor.execute(f"ALTER TABLE empresas ADD COLUMN {col_nova} TEXT DEFAULT ''")
        cols_san = [r[1] for r in cursor.execute("PRAGMA table_info(saneamento_itens)").fetchall()]
    for col_s in (
        "origem_sugerida", "aliq_nominal", "reducao_base_pct", "carga_efetiva",
        "confianca_pct", "fontes_legais", "alertas_vigencia", "backup_anterior_json", "aprovado_por"
    ):
        if col_s not in cols_san:
            cursor.execute(f"ALTER TABLE saneamento_itens ADD COLUMN {col_s} TEXT DEFAULT ''")


    

    conn.commit()
    conn.close()

def cadastrar_usuario(nome, login, senha):
    inicializar_banco()
    conn = conectar()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO usuarios (nome, login, senha_hash)
        VALUES (?, ?, ?)
        """, (nome.strip(), login.strip().lower(), gerar_hash_senha(senha)))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    finally:
        conn.close()

def autenticar_usuario(login, senha):
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id, nome, login FROM usuarios
    WHERE login = ? AND senha_hash = ? AND ativo = 1
    """, (login.strip().lower(), gerar_hash_senha(senha)))
    user = cursor.fetchone()
    conn.close()

    if not user:
        raise PermissionError("ACESSO NEGADO: Usuário ou senha inválidos!")
    return dict(user)

def validar_usuario_ativo(usuario_id):
    if not usuario_id:
        raise PermissionError("BLOQUEADO: Nenhum usuário logado para registrar auditoria!")
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nome, login FROM usuarios WHERE id = ? AND ativo = 1", (int(usuario_id),))
    user = cursor.fetchone()
    conn.close()
    if not user:
        raise PermissionError(f"BLOQUEADO: Usuário ID [{usuario_id}] inválido ou inativo!")
    return dict(user)

def cadastrar_empresa(
    codigo_interno, cnpj, razao_social, nome_fantasia="", inscricao_estadual="",
    uf="SP", regime="Lucro Presumido", endereco="", municipio="", cod_mun_ibge="",
    cnae_principal="", cnaes_secundarios="", situacao_cadastral="", porte_empresa="", socios=""
):
    inicializar_banco()
    cod = int(codigo_interno)
    cnpj_limpo = limpar_numeros(cnpj)
    ie_limpa = limpar_numeros(inscricao_estadual)

    if len(cnpj_limpo) != 14:
        raise ValueError("CNPJ inválido! Deve conter 14 dígitos.")

    conn = conectar()
    cursor = conn.cursor()
    try:
        existente = cursor.execute(
            "SELECT codigo_interno FROM empresas WHERE codigo_interno = ?",
            (cod,),
        ).fetchone()

        if existente:
            cursor.execute(
                """
                UPDATE empresas
                SET cnpj = ?, razao_social = ?, nome_fantasia = ?, inscricao_estadual = ?,
                    uf = ?, regime_tributario = ?, endereco = ?, municipio = ?, cod_mun_ibge = ?,
                    cnae_principal = ?, cnaes_secundarios = ?, situacao_cadastral = ?,
                    porte_empresa = ?, socios = ?
                WHERE codigo_interno = ?
                """,
                (
                    cnpj_limpo, razao_social.strip().upper(), nome_fantasia.strip().upper(), ie_limpa,
                    uf.strip().upper(), regime, endereco.strip().upper(), municipio.strip().upper(),
                    str(cod_mun_ibge or ""), cnae_principal.strip(), cnaes_secundarios.strip(),
                    situacao_cadastral.strip().upper(), porte_empresa.strip().upper(), socios.strip().upper(), cod
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO empresas (
                    codigo_interno, cnpj, razao_social, nome_fantasia, inscricao_estadual,
                    uf, regime_tributario, endereco, municipio, cod_mun_ibge,
                    cnae_principal, cnaes_secundarios, situacao_cadastral, porte_empresa, socios
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cod, cnpj_limpo, razao_social.strip().upper(), nome_fantasia.strip().upper(), ie_limpa,
                    uf.strip().upper(), regime, endereco.strip().upper(), municipio.strip().upper(),
                    str(cod_mun_ibge or ""), cnae_principal.strip(), cnaes_secundarios.strip(),
                    situacao_cadastral.strip().upper(), porte_empresa.strip().upper(), socios.strip().upper()
                ),
            )
        notificar_alteracao_banco(conn)
        conn.commit()
    finally:
        conn.close()


def obter_empresa_ativa(codigo_interno):
    if not codigo_interno:
        raise ValueError("BLOQUEADO: Nenhuma empresa marcada!")
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM empresas WHERE codigo_interno = ?", (int(codigo_interno),))
    empresa = cursor.fetchone()
    conn.close()
    if not empresa:
        raise ValueError(f"BLOQUEADO: Empresa código [{codigo_interno}] não encontrada!")
    return dict(empresa)

def alterar_item_nota(
    item_id, usuario_id,
    novo_cfop=None, novo_cst_icms=None, nova_bc_icms=None, nova_aliq_icms=None, novo_v_icms=None,
    novo_cst_pis=None, novo_v_pis=None, novo_cst_cofins=None, novo_v_cofins=None, novo_v_prod=None,
    nova_qtd=None,
):
    validar_usuario_ativo(usuario_id)
    agora = agora_str()

    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM notas_itens WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    if not item:
        conn.close()
        raise ValueError(f"Item ID {item_id} não encontrado.")

    cfop_final = novo_cfop if novo_cfop is not None else item["cfop_escriturado"]
    cst_icms_final = novo_cst_icms if novo_cst_icms is not None else item["cst_icms"]
    qtd_final = nova_qtd if nova_qtd is not None else (
        item["quantidade"] if "quantidade" in item.keys() and item["quantidade"] is not None else 1.0
    )
    v_prod_final = novo_v_prod if novo_v_prod is not None else item["v_prod"]
    bc_icms_final = nova_bc_icms if nova_bc_icms is not None else item["v_bc_icms"]
    aliq_icms_final = nova_aliq_icms if nova_aliq_icms is not None else item["p_icms"]
    v_icms_final = novo_v_icms if novo_v_icms is not None else item["v_icms"]
    cst_pis_final = novo_cst_pis if novo_cst_pis is not None else item["cst_pis"]
    v_pis_final = novo_v_pis if novo_v_pis is not None else item["v_pis"]
    cst_cof_final = novo_cst_cofins if novo_cst_cofins is not None else item["cst_cofins"]
    v_cof_final = novo_v_cofins if novo_v_cofins is not None else item["v_cofins"]

    cursor.execute(
        """
        UPDATE notas_itens
        SET cfop_escriturado = ?, cst_icms = ?, quantidade = ?, v_prod = ?,
            v_bc_icms = ?, p_icms = ?, v_icms = ?,
            cst_pis = ?, v_pis = ?, cst_cofins = ?, v_cofins = ?,
            usuario_alteracao_id = ?, data_alteracao = ?
        WHERE id = ?
        """,
        (
            cfop_final, cst_icms_final, qtd_final, v_prod_final,
            bc_icms_final, aliq_icms_final, v_icms_final,
            cst_pis_final, v_pis_final, cst_cof_final, v_cof_final,
            usuario_id, agora, item_id,
        ),
    )

    _recalcular_total_nf(cursor, item["chave_acesso"], usuario_id, agora)
    conn.commit()
    conn.close()

SITUACOES_NF = {
    "00 - Regular": "00",
    "01 - Extemporâneo regular": "01",
    "02 - Cancelado": "02",
    "03 - Cancelado extemporâneo": "03",
    "04 - NF-e denegada": "04",
    "05 - Numeração inutilizada": "05",
    "06 - Complementar": "06",
    "08 - Regime especial": "08",
}

def criar_nota_manual(empresa_cnpj, usuario_id, tipo_operacao, modelo, numero, serie, data_emissao, participante_cnpj, chave_acesso="", cod_sit="00"):
    validar_usuario_ativo(usuario_id)
    agora = agora_str()
    emp_limpo = limpar_numeros(empresa_cnpj)
    part_limpo = limpar_numeros(participante_cnpj)
    chave_limpa = limpar_numeros(chave_acesso)
    if chave_limpa and len(chave_limpa) != 44:
        raise ValueError("A Chave Eletrônica deve conter exatamente 44 dígitos numéricos.")
    if not chave_limpa:
        base_43 = f"{emp_limpo}{modelo.zfill(2)}{str(serie).zfill(3)}{str(numero).zfill(9)}1{agora.replace('-', '').replace(':', '').replace(' ', '')}"[:43].ljust(43, "0")
    chave_limpa = base_43 + "0"

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO notas_fiscais (
            chave_acesso, empresa_cnpj, tipo_operacao, modelo, numero, serie,
            data_emissao, participante_cnpj, valor_total, cod_sit,
            usuario_importacao_id, data_importacao, usuario_alteracao_id, data_alteracao
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, NULL, NULL)
        """,
        (chave_limpa, emp_limpo, tipo_operacao, modelo, str(numero).strip(), str(serie).strip(), data_emissao.strip(), part_limpo, cod_sit, usuario_id, agora),
    )
    if part_limpo:
        cur.execute(
            "INSERT OR IGNORE INTO participantes (empresa_cnpj, cnpj_cpf, nome) VALUES (?, ?, ?)",
            (emp_limpo, part_limpo, f"PARTICIPANTE {part_limpo}"),
        )
    conn.commit()
    conn.close()
    return chave_limpa

def atualizar_cabecalho_nota(
    chave_acesso, usuario_id, participante_cnpj, cod_sit,
    data_emissao=None, tipo_operacao=None, nova_chave=None,
):
    validar_usuario_ativo(usuario_id)
    agora = agora_str()
    part_limpo = limpar_numeros(participante_cnpj)

    conn = conectar()
    cur = conn.cursor()
    nf = cur.execute(
        "SELECT empresa_cnpj, data_emissao, tipo_operacao FROM notas_fiscais WHERE chave_acesso = ?",
        (chave_acesso,),
    ).fetchone()
    if not nf:
        conn.close()
        raise ValueError("Nota fiscal não encontrada.")

    dt_final = (data_emissao if data_emissao is not None else nf["data_emissao"]).strip()
    if len(dt_final) != 10 or dt_final[4] != "-" or dt_final[7] != "-":
        conn.close()
        raise ValueError("Data inválida. Use AAAA-MM-DD.")

    op_final = (tipo_operacao if tipo_operacao is not None else nf["tipo_operacao"]).strip().upper()
    if op_final not in ("ENTRADA", "SAIDA"):
        conn.close()
        raise ValueError("Operação deve ser ENTRADA ou SAIDA.")

    chave_final = chave_acesso
    if nova_chave is not None and nova_chave.strip() and nova_chave.strip() != chave_acesso:
        chave_candidata = limpar_numeros(nova_chave) or nova_chave.strip()
        ja_existe = cur.execute("SELECT 1 FROM notas_fiscais WHERE chave_acesso = ?", (chave_candidata,)).fetchone()
        if ja_existe:
            conn.close()
            raise ValueError(f"Já existe outra nota cadastrada com a chave {chave_candidata}.")
        chave_final = chave_candidata

    cur.execute(
        """
        UPDATE notas_fiscais
        SET chave_acesso = ?, participante_cnpj = ?, cod_sit = ?, data_emissao = ?, tipo_operacao = ?,
            usuario_alteracao_id = ?, data_alteracao = ?
        WHERE chave_acesso = ?
        """,
        (chave_final, part_limpo, cod_sit, dt_final, op_final, usuario_id, agora, chave_acesso),
    )

    if chave_final != chave_acesso:
        cur.execute("UPDATE notas_itens SET chave_acesso = ? WHERE chave_acesso = ?", (chave_final, chave_acesso))

    if part_limpo:
        cur.execute(
            "INSERT OR IGNORE INTO participantes (empresa_cnpj, cnpj_cpf, nome) VALUES (?, ?, ?)",
            (nf["empresa_cnpj"], part_limpo, f"PARTICIPANTE {part_limpo}"),
        )

    notificar_alteracao_banco(conn)
    conn.commit()
    conn.close()
    return chave_final

def _recalcular_total_nf(cur, chave_acesso, usuario_id, agora):
    total = cur.execute(
        "SELECT COALESCE(SUM(v_prod), 0) AS total FROM notas_itens WHERE chave_acesso = ?",
        (chave_acesso,),
    ).fetchone()["total"]
    cur.execute(
        "UPDATE notas_fiscais SET valor_total = ?, usuario_alteracao_id = ?, data_alteracao = ? WHERE chave_acesso = ?",
        (total, usuario_id, agora, chave_acesso),
    )

def adicionar_item_nota(chave_acesso, usuario_id, codigo_produto, cfop, cst_icms, quantidade, v_prod, v_bc_icms, p_icms, v_icms, cst_pis="01", v_pis=0.0, cst_cofins="01", v_cofins=0.0):
    validar_usuario_ativo(usuario_id)
    agora = agora_str()
    conn = conectar()
    cur = conn.cursor()

    prox = cur.execute(
        "SELECT COALESCE(MAX(num_item), 0) + 1 AS prox FROM notas_itens WHERE chave_acesso = ?",
        (chave_acesso,),
    ).fetchone()["prox"]

    cur.execute(
        """
        INSERT INTO notas_itens (
            chave_acesso, num_item, codigo_produto, cfop_xml, cfop_escriturado,
            cst_icms, quantidade, v_prod, v_bc_icms, p_icms, v_icms,
            cst_pis, v_pis, cst_cofins, v_cofins,
            usuario_importacao_id, data_importacao, usuario_alteracao_id, data_alteracao
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (chave_acesso, prox, codigo_produto.strip(), cfop.strip(), cfop.strip(), cst_icms.strip(), quantidade, v_prod, v_bc_icms, p_icms, v_icms, cst_pis.strip(), v_pis, cst_cofins.strip(), v_cofins, usuario_id, agora, usuario_id, agora),
    )
    _recalcular_total_nf(cur, chave_acesso, usuario_id, agora)
    conn.commit()
    conn.close()

def excluir_item_nota(item_id, usuario_id):
    validar_usuario_ativo(usuario_id)
    agora = agora_str()
    conn = conectar()
    cur = conn.cursor()
    row = cur.execute("SELECT chave_acesso FROM notas_itens WHERE id = ?", (item_id,)).fetchone()
    if not row:
        conn.close()
        return
    cur.execute("DELETE FROM notas_itens WHERE id = ?", (item_id,))
    _recalcular_total_nf(cur, row["chave_acesso"], usuario_id, agora)
    conn.commit()
    conn.close()

def excluir_nota_fiscal(chave_acesso, usuario_id):
    validar_usuario_ativo(usuario_id)
    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM notas_itens WHERE chave_acesso = ?", (chave_acesso,))
    cur.execute("DELETE FROM notas_fiscais WHERE chave_acesso = ?", (chave_acesso,))
    conn.commit()
    conn.close()

CODIGOS_AJUSTE_ICMS_SP = {
    "SP020710 - Crédito Outorgado (Art. 71 / Anexo III RICMS/SP)": ("OUTRO_CREDITO", "SP020710", "Crédito Outorgado - Artigo 71 / Anexo III RICMS/SP"),
    "SP020718 - Crédito Outorgado Farinha de Trigo (Art. 22 Anexo III)": ("OUTRO_CREDITO", "SP020718", "Crédito Outorgado - Farinha de Trigo / Panificação"),
    "SP020719 - Crédito Outorgado Leite / Laticínios": ("OUTRO_CREDITO", "SP020719", "Crédito Outorgado - Laticínios"),
    "SP020799 - Outros Créditos (Art. 63 RICMS/SP)": ("OUTRO_CREDITO", "SP020799", "Outros Créditos Fiscais Diversos"),
    "SP000299 - Outros Débitos (Estorno de Crédito / Diferencial)": ("OUTRO_DEBITO", "SP000299", "Outros Débitos Fiscais Diversos"),
    "SP040099 - Deduções do Imposto Apurado (Incentivos)": ("DEDUCAO", "SP040099", "Dedução de Incentivo Fiscal"),
}


def competencia_anterior(competencia_aaaa_mm):
    ano, mes = map(int, competencia_aaaa_mm.split("-"))
    if mes == 1:
        return f"{ano - 1}-12"
    return f"{ano}-{mes - 1:02d}"

def obter_dados_apuracao_mensal(empresa_cnpj, competencia_aaaa_mm, tributo):
    cnpj = limpar_numeros(empresa_cnpj)
    comp_ant = competencia_anterior(competencia_aaaa_mm)

    conn = conectar()
    cur = conn.cursor()

    emp = cur.execute("SELECT regime_tributario FROM empresas WHERE cnpj = ?", (cnpj,)).fetchone()
    regime = emp["regime_tributario"] if emp else "Lucro Presumido"

    # Define se este tributo é recolhido unificado no DAS (PGDAS-D)
    modo_das = (regime == "Simples Nacional Puro") or (regime == "Simples Nacional Híbrido" and tributo == "PIS_COFINS")

    # Segregação de receitas das saídas para PGDAS-D (Simples Puro / Híbrido) e exclusão ICMS da base
    das_row = cur.execute(
        """
        SELECT COALESCE(SUM(it.v_prod), 0.0) AS receita_bruta,
               COALESCE(SUM(CASE WHEN it.cfop_escriturado IN ('5405', '6404') OR it.cst_icms IN ('060', '500') THEN it.v_prod ELSE 0.0 END), 0.0) AS receita_st,
               COALESCE(SUM(CASE WHEN it.cst_pis IN ('04', '06') THEN it.v_prod ELSE 0.0 END), 0.0) AS receita_mono
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'SAIDA'
          AND substr(nf.data_emissao, 1, 7) = ?
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
        """,
        (cnpj, competencia_aaaa_mm),
    ).fetchone()

    ant = cur.execute(
        "SELECT saldo_credor_transportar, saldo_credor_cofins_transp FROM apuracoes_mensais WHERE empresa_cnpj = ? AND competencia = ? AND tributo = ?",
        (cnpj, comp_ant, tributo),
    ).fetchone()
    saldo_ant_1 = float(ant["saldo_credor_transportar"]) if ant else 0.0
    saldo_ant_2 = float(ant["saldo_credor_cofins_transp"]) if ant else 0.0

    mov_row = cur.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN nf.tipo_operacao = 'SAIDA' THEN it.v_icms ELSE 0 END), 0) AS deb_icms,
            COALESCE(SUM(CASE WHEN nf.tipo_operacao = 'ENTRADA' THEN it.v_icms ELSE 0 END), 0) AS cred_icms,
            COALESCE(SUM(CASE WHEN nf.tipo_operacao = 'SAIDA' THEN it.v_pis ELSE 0 END), 0) AS deb_pis,
            COALESCE(SUM(CASE WHEN nf.tipo_operacao = 'ENTRADA' THEN it.v_pis ELSE 0 END), 0) AS cred_pis,
            COALESCE(SUM(CASE WHEN nf.tipo_operacao = 'SAIDA' THEN it.v_cofins ELSE 0 END), 0) AS deb_cofins,
            COALESCE(SUM(CASE WHEN nf.tipo_operacao = 'ENTRADA' THEN it.v_cofins ELSE 0 END), 0) AS cred_cofins
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        WHERE nf.empresa_cnpj = ? AND substr(nf.data_emissao, 1, 7) = ?
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
        """,
        (cnpj, competencia_aaaa_mm),
    ).fetchone()
    mov = dict(mov_row)

    # Regra do Lucro Presumido: PIS/COFINS é Cumulativo (0,65% / 3,00%) -> SEM crédito pelas entradas
    if regime == "Lucro Presumido" and tributo == "PIS_COFINS":
        mov["cred_pis"] = 0.0
        mov["cred_cofins"] = 0.0

    ajustes = cur.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN tipo_ajuste = 'OUTRO_DEBITO' THEN valor ELSE 0 END), 0) AS outros_deb,
            COALESCE(SUM(CASE WHEN tipo_ajuste = 'OUTRO_CREDITO' THEN valor ELSE 0 END), 0) AS outros_cred,
            COALESCE(SUM(CASE WHEN tipo_ajuste = 'DEDUCAO' THEN valor ELSE 0 END), 0) AS deducoes
        FROM apuracoes_ajustes
        WHERE empresa_cnpj = ? AND competencia = ? AND tributo = ?
        """,
        (cnpj, competencia_aaaa_mm, tributo),
    ).fetchone()

    fechamento = cur.execute(
        "SELECT * FROM apuracoes_mensais WHERE empresa_cnpj = ? AND competencia = ? AND tributo = ?",
        (cnpj, competencia_aaaa_mm, tributo),
    ).fetchone()

    conn.close()
    res_fech = dict(fechamento) if fechamento else None
    return {
        "regime": regime,
        "modo_das": modo_das,
        "das_info": dict(das_row),
        "pgdas": calcular_das_lc123(cnpj, competencia_aaaa_mm),
        "saldo_ant_1": saldo_ant_1,
        "saldo_ant_2": saldo_ant_2,
        "mov": mov,
        "ajustes": dict(ajustes),
        "salvo": res_fech,
        "fechamento": res_fech,
    }


def salvar_fechamento_mensal(
    empresa_cnpj, competencia_aaaa_mm, tributo, usuario_id,
    saldo_credor_ant, debitos, creditos, outros_deb, outros_cred, deducoes,
    recolher_1, transportar_1, recolher_2=0.0, transportar_2=0.0, status="FECHADO"
):
    validar_usuario_ativo(usuario_id)
    agora = agora_str()
    cnpj = limpar_numeros(empresa_cnpj)

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO apuracoes_mensais (
        empresa_cnpj, competencia, tributo, saldo_credor_anterior,
        debitos_apurados, creditos_apurados, outros_debitos, outros_creditos, deducoes,
        valor_a_recolher, saldo_credor_transportar, valor_cofins_recolher, saldo_credor_cofins_transp,
        status, usuario_fechamento_id, data_fechamento
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(empresa_cnpj, competencia, tributo) DO UPDATE SET
        saldo_credor_anterior = excluded.saldo_credor_anterior,
        debitos_apurados = excluded.debitos_apurados,
        creditos_apurados = excluded.creditos_apurados,
        outros_debitos = excluded.outros_debitos,
        outros_creditos = excluded.outros_creditos,
        deducoes = excluded.deducoes,
        valor_a_recolher = excluded.valor_a_recolher,
        saldo_credor_transportar = excluded.saldo_credor_transportar,
        valor_cofins_recolher = excluded.valor_cofins_recolher,
        saldo_credor_cofins_transp = excluded.saldo_credor_cofins_transp,
        status = excluded.status,
        usuario_fechamento_id = excluded.usuario_fechamento_id,
        data_fechamento = excluded.data_fechamento
    """, (
        cnpj, competencia_aaaa_mm, tributo, saldo_credor_ant,
        debitos, creditos, outros_deb, outros_cred, deducoes,
        recolher_1, transportar_1, recolher_2, transportar_2,
        status, usuario_id, agora
    ))
    conn.commit()
    conn.close()

def listar_ajustes_apuracao(empresa_cnpj, competencia_aaaa_mm, tributo="ICMS"):
    cnpj = limpar_numeros(empresa_cnpj)
    conn = conectar()
    rows = conn.execute(
        "SELECT * FROM apuracoes_ajustes WHERE empresa_cnpj = ? AND competencia = ? AND tributo = ? ORDER BY id DESC",
        (cnpj, competencia_aaaa_mm, tributo),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def adicionar_ajuste_apuracao(empresa_cnpj, competencia_aaaa_mm, tributo, tipo_ajuste, codigo_ajuste, descricao, valor, usuario_id):
    validar_usuario_ativo(usuario_id)
    cnpj = limpar_numeros(empresa_cnpj)
    agora = agora_str()
    conn = conectar()
    conn.execute(
        """
        INSERT INTO apuracoes_ajustes (
            empresa_cnpj, competencia, tributo, tipo_ajuste, codigo_ajuste, descricao, valor, usuario_id, data_lancamento
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (cnpj, competencia_aaaa_mm, tributo, tipo_ajuste, codigo_ajuste.strip().upper(), descricao.strip(), float(valor), usuario_id, agora),
    )
    conn.commit()
    conn.close()

def excluir_ajuste_apuracao(ajuste_id, usuario_id):
    validar_usuario_ativo(usuario_id)
    conn = conectar()
    conn.execute("DELETE FROM apuracoes_ajustes WHERE id = ?", (ajuste_id,))
    conn.commit()
    conn.close()

def resumo_aliquotas_mes(empresa_cnpj, competencia_aaaa_mm):
    cnpj = limpar_numeros(empresa_cnpj)
    conn = conectar()
    rows = conn.execute(
        """
        SELECT nf.tipo_operacao, it.p_icms, COUNT(it.id) AS qtd_itens,
               SUM(it.v_prod) AS v_contabil, SUM(it.v_bc_icms) AS v_bc, SUM(it.v_icms) AS v_icms
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        WHERE nf.empresa_cnpj = ? AND substr(nf.data_emissao, 1, 7) = ?
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
        GROUP BY nf.tipo_operacao, it.p_icms
        ORDER BY nf.tipo_operacao, it.p_icms
        """,
        (cnpj, competencia_aaaa_mm),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def popular_regras_iniciais_sp(forcar_reset=False):
    from regras_sp import MATRIZ_REGRAS_SP
    conn = conectar()
    cur = conn.cursor()

    if not forcar_reset:
        qtd = cur.execute("SELECT COUNT(*) FROM regras_fiscais_sp").fetchone()[0]
        if qtd > 0:
            conn.close()
            return

    cur.execute("DELETE FROM regras_fiscais_sp")
    cur.executemany("""
    INSERT INTO regras_fiscais_sp (
        categoria, palavras_chave, excecoes_palavras, ncm_sugerido, cest_sugerido,
        cst_icms_normal, csosn_simples, aliq_icms_saida, cfop_saida_sp, cbenef_sp,
        cst_pis_saida, cst_cofins_saida, observacao_legal
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, MATRIZ_REGRAS_SP)

    notificar_alteracao_banco(conn)
    conn.commit()
    conn.close()

def notificar_alteracao_banco(conn=None):
    """Incrementa o contador global para que outras janelas abertas atualizem na hora."""
    fechar = False
    if conn is None:
        conn = conectar()
        fechar = True
    conn.execute(
        "UPDATE sistema_sincronia SET versao = versao + 1, ultima_alteracao = ? WHERE chave = 'GLOBAL'",
        (agora_str(),),
    )
    if fechar:
        conn.commit()
        conn.close()

def obter_versao_banco():
    try:
        conn = conectar()
        row = conn.execute("SELECT versao FROM sistema_sincronia WHERE chave = 'GLOBAL'").fetchone()
        conn.close()
        return int(row["versao"]) if row else 1
    except Exception:
        return 1

def listar_notas_produtor_rural(empresa_cnpj, competencia_aaaa_mm=None):
    """
    Lista notas de entrada de possíveis produtores rurais (CPF 11 dígitos ou CNPJ marcado como produtor rural).
    Regra SP: Apenas CNPJ com UF='SP' pode ser ticado para o Registro 1400 do PVA.
    """
    cnpj = limpar_numeros(empresa_cnpj)
    conn = conectar()

    filtro_comp = ""
    params = [cnpj]
    if competencia_aaaa_mm and competencia_aaaa_mm != "Todas":
        filtro_comp = " AND substr(nf.data_emissao, 1, 7) = ?"
        params.append(competencia_aaaa_mm)

    rows = conn.execute(
        f"""
        SELECT nf.chave_acesso, nf.numero AS nf_num, nf.data_emissao, nf.valor_total,
               nf.participante_cnpj AS doc_emitente,
               COALESCE(p.nome, 'PARTICIPANTE ' || nf.participante_cnpj) AS nome_emitente,
               COALESCE(NULLIF(p.uf, ''), CASE WHEN substr(nf.chave_acesso, 1, 2) = '35' THEN 'SP' ELSE '' END) AS uf_emitente,
               COALESCE(p.cod_mun, '') AS cod_mun,
               COALESCE(p.eh_produtor_rural_sp, 0) AS eh_produtor_rural_sp
        FROM notas_fiscais nf
        LEFT JOIN participantes p ON p.cnpj_cpf = nf.participante_cnpj AND p.empresa_cnpj = nf.empresa_cnpj
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'ENTRADA'
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
          AND (
              length(nf.participante_cnpj) = 11
              OR COALESCE(p.eh_produtor_rural_sp, 0) = 1
              OR UPPER(COALESCE(p.nome, '')) LIKE '%PRODUTOR%'
              OR UPPER(COALESCE(p.nome, '')) LIKE '%FAZENDA%'
              OR UPPER(COALESCE(p.nome, '')) LIKE '%SITIO%'
              OR UPPER(COALESCE(p.nome, '')) LIKE '%CHACARA%'
          )
          {filtro_comp}
        ORDER BY uf_emitente DESC, nf.data_emissao, nf.numero
        """,
        params,
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def definir_produtor_rural_sp(empresa_cnpj, doc_participante, marcar_sp, uf="SP", cod_mun="", nome=""):
    """Marca ou desmarca um CNPJ de SP como Produtor Rural para o Registro 1400 do PVA."""
    emp = limpar_numeros(empresa_cnpj)
    doc = limpar_numeros(doc_participante)
    uf_limpa = str(uf or "").strip().upper()
    mun_limpo = limpar_numeros(cod_mun)

    if marcar_sp:
        if len(doc) != 14:
            raise ValueError("Em São Paulo, o Produtor Rural deve estar identificado com CNPJ (14 dígitos) para ir ao PVA.")
        if uf_limpa != "SP":
            raise ValueError("Apenas Produtores Rurais estabelecidos em SP (UF = SP) podem ser marcados para o Registro 1400 do PVA.")

    conn = conectar()
    cur = conn.cursor()
    existe = cur.execute("SELECT id FROM participantes WHERE empresa_cnpj = ? AND cnpj_cpf = ?", (emp, doc)).fetchone()
    if existe:
        cur.execute(
            "UPDATE participantes SET eh_produtor_rural_sp = ?, uf = ?, cod_mun = COALESCE(NULLIF(?, ''), cod_mun) WHERE id = ?",
            (1 if marcar_sp else 0, uf_limpa, mun_limpo, existe["id"]),
        )
    else:
        cur.execute(
            "INSERT INTO participantes (empresa_cnpj, cnpj_cpf, nome, uf, cod_mun, eh_produtor_rural_sp) VALUES (?, ?, ?, ?, ?, ?)",
            (emp, doc, nome or f"PRODUTOR {doc}", uf_limpa, mun_limpo, 1 if marcar_sp else 0),
        )
    notificar_alteracao_banco(conn)
    conn.commit()
    conn.close()

FAIXAS_LC123_ANEXO_I = [
    (180000.00, 0.040, 0.00, 0.3400, 0.0276, 0.1274),
    (360000.00, 0.073, 5940.00, 0.3400, 0.0276, 0.1274),
    (720000.00, 0.095, 13860.00, 0.3350, 0.0276, 0.1274),
    (1800000.00, 0.107, 22500.00, 0.3350, 0.0276, 0.1274),
    (3600000.00, 0.143, 87300.00, 0.3350, 0.0276, 0.1274),
    (4800000.00, 0.190, 378000.00, 0.0000, 0.0613, 0.2827),
]

def calcular_das_lc123(empresa_cnpj, competencia_aaaa_mm):
    """Calcula a apuração do PGDAS-D conforme Lei Complementar nº 123/2006 (Anexo I)."""
    cnpj = limpar_numeros(empresa_cnpj)
    conn = conectar()

    # Soma faturamento dos 12 meses anteriores à competência (RBT12)
    rbt12_row = conn.execute(
        """
        SELECT COALESCE(SUM(valor_total), 0.0) AS total_12m
        FROM notas_fiscais
        WHERE empresa_cnpj = ? AND tipo_operacao = 'SAIDA'
          AND COALESCE(cod_sit, '00') NOT IN ('02', '03', '04', '05')
          AND substr(data_emissao, 1, 7) < ?
          AND substr(data_emissao, 1, 7) >= strftime('%Y-%m', date(? || '-01', '-12 months'))
        """,
        (cnpj, competencia_aaaa_mm, competencia_aaaa_mm),
    ).fetchone()
    rbt12 = float(rbt12_row["total_12m"] or 0.0)
    rbt12_calc = rbt12 if rbt12 > 0 else 180000.00

    # Receitas do mês atual segregadas
    mes_row = conn.execute(
        """
        SELECT COALESCE(SUM(it.v_prod), 0.0) AS receita_bruta,
               COALESCE(SUM(CASE WHEN it.cfop_escriturado IN ('5405', '6404') OR it.cst_icms IN ('060', '500') THEN it.v_prod ELSE 0.0 END), 0.0) AS receita_st,
               COALESCE(SUM(CASE WHEN it.cst_pis IN ('04', '06') THEN it.v_prod ELSE 0.0 END), 0.0) AS receita_mono
        FROM notas_itens it
        JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
        WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'SAIDA'
          AND substr(nf.data_emissao, 1, 7) = ?
          AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
        """,
        (cnpj, competencia_aaaa_mm),
    ).fetchone()
    conn.close()

    faixa_idx = 1
    aliq_nom, deducao, part_icms, part_pis, part_cof = 0.04, 0.0, 0.34, 0.0276, 0.1274
    for idx, (limite, a_n, ded, p_icms, p_pis, p_cof) in enumerate(FAIXAS_LC123_ANEXO_I, start=1):
        if rbt12_calc <= limite:
            faixa_idx = idx
            aliq_nom, deducao, part_icms, part_pis, part_cof = a_n, ded, p_icms, p_pis, p_cof
            break

    aliq_efetiva = ((rbt12_calc * aliq_nom) - deducao) / rbt12_calc
    rb = float(mes_row["receita_bruta"] or 0.0)
    r_st = float(mes_row["receita_st"] or 0.0)
    r_mono = float(mes_row["receita_mono"] or 0.0)

    # Cálculo por parcela (LC 123/2006)
    base_icms_das = max(0.0, rb - r_st)
    base_pis_cof_das = max(0.0, rb - r_mono)

    val_icms_das = round(base_icms_das * (aliq_efetiva * part_icms), 2)
    val_pis_das = round(base_pis_cof_das * (aliq_efetiva * part_pis), 2)
    val_cof_das = round(base_pis_cof_das * (aliq_efetiva * part_cof), 2)
    part_federais_rest = max(0.0, 1.0 - (part_icms + part_pis + part_cof))
    val_demais_das = round(rb * (aliq_efetiva * part_federais_rest), 2)

    das_total = round(val_icms_das + val_pis_das + val_cof_das + val_demais_das, 2)
    economia_segregacao = round((r_st * aliq_efetiva * part_icms) + (r_mono * aliq_efetiva * (part_pis + part_cof)), 2)

    return {
        "rbt12": rbt12_calc,
        "faixa": faixa_idx,
        "aliq_nominal_pct": round(aliq_nom * 100, 2),
        "aliq_efetiva_pct": round(aliq_efetiva * 100, 4),
        "receita_bruta": rb,
        "receita_st": r_st,
        "receita_mono": r_mono,
        "icms_das": val_icms_das,
        "pis_das": val_pis_das,
        "cofins_das": val_cof_das,
        "demais_das": val_demais_das,
        "das_total": das_total,
        "economia_segregacao": economia_segregacao,
    }
