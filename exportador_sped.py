import calendar
import re
from collections import defaultdict
from banco import conectar, obter_empresa_ativa

CONTADOR = {
    "nome": "CONTADOR RESPONSAVEL",
    "cpf": "70799308471",
    "crc": "1SP000000O0",
    "cnpj": "",
    "cep": "12225000",
    "end": "ENDERECO ESCRITORIO",
    "num": "100",
    "compl": "",
    "bairro": "CENTRO",
    "fone": "",
    "fax": "",
    "email": "contato@escritorio.com.br",
    "cod_mun": "3549904",
}

def so_digitos(texto):
    return re.sub(r"\D", "", str(texto or ""))

def limpar_txt(texto, limite=None):
    limpo = str(texto or "").replace("|", " ").replace("\r", " ").replace("\n", " ").strip()
    return limpo[:limite] if limite else limpo

def fmt_valor(valor):
    return f"{float(valor or 0.0):.2f}".replace(".", ",")

def fmt_data_sped(data_iso):
    if not data_iso or len(data_iso) < 10:
        return ""
    partes = data_iso[:10].split("-")
    return f"{partes[2]}{partes[1]}{partes[0]}" if len(partes) == 3 else ""

def datas_periodo(competencia_aaaa_mm):
    ano, mes = map(int, competencia_aaaa_mm.split("-"))
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    return f"01{mes:02d}{ano}", f"{ultimo_dia:02d}{mes:02d}{ano}"

def normalizar_cst_icms(cst):
    dig = so_digitos(cst)
    if len(dig) == 3:
        return dig
    if len(dig) == 2:
        return "0" + dig
    return "000"

def _montar_arquivo_sped_final(linhas_blocos):
    contagem = defaultdict(int)
    for linha in linhas_blocos:
        reg = linha.split("|")[1]
        contagem[reg] += 1

    contagem["9001"] = 1
    contagem["9990"] = 1
    contagem["9999"] = 1
    contagem["9900"] = len(contagem) + 1

    bloco_9 = ["|9001|0|"]
    for reg, qtd in sorted(contagem.items()):
        bloco_9.append(f"|9900|{reg}|{qtd}|")

    bloco_9.append(f"|9990|{len(bloco_9) + 2}|")
    total_geral = len(linhas_blocos) + len(bloco_9) + 1
    bloco_9.append(f"|9999|{total_geral}|")

    return "\n".join(linhas_blocos + bloco_9) + "\n"

