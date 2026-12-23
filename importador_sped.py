from banco import conectar, obter_empresa_ativa, validar_usuario_ativo, limpar_numeros, agora_str

MAPA_FINALIDADE_SPED = {
    "00": "REVENDA",
    "01": "MATERIA_PRIMA",
    "07": "USO_CONSUMO",
    "08": "ATIVO_IMOBILIZADO"
}

def float_sped(valor_str):
    if not valor_str:
        return 0.0
    try:
        return float(valor_str.replace(",", "."))
    except ValueError:
        return 0.0

def formatar_data_sped(dt_str):
    if len(dt_str) == 8:
        return f"{dt_str[4:8]}-{dt_str[2:4]}-{dt_str[0:2]}"
    return dt_str

def importar_sped_fiscal(caminho_arquivo, codigo_empresa_ativa, usuario_id, importar_entradas=True, importar_saidas=True):
    usuario = validar_usuario_ativo(usuario_id)
    empresa = obter_empresa_ativa(codigo_empresa_ativa)
    cnpj_empresa = empresa['cnpj']

    conn = conectar()
    cursor = conn.cursor()

    mapa_participantes = {}
    nota_atual = None
    nota_tem_c170 = False
    qtd_part, qtd_prod, qtd_notas = 0, 0, 0
    momento_importacao = agora_str()

    with open(caminho_arquivo, "r", encoding="latin-1") as arquivo:
        for linha in arquivo:
            linha = linha.strip()
            if not linha.startswith("|"):
                continue

            campos = linha.split("|")
            registro = campos[1]

            if registro == "0000":
                cnpj_sped = limpar_numeros(campos[7])
                if cnpj_sped != cnpj_empresa:
                    conn.close()
                    raise ValueError(f"BLOQUEADO: CNPJ do SPED ({cnpj_sped}) difere da empresa marcada ({cnpj_empresa})!")

            elif registro == "0150":
                cod_part = campos[2]
                nome = campos[3]
                cnpj_cpf = limpar_numeros(campos[5]) or limpar_numeros(campos[6])
                ie = limpar_numeros(campos[7])
                if cnpj_cpf:
                    mapa_participantes[cod_part] = cnpj_cpf
                    cursor.execute("""
                    INSERT OR IGNORE INTO participantes (empresa_cnpj, codigo_participante, cnpj_cpf, nome, ie)
                    VALUES (?, ?, ?, ?, ?)
                    """, (cnpj_empresa, cod_part, cnpj_cpf, nome, ie))
                    qtd_part += 1

            elif registro == "0200":
                cod_item = campos[2]
                descricao = campos[3]
                ncm = campos[8]
                tipo_item = campos[7]
                finalidade = MAPA_FINALIDADE_SPED.get(tipo_item, "REVENDA")
                cursor.execute("""
                INSERT INTO produtos (empresa_cnpj, participante_cnpj, codigo_produto, descricao, ncm, finalidade)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(empresa_cnpj, participante_cnpj, codigo_produto)
                DO UPDATE SET descricao=excluded.descricao, ncm=excluded.ncm, finalidade=excluded.finalidade
                """, (cnpj_empresa, cnpj_empresa, cod_item, descricao, ncm, finalidade))
                qtd_prod += 1

            elif registro == "C100":
                ind_oper = campos[2]
                cod_part = campos[4]
                modelo = campos[5]
                cod_sit = campos[6]
                serie = campos[7]
                numero = campos[8]
                chave = campos[9]
                dt_doc = formatar_data_sped(campos[10])
                v_doc = float_sped(campos[12])

                tipo_operacao = "ENTRADA" if ind_oper == "0" else "SAIDA"
                nota_tem_c170 = False

                if cod_sit not in ("00", "01", "06", "07", "08"):
                    nota_atual = None
                    continue
                if (tipo_operacao == "ENTRADA" and not importar_entradas) or (tipo_operacao == "SAIDA" and not importar_saidas):
                    nota_atual = None
                    continue

                chave_final = chave if chave else f"SPED_{cnpj_empresa}_{modelo}_{serie}_{numero}_{cod_part}"
                part_cnpj = mapa_participantes.get(cod_part, cod_part)

                cursor.execute("SELECT 1 FROM notas_fiscais WHERE chave_acesso = ?", (chave_final,))
                if cursor.fetchone():
                    nota_atual = None
                    continue

                cursor.execute("""
                INSERT INTO notas_fiscais (
                    chave_acesso, empresa_cnpj, tipo_operacao, modelo, numero, serie,
                    data_emissao, participante_cnpj, valor_total,
                    usuario_importacao_id, data_importacao, usuario_alteracao_id, data_alteracao
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                """, (
                    chave_final, cnpj_empresa, tipo_operacao, modelo, numero, serie,
                    dt_doc, part_cnpj, v_doc, usuario['id'], momento_importacao
                ))

                nota_atual = chave_final
                qtd_notas += 1

            elif registro == "C170" and nota_atual:
                nota_tem_c170 = True
                num_item = int(campos[2])
                cod_item = campos[3]
                v_item = float_sped(campos[7])
                cst_icms = campos[10]
                cfop = campos[11]
                v_bc_icms = float_sped(campos[13])
                p_icms = float_sped(campos[14])
                v_icms = float_sped(campos[15])
                cst_pis = campos[25] if len(campos) > 25 else ""
                v_pis = float_sped(campos[30]) if len(campos) > 30 else 0.0
                cst_cofins = campos[31] if len(campos) > 31 else ""
                v_cofins = float_sped(campos[36]) if len(campos) > 36 else 0.0

                cursor.execute("""
                INSERT INTO notas_itens (
                    chave_acesso, num_item, codigo_produto, cfop_xml, cfop_escriturado,
                    cst_icms, v_prod, v_bc_icms, p_icms, v_icms, cst_pis, v_pis, cst_cofins, v_cofins,
                    usuario_importacao_id, data_importacao, usuario_alteracao_id, data_alteracao
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                """, (
                    nota_atual, num_item, cod_item, cfop, cfop,
                    cst_icms, v_item, v_bc_icms, p_icms, v_icms, cst_pis, v_pis, cst_cofins, v_cofins,
                    usuario['id'], momento_importacao
                ))

            elif registro == "C190" and nota_atual and not nota_tem_c170:
                cst_icms = campos[2]
                cfop = campos[3]
                p_icms = float_sped(campos[4])
                v_opr = float_sped(campos[5])
                v_bc_icms = float_sped(campos[6])
                v_icms = float_sped(campos[7])

                cursor.execute("""
                INSERT INTO notas_itens (
                    chave_acesso, num_item, codigo_produto, cfop_xml, cfop_escriturado,
                    cst_icms, v_prod, v_bc_icms, p_icms, v_icms, cst_pis, v_pis, cst_cofins, v_cofins,
                    usuario_importacao_id, data_importacao, usuario_alteracao_id, data_alteracao
                ) VALUES (?, 0, 'ANALITICO_C190', ?, ?, ?, ?, ?, ?, ?, '', 0.0, '', 0.0, ?, ?, NULL, NULL)
                """, (
                    nota_atual, cfop, cfop, cst_icms, v_opr, v_bc_icms, p_icms, v_icms,
                    usuario['id'], momento_importacao
                ))

    conn.commit()
    conn.close()
    return qtd_part, qtd_prod, qtd_notas
