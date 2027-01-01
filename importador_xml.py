import os
import xml.etree.ElementTree as ET
from banco import (
    conectar, inicializar_banco, validar_usuario_ativo,
    obter_empresa_ativa, limpar_numeros, agora_str, notificar_alteracao_banco
)


NS = {'nfe': 'http://portalfiscal.inf.br'}

def texto_tag(elemento, caminho, padrao=''):
    if elemento is None:
        return padrao
    achado = elemento.find(caminho, NS)
    if achado is not None and achado.text:
        return achado.text.strip()
    return padrao

def float_tag(elemento, caminho):
    val = texto_tag(elemento, caminho, '0')
    try:
        return float(val.replace(',', '.'))
    except ValueError:
        return 0.0

def sugerir_cfop_entrada(cfop_xml, uf_emitente, uf_empresa, finalidade):
    prefixo = '1' if uf_emitente == uf_empresa else '2'
    if finalidade == 'USO_CONSUMO':
        return f"{prefixo}556"
    if finalidade == 'ATIVO_IMOBILIZADO':
        return f"{prefixo}551"
    if cfop_xml in ('5401', '5403', '5405', '6401', '6403', '6404'):
        return f"{prefixo}403"
    if cfop_xml.startswith(('5', '6')):
        return prefixo + cfop_xml[1:]
    return f"{prefixo}102"