def gerar_efd_icms_ipi(codigo_empresa, competencia_aaaa_mm, caminho_saida, perfil="A", cod_mun_empresa="3549904"):
    empresa = obter_empresa_ativa(codigo_empresa)
    cnpj_emp = so_digitos(empresa["cnpj"])
    ie_emp = so_digitos(empresa["inscricao_estadual"])
    if not ie_emp:
        raise ValueError("Cadastre a Inscrição Estadual da empresa antes de gerar a EFD ICMS/IPI.")

    dt_ini, dt_fim = datas_periodo(competencia_aaaa_mm)

    conn = conectar()
    notas = conn.execute(
        """
        SELECT * FROM notas_fiscais
        WHERE empresa_cnpj = ? AND substr(data_emissao, 1, 7) = ?
        ORDER BY data_emissao, numero
        """,
        (empresa["cnpj"], competencia_aaaa_mm),
    ).fetchall()

    part_db = {
        so_digitos(p["cnpj_cpf"]): p
        for p in conn.execute("SELECT * FROM participantes WHERE empresa_cnpj = ?", (empresa["cnpj"],)).fetchall()
    }
    prod_db = {
        p["codigo_produto"]: p
        for p in conn.execute("SELECT * FROM produtos WHERE empresa_cnpj = ?", (empresa["cnpj"],)).fetchall()
    }

    itens_por_nota = {}
    parts_usados = set()
    prods_usados = set()

    for nf in notas:
        itens = conn.execute(
            "SELECT * FROM notas_itens WHERE chave_acesso = ? ORDER BY num_item, id",
            (nf["chave_acesso"],),
        ).fetchall()
        itens_por_nota[nf["chave_acesso"]] = itens

        modelo = (nf["modelo"] or "55").zfill(2)
        ind_oper = "0" if nf["tipo_operacao"] == "ENTRADA" else "1"
        ind_emit = "0" if (ind_oper == "1" or so_digitos(nf["participante_cnpj"]) == cnpj_emp) else "1"

        if modelo != "65":
            cod_p = so_digitos(nf["participante_cnpj"])
            if cod_p:
                parts_usados.add(cod_p)

        if ind_emit == "1":
            for it in itens:
                if it["codigo_produto"]:
                    prods_usados.add(it["codigo_produto"])

    conn.close()

    bloco_0 = [
        f"|0000|020|0|{dt_ini}|{dt_fim}|{limpar_txt(empresa['razao_social'], 100)}|{cnpj_emp}||{empresa['uf']}|{ie_emp}|{cod_mun_empresa}|||{perfil}|1|",
        "|0001|0|",
        f"|0005|{limpar_txt(empresa['nome_fantasia'] or empresa['razao_social'], 60)}|12225000|ENDERECO CADASTRO|100||CENTRO||||",
        f"|0100|{CONTADOR['nome']}|{so_digitos(CONTADOR['cpf'])}|{CONTADOR['crc']}|{so_digitos(CONTADOR['cnpj'])}|"
        f"{CONTADOR['cep']}|{CONTADOR['end']}|{CONTADOR['num']}|{CONTADOR['compl']}|{CONTADOR['bairro']}|"
        f"{CONTADOR['fone']}|{CONTADOR['fax']}|{CONTADOR['email']}|{CONTADOR['cod_mun']}|",
    ]

    for cod_p in sorted(parts_usados):
        p = part_db.get(cod_p)
        nome_p = limpar_txt(p["nome"] if p else f"PARTICIPANTE {cod_p}", 100)
        ie_p = so_digitos(p["ie"]) if p else ""
        cnpj_p = cod_p if len(cod_p) == 14 else ""
        cpf_p = cod_p if len(cod_p) == 11 else ""
        bloco_0.append(
            f"|0150|{cod_p}|{nome_p}|01058|{cnpj_p}|{cpf_p}|{ie_p}|{cod_mun_empresa}||ENDERECO|||CENTRO|"
        )

    if prods_usados:
        bloco_0.append("|0190|UN|UNIDADE|")

    mapa_tipo_item = {
        "REVENDA": "00",
        "MATERIA_PRIMA": "01",
        "USO_CONSUMO": "07",
        "ATIVO_IMOBILIZADO": "08",
    }
    for cod_item in sorted(prods_usados):
        pr = prod_db.get(cod_item)
        desc = limpar_txt(pr["descricao"] if pr else cod_item, 120)
        t_item = mapa_tipo_item.get(pr["finalidade"] if pr else "REVENDA", "00")
        ncm_dig = so_digitos(pr["ncm"]) if pr else ""
        ncm_val = ncm_dig if len(ncm_dig) == 8 else ""
        bloco_0.append(f"|0200|{cod_item}|{desc}|||UN|{t_item}|{ncm_val}||||||")

    bloco_0.append(f"|0990|{len(bloco_0) + 1}|")

    bloco_c = ["|C001|0|" if notas else "|C001|1|"]
    tot_icms_deb, tot_icms_cred = 0.0, 0.0

    for nf in notas:
        itens = itens_por_nota[nf["chave_acesso"]]
        if not itens:
            continue

        modelo = (nf["modelo"] or "55").zfill(2)
        ind_oper = "0" if nf["tipo_operacao"] == "ENTRADA" else "1"
        cod_p = "" if modelo == "65" else so_digitos(nf["participante_cnpj"])
        ind_emit = "0" if (ind_oper == "1" or cod_p == cnpj_emp) else "1"
        chave = so_digitos(nf["chave_acesso"])
        chave = chave if len(chave) == 44 else ""
        dt_doc = fmt_data_sped(nf["data_emissao"])
        dt_es = "" if (modelo == "65" or ind_emit == "0") else dt_doc

        v_doc = sum(float(i["v_prod"] or 0.0) for i in itens)
        v_bc = sum(float(i["v_bc_icms"] or 0.0) for i in itens)
        v_icms = sum(float(i["v_icms"] or 0.0) for i in itens)
        v_pis = sum(float(i["v_pis"] or 0.0) for i in itens)
        v_cof = sum(float(i["v_cofins"] or 0.0) for i in itens)

        if ind_oper == "1":
            tot_icms_deb += v_icms
        else:
            tot_icms_cred += v_icms

        bloco_c.append(
            f"|C100|{ind_oper}|{ind_emit}|{cod_p}|{modelo}|00|{nf['serie'] or '1'}|{nf['numero']}|{chave}|"
            f"{dt_doc}|{dt_es}|{fmt_valor(v_doc)}|0|0,00|0,00|{fmt_valor(v_doc)}|9|0,00|0,00|0,00|"
            f"{fmt_valor(v_bc)}|{fmt_valor(v_icms)}|0,00|0,00|0,00|{fmt_valor(v_pis)}|{fmt_valor(v_cof)}|0,00|0,00|"
        )

        if ind_emit == "1":
            for idx, it in enumerate(itens, start=1):
                cst_i = normalizar_cst_icms(it["cst_icms"])
                bloco_c.append(
                    f"|C170|{idx}|{it['codigo_produto']}||1,00000|UN|{fmt_valor(it['v_prod'])}|0,00|0|"
                    f"{cst_i}|{it['cfop_escriturado']}||{fmt_valor(it['v_bc_icms'])}|{fmt_valor(it['p_icms'])}|{fmt_valor(it['v_icms'])}|"
                    f"0,00|0,00|0,00|0||0,00|0,00|0,00|{it['cst_pis'] or '01'}|0,00|0,00|0,000|0,00|{fmt_valor(it['v_pis'])}|"
                    f"{it['cst_cofins'] or '01'}|0,00|0,00|0,000|0,00|{fmt_valor(it['v_cofins'])}||0,00|"
                )

        analitico = defaultdict(lambda: [0.0, 0.0, 0.0])
        for it in itens:
            chave_c190 = (normalizar_cst_icms(it["cst_icms"]), it["cfop_escriturado"], float(it["p_icms"] or 0.0))
            analitico[chave_c190][0] += float(it["v_prod"] or 0.0)
            analitico[chave_c190][1] += float(it["v_bc_icms"] or 0.0)
            analitico[chave_c190][2] += float(it["v_icms"] or 0.0)

        for (cst, cfop, aliq), (v_opr, bc, icms) in sorted(analitico.items()):
            bloco_c.append(
                f"|C190|{cst}|{cfop}|{fmt_valor(aliq)}|{fmt_valor(v_opr)}|{fmt_valor(bc)}|{fmt_valor(icms)}|0,00|0,00|0,00|0,00||"
            )

    bloco_c.append(f"|C990|{len(bloco_c) + 1}|")

    saldo_devedor = max(0.0, tot_icms_deb - tot_icms_cred)
    saldo_credor = max(0.0, tot_icms_cred - tot_icms_deb)
    bloco_e = [
        "|E001|0|",
        f"|E100|{dt_ini}|{dt_fim}|",
        f"|E110|{fmt_valor(tot_icms_deb)}|0,00|0,00|0,00|{fmt_valor(tot_icms_cred)}|0,00|0,00|0,00|0,00|"
        f"{fmt_valor(saldo_devedor)}|0,00|{fmt_valor(saldo_devedor)}|{fmt_valor(saldo_credor)}|0,00|",
        "|E990|4|",
    ]

    bloco_b = ["|B001|1|", "|B990|2|"]
    bloco_d = ["|D001|1|", "|D990|2|"]
    bloco_g = ["|G001|1|", "|G990|2|"]
    bloco_h = ["|H001|1|", "|H990|2|"]
    bloco_k = ["|K001|1|", "|K990|2|"]

    conn_1400 = conectar()
    prod_sp = conn_1400.execute("""
    SELECT COALESCE(NULLIF(p.cod_mun, ''), '3549904') AS cod_mun_ibge,
           SUM(nf.valor_total) AS valor_agregado
    FROM notas_fiscais nf
    JOIN participantes p ON p.cnpj_cpf = nf.participante_cnpj AND p.empresa_cnpj = nf.empresa_cnpj
    WHERE nf.empresa_cnpj = ? AND nf.tipo_operacao = 'ENTRADA'
      AND substr(nf.data_emissao, 1, 7) = ?
      AND COALESCE(nf.cod_sit, '00') NOT IN ('02', '03', '04', '05')
      AND p.eh_produtor_rural_sp = 1 AND UPPER(p.uf) = 'SP' AND length(nf.participante_cnpj) = 14
    GROUP BY cod_mun_ibge
    """, (empresa["cnpj"], competencia_aaaa_mm)).fetchall()
    conn_1400.close()

    if prod_sp:
        bloco_1 = [
            "|1001|0|",
            "|1010|N|N|N|N|S|N|N|N|N|N|N|N|N|",
        ]
        for pr_row in prod_sp:
            bloco_1.append(f"|1400|01|{pr_row['cod_mun_ibge']}|{fmt_valor(pr_row['valor_agregado'])}|")
        bloco_1.append(f"|1990|{len(bloco_1) + 1}|")
    else:
        bloco_1 = [
            "|1001|0|",
            "|1010|N|N|N|N|N|N|N|N|N|N|N|N|N|",
            "|1990|3|",
        ]


    conteudo_final = _montar_arquivo_sped_final(
        bloco_0 + bloco_b + bloco_c + bloco_d + bloco_e + bloco_g + bloco_h + bloco_k + bloco_1
    )
    with open(caminho_saida, "w", encoding="latin-1") as f:
        f.write(conteudo_final)

