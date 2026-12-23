import os
import xml.etree.ElementTree as ET
from banco import conectar, obter_empresa_ativa, validar_usuario_ativo, agora_str

NS = {'nfe': 'http://portalfiscal.inf.br'}

def texto_tag(elemento, caminho, padrao=""):
    if elemento is None:
        return padrao
    tag = elemento.find(caminho, NS)
    return tag.text.strip() if tag is not None and tag.text else padrao

def valor_tag(elemento, caminho):
    txt = texto_tag(elemento, caminho, "0.0")
    try:
        return float(txt)
    except ValueError:
        return 0.0

def sugerir_cfop_entrada(cfop_xml, uf_emitente, uf_empresa, finalidade):
    if not cfop_xml or len(cfop_xml) != 4:
        return cfop_xml
    prefixo = "1" if uf_emitente == uf_empresa else "2"
    if finalidade == "USO_CONSUMO":
        return f"{prefixo}407" if cfop_xml[1] == "4" else f"{prefixo}556"
    elif finalidade == "ATIVO_IMOBILIZADO":
        return f"{prefixo}406" if cfop_xml[1] == "4" else f"{prefixo}551"
    else:
        return prefixo + cfop_xml[1:]

def importar_arquivos_upload(lista_arquivos, codigo_empresa_ativa, usuario_id, tipo_desejado, verificar_xml=True):
    """Importa arquivos XML enviados pela interface desktop ou web."""
    usuario = validar_usuario_ativo(usuario_id)
    empresa = obter_empresa_ativa(codigo_empresa_ativa)
    cnpj_empresa = empresa['cnpj']
    uf_empresa = empresa['uf']

    conn = conectar()
    cursor = conn.cursor()
    importados, ignorados, duplicados = 0, 0, 0
    logs = []

    for arquivo in lista_arquivos:
        nome_arq = os.path.basename(arquivo.name)
        try:
            raiz = ET.parse(arquivo).getroot()
            inf_nfe = raiz.find('.//nfe:infNFe', NS)
            if inf_nfe is None:
                ignorados += 1
                logs.append(f"[IGNORADO] {nome_arq}: Estrutura XML inválida.")
                continue

            chave = inf_nfe.attrib.get('Id', '').replace('NFe', '')
            tp_nf = texto_tag(inf_nfe, 'nfe:ide/nfe:tpNF')
            modelo = texto_tag(inf_nfe, 'nfe:ide/nfe:mod')
            numero = texto_tag(inf_nfe, 'nfe:ide/nfe:nNF')
            serie = texto_tag(inf_nfe, 'nfe:ide/nfe:serie')
            dh_emi = texto_tag(inf_nfe, 'nfe:ide/nfe:dhEmi')[:10]

            cnpj_emit = texto_tag(inf_nfe, 'nfe:emit/nfe:CNPJ') or texto_tag(inf_nfe, 'nfe:emit/nfe:CPF')
            nome_emit = texto_tag(inf_nfe, 'nfe:emit/nfe:xNome')
            uf_emit = texto_tag(inf_nfe, 'nfe:emit/nfe:enderEmit/nfe:UF')
            ie_emit = texto_tag(inf_nfe, 'nfe:emit/nfe:IE')

            cnpj_dest = texto_tag(inf_nfe, 'nfe:dest/nfe:CNPJ') or texto_tag(inf_nfe, 'nfe:dest/nfe:CPF')
            nome_dest = texto_tag(inf_nfe, 'nfe:dest/nfe:xNome')
            uf_dest = texto_tag(inf_nfe, 'nfe:dest/nfe:enderDest/nfe:UF')
            ie_dest = texto_tag(inf_nfe, 'nfe:dest/nfe:IE')

            if verificar_xml:
                if tipo_desejado == "ENTRADA":
                    eh_compra = (cnpj_emit != cnpj_empresa and cnpj_dest == cnpj_empresa)
                    eh_entrada_propria = (cnpj_emit == cnpj_empresa and tp_nf == "0")
                    if not (eh_compra or eh_entrada_propria):
                        ignorados += 1
                        logs.append(f"[IGNORADO] {nome_arq}: Não pertence às Entradas de {cnpj_empresa}.")
                        continue
                elif tipo_desejado == "SAIDA":
                    eh_saida = (cnpj_emit == cnpj_empresa and tp_nf == "1")
                    if not eh_saida:
                        ignorados += 1
                        logs.append(f"[IGNORADO] {nome_arq}: Não pertence às Saídas de {cnpj_empresa}.")
                        continue

            cursor.execute("SELECT 1 FROM notas_fiscais WHERE chave_acesso = ?", (chave,))
            if cursor.fetchone():
                duplicados += 1
                continue

            if tipo_desejado == "ENTRADA" and cnpj_emit != cnpj_empresa:
                part_cnpj, part_nome, part_uf, part_ie = cnpj_emit, nome_emit, uf_emit, ie_emit
            else:
                part_cnpj, part_nome, part_uf, part_ie = cnpj_dest, nome_dest, uf_dest, ie_dest

            if part_cnpj:
                cursor.execute("""
                INSERT OR IGNORE INTO participantes (empresa_cnpj, cnpj_cpf, nome, uf, ie)
                VALUES (?, ?, ?, ?, ?)
                """, (cnpj_empresa, part_cnpj, part_nome, part_uf, part_ie))

            v_total_nf = valor_tag(inf_nfe, 'nfe:total/nfe:ICMSTot/nfe:vNF')
            momento = agora_str()

            cursor.execute("""
            INSERT INTO notas_fiscais (
                chave_acesso, empresa_cnpj, tipo_operacao, modelo, numero, serie,
                data_emissao, participante_cnpj, valor_total,
                usuario_importacao_id, data_importacao, usuario_alteracao_id, data_alteracao
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
            """, (
                chave, cnpj_empresa, tipo_desejado, modelo, numero, serie,
                dh_emi, part_cnpj, v_total_nf, usuario['id'], momento
            ))

            for det in inf_nfe.findall('nfe:det', NS):
                num_item = int(det.attrib.get('nItem', 0))
                cod_prod = texto_tag(det, 'nfe:prod/nfe:cProd')
                desc_prod = texto_tag(det, 'nfe:prod/nfe:xProd')
                ncm = texto_tag(det, 'nfe:prod/nfe:NCM')
                cfop_xml = texto_tag(det, 'nfe:prod/nfe:CFOP')
                v_prod = valor_tag(det, 'nfe:prod/nfe:vProd')

                dono_cod_prod = part_cnpj if (tipo_desejado == "ENTRADA" and part_cnpj) else cnpj_empresa

                cursor.execute("""
                INSERT OR IGNORE INTO produtos (empresa_cnpj, participante_cnpj, codigo_produto, descricao, ncm)
                VALUES (?, ?, ?, ?, ?)
                """, (cnpj_empresa, dono_cod_prod, cod_prod, desc_prod, ncm))

                cursor.execute("""
                SELECT finalidade FROM produtos
                WHERE empresa_cnpj = ? AND participante_cnpj = ? AND codigo_produto = ?
                """, (cnpj_empresa, dono_cod_prod, cod_prod))
                finalidade = cursor.fetchone()['finalidade']

                cfop_escriturado = (
                    sugerir_cfop_entrada(cfop_xml, part_uf, uf_empresa, finalidade)
                    if tipo_desejado == "ENTRADA" else cfop_xml
                )

                cst_icms = texto_tag(det, './/nfe:ICMS//nfe:CST') or texto_tag(det, './/nfe:ICMS//nfe:CSOSN')
                v_bc_icms = valor_tag(det, './/nfe:ICMS//nfe:vBC')
                p_icms = valor_tag(det, './/nfe:ICMS//nfe:pICMS')
                v_icms = valor_tag(det, './/nfe:ICMS//nfe:vICMS')

                cst_pis = texto_tag(det, './/nfe:PIS//nfe:CST')
                v_pis = valor_tag(det, './/nfe:PIS//nfe:vPIS')

                cst_cofins = texto_tag(det, './/nfe:COFINS//nfe:CST')
                v_cofins = valor_tag(det, './/nfe:COFINS//nfe:vCOFINS')

                cursor.execute("""
                INSERT INTO notas_itens (
                    chave_acesso, num_item, codigo_produto, cfop_xml, cfop_escriturado,
                    cst_icms, v_prod, v_bc_icms, p_icms, v_icms, cst_pis, v_pis, cst_cofins, v_cofins,
                    usuario_importacao_id, data_importacao, usuario_alteracao_id, data_alteracao
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                """, (
                    chave, num_item, cod_prod, cfop_xml, cfop_escriturado,
                    cst_icms, v_prod, v_bc_icms, p_icms, v_icms, cst_pis, v_pis, cst_cofins, v_cofins,
                    usuario['id'], momento
                ))

            importados += 1
        except Exception as erro:
            ignorados += 1
            logs.append(f"[ERRO] {nome_arq}: {erro}")

    conn.commit()
    conn.close()
    return importados, duplicados, ignorados, logs