def importar_arquivos_upload(
    lista_arquivos, codigo_empresa_ativa, usuario_id,
    tipo_desejado="ENTRADA", verificar_xml=True, competencia_filtro=None, finalidade="REVENDA"
):
    """Importa arquivos XML de NF-e/NFC-e com travas opcionais e log detalhado motivo a motivo."""
    inicializar_banco()
    validar_usuario_ativo(usuario_id)
    empresa = obter_empresa_ativa(codigo_empresa_ativa)
    if not empresa:
        raise ValueError(f"Empresa código '{codigo_empresa_ativa}' não encontrada.")

    cnpj_empresa = empresa['cnpj']
    uf_empresa = empresa['uf']
    agora = agora_str()

    conn = conectar()
    cursor = conn.cursor()
    importados, ignorados, duplicados = 0, 0, 0
    logs = []

    for arquivo in lista_arquivos:
        caminho_ou_stream = getattr(arquivo, "name", arquivo)
        nome_arq = os.path.basename(str(caminho_ou_stream))
        try:
            raiz = ET.parse(arquivo).getroot()
            inf_nfe = raiz.find('.//nfe:infNFe', NS)
            if inf_nfe is None:
                ignorados += 1
                logs.append(f"⚠️ [IGNORADO - XML Inválido] {nome_arq}: Estrutura NF-e/NFC-e não encontrada.")
                continue

            chave = limpar_numeros(inf_nfe.attrib.get('Id', ''))
            tp_nf = texto_tag(inf_nfe, 'nfe:ide/nfe:tpNF')
            modelo = texto_tag(inf_nfe, 'nfe:ide/nfe:mod', '55')
            numero = texto_tag(inf_nfe, 'nfe:ide/nfe:nNF')
            serie = texto_tag(inf_nfe, 'nfe:ide/nfe:serie', '1')
            dh_emi = texto_tag(inf_nfe, 'nfe:ide/nfe:dhEmi') or texto_tag(inf_nfe, 'nfe:ide/nfe:dEmi')
            data_emissao = dh_emi[:10] if len(dh_emi) >= 10 else ""

            cnpj_emit = limpar_numeros(texto_tag(inf_nfe, 'nfe:emit/nfe:CNPJ') or texto_tag(inf_nfe, 'nfe:emit/nfe:CPF'))
            nome_emit = texto_tag(inf_nfe, 'nfe:emit/nfe:xNome')
            uf_emit = texto_tag(inf_nfe, 'nfe:emit/nfe:enderEmit/nfe:UF')
            ie_emit = limpar_numeros(texto_tag(inf_nfe, 'nfe:emit/nfe:IE'))
            mun_emit = limpar_numeros(texto_tag(inf_nfe, 'nfe:emit/nfe:enderEmit/nfe:cMun'))

            cnpj_dest = limpar_numeros(texto_tag(inf_nfe, 'nfe:dest/nfe:CNPJ') or texto_tag(inf_nfe, 'nfe:dest/nfe:CPF'))
            nome_dest = texto_tag(inf_nfe, 'nfe:dest/nfe:xNome', 'CONSUMIDOR FINAL')
            uf_dest = texto_tag(inf_nfe, 'nfe:dest/nfe:enderDest/nfe:UF', uf_empresa)
            ie_dest = limpar_numeros(texto_tag(inf_nfe, 'nfe:dest/nfe:IE'))
            mun_dest = limpar_numeros(texto_tag(inf_nfe, 'nfe:dest/nfe:enderDest/nfe:cMun'))

            # Determina se a operação real é ENTRADA ou SAIDA para a empresa ativa
            if cnpj_emit == cnpj_empresa and tp_nf == '1':
                operacao_nota = 'SAIDA'
            elif cnpj_dest == cnpj_empresa or tp_nf == '0':
                operacao_nota = 'ENTRADA'
            else:
                operacao_nota = tipo_desejado

            # 1. Trava opcional de Empresa e Operação (Entrada / Saída)
            if verificar_xml:
                if tipo_desejado == 'ENTRADA' and cnpj_dest != cnpj_empresa:
                    ignorados += 1
                    logs.append(f"🚫 [BLOQUEADA - Empresa Divergente] {nome_arq}: NF {numero} destinada a {cnpj_dest} ≠ {cnpj_empresa}")
                    continue
                if tipo_desejado == 'SAIDA' and cnpj_emit != cnpj_empresa:
                    ignorados += 1
                    logs.append(f"🚫 [BLOQUEADA - Empresa Divergente] {nome_arq}: NF {numero} emitida por {cnpj_emit} ≠ {cnpj_empresa}")
                    continue
                if operacao_nota != tipo_desejado:
                    ignorados += 1
                    logs.append(f"🚫 [BLOQUEADA - Operação Divergente] {nome_arq}: Aba {tipo_desejado} selecionada, mas NF {numero} é {operacao_nota}")
                    continue

            # 2. Trava opcional de Competência (Período)
            if competencia_filtro and competencia_filtro != "Todas" and data_emissao[:7] != competencia_filtro:
                ignorados += 1
                logs.append(f"📅 [IGNORADA - Fora do Período {competencia_filtro}] {nome_arq}: NF {numero} emitida em {data_emissao}")
                continue

            # 3. Trava de Duplicidade
            if cursor.execute("SELECT 1 FROM notas_fiscais WHERE chave_acesso = ?", (chave,)).fetchone():
                duplicados += 1
                logs.append(f"⏭️ [DUPLICADA] {nome_arq}: NF {numero} (Chave {chave[:12]}...) já consta no banco")
                continue

            valor_total = float_tag(inf_nfe, 'nfe:total/nfe:ICMSTot/nfe:vNF')

            if operacao_nota == 'ENTRADA':
                part_doc, part_nome, part_uf, part_ie, part_mun = cnpj_emit, nome_emit, uf_emit, ie_emit, mun_emit
            else:
                part_doc, part_nome, part_uf, part_ie, part_mun = cnpj_dest, nome_dest, uf_dest, ie_dest, mun_dest

            if part_doc:
                cursor.execute("""
                INSERT INTO participantes (empresa_cnpj, cnpj_cpf, nome, uf, cod_mun)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(empresa_cnpj, cnpj_cpf) DO UPDATE SET
                    nome = excluded.nome,
                    uf = COALESCE(NULLIF(excluded.uf, ''), participantes.uf),
                    cod_mun = COALESCE(NULLIF(excluded.cod_mun, ''), participantes.cod_mun)
                """, (cnpj_empresa, part_doc, part_nome, part_uf, part_mun))

            cursor.execute("""
            INSERT INTO notas_fiscais (
                chave_acesso, empresa_cnpj, tipo_operacao, modelo, numero, serie,
                data_emissao, participante_cnpj, valor_total, cod_sit,
                usuario_importacao_id, data_importacao
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '00', ?, ?)
            """, (chave, cnpj_empresa, operacao_nota, modelo, numero, serie, data_emissao, part_doc, valor_total, usuario_id, agora))

            for det in inf_nfe.findall('nfe:det', NS):
                num_item = int(det.attrib.get('nItem', 1))
                prod = det.find('nfe:prod', NS)
                cod_prod = texto_tag(prod, 'nfe:cProd')
                desc_prod = texto_tag(prod, 'nfe:xProd')
                ncm = limpar_numeros(texto_tag(prod, 'nfe:NCM'))
                cest = limpar_numeros(texto_tag(prod, 'nfe:CEST'))
                cfop_xml = texto_tag(prod, 'nfe:CFOP')
                qtd = float_tag(prod, 'nfe:qCom') or 1.0
                v_prod = float_tag(prod, 'nfe:vProd')

                cfop_final = sugerir_cfop_entrada(cfop_xml, uf_emit, uf_empresa, finalidade) if operacao_nota == 'ENTRADA' else cfop_xml

                icms_grp = det.find('.//nfe:ICMS/*', NS)
                orig = texto_tag(icms_grp, 'nfe:orig', '0')
                cst_ou_csosn = texto_tag(icms_grp, 'nfe:CST') or texto_tag(icms_grp, 'nfe:CSOSN', '00')
                cst_icms = f"{orig}{cst_ou_csosn}" if len(cst_ou_csosn) == 2 else cst_ou_csosn
                v_bc_icms = float_tag(icms_grp, 'nfe:vBC')
                p_icms = float_tag(icms_grp, 'nfe:pICMS')
                v_icms = float_tag(icms_grp, 'nfe:vICMS')

                pis_grp = det.find('.//nfe:PIS/*', NS)
                cst_pis = texto_tag(pis_grp, 'nfe:CST', '01')
                v_bc_pis = float_tag(pis_grp, 'nfe:vBC')
                p_pis = float_tag(pis_grp, 'nfe:pPIS')
                v_pis = float_tag(pis_grp, 'nfe:vPIS')

                cof_grp = det.find('.//nfe:COFINS/*', NS)
                cst_cof = texto_tag(cof_grp, 'nfe:CST', '01')
                v_bc_cof = float_tag(cof_grp, 'nfe:vBC')
                p_cof = float_tag(cof_grp, 'nfe:pCOFINS')
                v_cof = float_tag(cof_grp, 'nfe:vCOFINS')

                cursor.execute("""
                INSERT OR IGNORE INTO produtos (empresa_cnpj, codigo_produto, descricao, ncm, cest)
                VALUES (?, ?, ?, ?, ?)
                """, (cnpj_empresa, cod_prod, desc_prod, ncm, cest))

                cursor.execute("""
                INSERT INTO notas_itens (
                    chave_acesso, num_item, codigo_produto, cfop_escriturado, cst_icms,
                    quantidade, v_prod, v_bc_icms, p_icms, v_icms,
                    cst_pis, v_bc_pis, p_pis, v_pis,
                    cst_cofins, v_bc_cofins, p_cofins, v_cofins
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    chave, num_item, cod_prod, cfop_final, cst_icms,
                    qtd, v_prod, v_bc_icms, p_icms, v_icms,
                    cst_pis, v_bc_pis, p_pis, v_pis,
                    cst_cof, v_bc_cof, p_cof, v_cof

                ))

            importados += 1
            logs.append(f"✅ [IMPORTADA - {operacao_nota}] {nome_arq}: NF {numero} | Emissão {data_emissao} | R$ {valor_total:.2f}")

        except Exception as ex:
            ignorados += 1
            logs.append(f"❌ [ERRO] {nome_arq}: {ex}")

    if importados > 0:
        notificar_alteracao_banco(conn)
    conn.commit()
    conn.close()
    return importados, ignorados, duplicados, logs