def gerar_efd_contribuicoes(codigo_empresa, competencia_aaaa_mm, caminho_saida, cod_mun_empresa="3549904"):
    empresa = obter_empresa_ativa(codigo_empresa)
    cnpj_emp = so_digitos(empresa["cnpj"])
    ie_emp = so_digitos(empresa["inscricao_estadual"])
    dt_ini, dt_fim = datas_periodo(competencia_aaaa_mm)

    conn = conectar()
    notas = conn.execute(
        """
        SELECT * FROM notas_fiscais
        WHERE empresa_cnpj = ? AND substr(data_emissao, 1, 7) = ?
        ORDER BY data_emissao, numero
        """,
        (empresa["cnpj"], competencia_aaaa_mm),
    ).fetchall()

    part_db = {
        so_digitos(p["cnpj_cpf"]): p
        for p in conn.execute("SELECT * FROM participantes WHERE empresa_cnpj = ?", (empresa["cnpj"],)).fetchall()
    }
    prod_db = {
        p["codigo_produto"]: p
        for p in conn.execute("SELECT * FROM produtos WHERE empresa_cnpj = ?", (empresa["cnpj"],)).fetchall()
    }

    itens_por_nota = {}
    parts_usados = set()
    prods_usados = set()

    for nf in notas:
        itens = conn.execute(
            "SELECT * FROM notas_itens WHERE chave_acesso = ? ORDER BY num_item, id",
            (nf["chave_acesso"],),
        ).fetchall()
        itens_por_nota[nf["chave_acesso"]] = itens

        modelo = (nf["modelo"] or "55").zfill(2)
        if modelo != "65":
            cod_p = so_digitos(nf["participante_cnpj"])
            if cod_p:
                parts_usados.add(cod_p)

        for it in itens:
            if it["codigo_produto"]:
                prods_usados.add(it["codigo_produto"])

    conn.close()

    cumulativo = empresa["regime_tributario"] != "Lucro Real"
    ind_inc = "2" if cumulativo else "1"
    aliq_pis = 0.65 if cumulativo else 1.65
    aliq_cof = 3.00 if cumulativo else 7.60

    bloco_0 = [
        f"|0000|006|0|||{dt_ini}|{dt_fim}|{limpar_txt(empresa['razao_social'], 100)}|{cnpj_emp}|{empresa['uf']}|{cod_mun_empresa}||00|0|",
        "|0001|0|",
        f"|0100|{CONTADOR['nome']}|{so_digitos(CONTADOR['cpf'])}|{CONTADOR['crc']}|{so_digitos(CONTADOR['cnpj'])}|"
        f"{CONTADOR['cep']}|{CONTADOR['end']}|{CONTADOR['num']}|{CONTADOR['compl']}|{CONTADOR['bairro']}|"
        f"{CONTADOR['fone']}|{CONTADOR['fax']}|{CONTADOR['email']}|{CONTADOR['cod_mun']}|",
        f"|0110|{ind_inc}|1|1||",
        f"|0140|1|{limpar_txt(empresa['razao_social'], 100)}|{cnpj_emp}|{empresa['uf']}|{ie_emp}|{cod_mun_empresa}|||",
    ]

    for cod_p in sorted(parts_usados):
        p = part_db.get(cod_p)
        nome_p = limpar_txt(p["nome"] if p else f"PARTICIPANTE {cod_p}", 100)
        ie_p = so_digitos(p["ie"]) if p else ""
        cnpj_p = cod_p if len(cod_p) == 14 else ""
        cpf_p = cod_p if len(cod_p) == 11 else ""
        bloco_0.append(
            f"|0150|{cod_p}|{nome_p}|01058|{cnpj_p}|{cpf_p}|{ie_p}|{cod_mun_empresa}||ENDERECO|||CENTRO|"
        )

    if prods_usados:
        bloco_0.append("|0190|UN|UNIDADE|")

    for cod_item in sorted(prods_usados):
        pr = prod_db.get(cod_item)
        desc = limpar_txt(pr["descricao"] if pr else cod_item, 120)
        ncm_dig = so_digitos(pr["ncm"]) if pr else ""
        ncm_val = ncm_dig if len(ncm_dig) == 8 else ""
        bloco_0.append(f"|0200|{cod_item}|{desc}|||UN|00|{ncm_val}||||||")

    bloco_0.append(f"|0990|{len(bloco_0) + 1}|")

    bloco_c = ["|C001|0|" if notas else "|C001|1|", f"|C010|{cnpj_emp}|2|"]
    tot_pis_sai, tot_cof_sai = 0.0, 0.0

    for nf in notas:
        itens = itens_por_nota[nf["chave_acesso"]]
        if not itens:
            continue

        modelo = (nf["modelo"] or "55").zfill(2)
        ind_oper = "0" if nf["tipo_operacao"] == "ENTRADA" else "1"
        cod_p = "" if modelo == "65" else so_digitos(nf["participante_cnpj"])
        ind_emit = "0" if (ind_oper == "1" or cod_p == cnpj_emp) else "1"
        chave = so_digitos(nf["chave_acesso"])
        chave = chave if len(chave) == 44 else ""
        dt_doc = fmt_data_sped(nf["data_emissao"])

        v_doc = sum(float(i["v_prod"] or 0.0) for i in itens)
        v_pis = sum(float(i["v_pis"] or 0.0) for i in itens)
        v_cof = sum(float(i["v_cofins"] or 0.0) for i in itens)

        if ind_oper == "1":
            tot_pis_sai += v_pis
            tot_cof_sai += v_cof

        bloco_c.append(
            f"|C100|{ind_oper}|{ind_emit}|{cod_p}|{modelo}|00|{nf['serie'] or '1'}|{nf['numero']}|{chave}|"
            f"{dt_doc}|{dt_doc}|{fmt_valor(v_doc)}|0|0,00|0,00|{fmt_valor(v_doc)}|9|0,00|0,00|0,00|"
            f"0,00|0,00|0,00|0,00|0,00|{fmt_valor(v_pis)}|{fmt_valor(v_cof)}|0,00|0,00|"
        )

        for idx, it in enumerate(itens, start=1):
            v_item = float(it["v_prod"] or 0.0)
            bloco_c.append(
                f"|C170|{idx}|{it['codigo_produto']}||1,00000|UN|{fmt_valor(v_item)}|0,00|0|"
                f"{normalizar_cst_icms(it['cst_icms'])}|{it['cfop_escriturado']}||0,00|0,00|0,00|"
                f"0,00|0,00|0,00|0||0,00|0,00|0,00|{it['cst_pis'] or '01'}|{fmt_valor(v_item)}|{fmt_valor(aliq_pis)}|0,000|0,00|{fmt_valor(it['v_pis'])}|"
                f"{it['cst_cofins'] or '01'}|{fmt_valor(v_item)}|{fmt_valor(aliq_cof)}|0,000|0,00|{fmt_valor(it['v_cofins'])}||0,00|"
            )

    bloco_c.append(f"|C990|{len(bloco_c) + 1}|")

    bloco_m = [
        "|M001|0|",
        f"|M200|0,00|0,00|0,00|0,00|0,00|0,00|0,00|{fmt_valor(tot_pis_sai)}|0,00|0,00|{fmt_valor(tot_pis_sai)}|{fmt_valor(tot_pis_sai)}|",
        f"|M600|0,00|0,00|0,00|0,00|0,00|0,00|0,00|{fmt_valor(tot_cof_sai)}|0,00|0,00|{fmt_valor(tot_cof_sai)}|{fmt_valor(tot_cof_sai)}|",
        "|M990|4|",
    ]

    conteudo_final = _montar_arquivo_sped_final(bloco_0 + bloco_c + bloco_m)
    with open(caminho_saida, "w", encoding="latin-1") as f:
        f.write(conteudo_final)
