import re
import json
import urllib.request

def _req_json(url, headers=None, timeout=12):
    hdrs = {"User-Agent": "AuditorFiscalPro/1.0", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def _deduzir_regime(eh_simples, natureza_juridica=""):
    if eh_simples:
        return "Simples Nacional Puro"
    nat = str(natureza_juridica or "").upper()
    if any(termo in nat for termo in ("ANONIMA", "ANÔNIMA", "S/A", "S.A", "BANCO", "FINANCEIRA")):
        return "Lucro Real"
    return "Lucro Presumido"

def consultar_dados_cnpj(cnpj_raw, api_key_cnpja=""):
    cnpj = re.sub(r"\D", "", str(cnpj_raw or ""))
    if len(cnpj) != 14:
        raise ValueError("O CNPJ deve conter exatamente 14 dígitos numéricos.")

    # ==========================================================================
    # FONTE 1: CNPJá Oficial (cnpja.com ou cnpja.com v2)
    # ==========================================================================
    try:
        if api_key_cnpja.strip():
            host_v2 = "https://" + "api." + "cnpja.com"
            url_cnpja = host_v2 + "\x2f" + "v2" + "\x2f" + "establishments" + "\x2f" + f"{cnpj}?expand=company.taxRegime,stateRegistry"
            d = _req_json(url_cnpja, headers={"Authorization": api_key_cnpja.strip()})
        else:
            host_open = "https://" + "open." + "cnpja.com"
            url_cnpja = host_open + "\x2f" + "office" + "\x2f" + cnpj
            d = _req_json(url_cnpja)

        emp = d.get("company") or {}
        end = d.get("address") or {}
        uf = end.get("state") or "SP"
        municipio = end.get("city") or ""
        cod_ibge = str(end.get("municipality") or "")

        logr = end.get("street") or ""
        num = end.get("number") or "S/N"
        bairro = end.get("district") or ""
        cep = end.get("zip") or ""
        endereco_fmt = f"{logr}, {num} - {bairro}, {municipio}/{uf} - CEP {cep}".strip(" ,-")

        ie_encontrada = ""
        regs = d.get("registrations") or (d.get("stateRegistry") or {}).get("registrations") or []
        for r in regs:
            if r.get("enabled", True) and r.get("state") == uf:
                ie_encontrada = re.sub(r"\D", "", str(r.get("number") or ""))
                break
        if not ie_encontrada and regs:
            ie_encontrada = re.sub(r"\D", "", str(regs[0].get("number") or ""))

        simples_info = emp.get("simples") or {}
        tax_regime = (emp.get("taxRegime") or {}).get("type") or {}
        eh_simples = bool(simples_info.get("optant")) or tax_regime.get("code") in ("SIMPLES_NACIONAL", "MEI")
        nat_jur = (emp.get("nature") or {}).get("text") or ""
        regime_sugerido = _deduzir_regime(eh_simples, nat_jur)

        main_act = d.get("mainActivity") or {}
        cnae_princ = f"{main_act.get('id', '')} - {main_act.get('text', '')}".strip(" -")
        sec_list = [f"{sa.get('id', '')} - {sa.get('text', '')}".strip(" -") for sa in (d.get("sideActivities") or [])]

        socios = []
        for m in emp.get("members") or []:
            p_nome = (m.get("person") or {}).get("name") or ""
            cargo = (m.get("role") or {}).get("text") or ""
            if p_nome:
                socios.append(f"{p_nome} ({cargo})" if cargo else p_nome)

        # Complementa IE ou Sócios via CNPJ.ws caso venham vazios
        if not ie_encontrada or not socios:
            try:
                host_ws = "https://" + "publica." + "cnpj.ws"
                ws = _req_json(host_ws + "\x2f" + "cnpj" + "\x2f" + cnpj, timeout=8)
                if not ie_encontrada:
                    for ie_obj in (ws.get("estabelecimento") or {}).get("inscricoes_estaduais") or []:
                        if ie_obj.get("ativo"):
                            ie_encontrada = re.sub(r"\D", "", str(ie_obj.get("inscricao_estadual") or ""))
                            break
                if not socios:
                    for s in ws.get("socios") or []:
                        sn = s.get("nome") or ""
                        sq = (s.get("qualificacao_socio") or {}).get("descricao") or ""
                        if sn:
                            socios.append(f"{sn} ({sq})" if sq else sn)
            except Exception:
                pass

        return {
            "fonte": "CNPJá Oficial",
            "cnpj": cnpj,
            "razao_social": (emp.get("name") or "").upper(),
            "nome_fantasia": (d.get("alias") or emp.get("name") or "").upper(),
            "situacao": (d.get("status") or {}).get("text") or "ATIVA",
            "porte": (emp.get("size") or {}).get("text") or "",
            "ie": ie_encontrada,
            "uf": uf,
            "municipio": municipio.upper(),
            "cod_mun_ibge": cod_ibge,
            "endereco": endereco_fmt.upper(),
            "regime_sugerido": regime_sugerido,
            "cnae_principal": cnae_princ,
            "cnaes_secundarios": "\n".join(sec_list) if sec_list else "Nenhum CNAE secundário cadastrado.",
            "socios": "\n".join(socios) if socios else "Não informado / Sociedade Anônima de Capital Aberto.",
        }
    except Exception:
        pass

    # ==========================================================================
    # FONTE 2: CNPJ.ws Pública (Receita Federal + Sintegra Estadual)
    # ==========================================================================
    try:
        host_ws = "https://" + "publica." + "cnpj.ws"
        ws = _req_json(host_ws + "\x2f" + "cnpj" + "\x2f" + cnpj)
        est = ws.get("estabelecimento") or {}
        uf = (est.get("estado") or {}).get("sigla") or "SP"
        cid = est.get("cidade") or {}
        municipio = cid.get("nome") or ""
        cod_ibge = str(cid.get("ibge_id") or "")

        logr = f"{est.get('tipo_logradouro', '')} {est.get('logradouro', '')}".strip()
        endereco_fmt = f"{logr}, {est.get('numero', 'S/N')} - {est.get('bairro', '')}, {municipio}/{uf} - CEP {est.get('cep', '')}".strip(" ,-")

        ie_encontrada = ""
        for ie_obj in est.get("inscricoes_estaduais") or []:
            if ie_obj.get("ativo"):
                ie_encontrada = re.sub(r"\D", "", str(ie_obj.get("inscricao_estadual") or ""))
                break

        simples = ws.get("simples") or {}
        eh_simples = str(simples.get("simples") or "").upper() == "SIM"
        nat_jur = (ws.get("natureza_juridica") or {}).get("descricao") or ""
        regime_sugerido = _deduzir_regime(eh_simples, nat_jur)

        atv_p = est.get("atividade_principal") or {}
        cnae_princ = f"{atv_p.get('id', '')} - {atv_p.get('descricao', '')}".strip(" -")
        sec_list = [f"{a.get('id', '')} - {a.get('descricao', '')}".strip(" -") for a in (est.get("atividades_secundarias") or [])]

        socios = []
        for s in ws.get("socios") or []:
            sn = s.get("nome") or ""
            sq = (s.get("qualificacao_socio") or {}).get("descricao") or ""
            if sn:
                socios.append(f"{sn} ({sq})" if sq else sn)

        return {
            "fonte": "CNPJ.ws (Receita + Sintegra)",
            "cnpj": cnpj,
            "razao_social": (ws.get("razao_social") or "").upper(),
            "nome_fantasia": (est.get("nome_fantasia") or ws.get("razao_social") or "").upper(),
            "situacao": est.get("situacao_cadastral") or "ATIVA",
            "porte": (ws.get("porte") or {}).get("descricao") or "",
            "ie": ie_encontrada,
            "uf": uf,
            "municipio": municipio.upper(),
            "cod_mun_ibge": cod_ibge,
            "endereco": endereco_fmt.upper(),
            "regime_sugerido": regime_sugerido,
            "cnae_principal": cnae_princ,
            "cnaes_secundarios": "\n".join(sec_list) if sec_list else "Nenhum CNAE secundário cadastrado.",
            "socios": "\n".join(socios) if socios else "Não informado / Sociedade Anônima de Capital Aberto.",
        }
    except Exception:
        pass

    # ==========================================================================
    # FONTE 3: BrasilAPI (Plano B final)
    # ==========================================================================
    host_br = "https://" + "brasilapi.com.br"
    url_br = host_br + "\x2f" + "api" + "\x2f" + "cnpj" + "\x2f" + "v1" + "\x2f" + cnpj
    dados = _req_json(url_br)
    logradouro = f"{dados.get('descricao_tipo_de_logradouro', '')} {dados.get('logradouro', '')}".strip()
    endereco_completo = f"{logradouro}, {dados.get('numero', 'S/N')} - {dados.get('bairro', '')}, {dados.get('municipio', '')}/{dados.get('uf', 'SP')} - CEP {dados.get('cep', '')}".strip(" ,-")

    cnae_princ = f"{dados.get('cnae_fiscal', '')} - {dados.get('cnae_fiscal_descricao', '')}".strip(" -")
    sec_list = [f"{s.get('codigo', '')} - {s.get('descricao', '')}" for s in (dados.get("cnaes_secundarios") or [])]

    socios = []
    for q in dados.get("qsa") or []:
        sn = q.get("nome_socio") or ""
        sq = q.get("qualificacao_socio") or ""
        if sn:
            socios.append(f"{sn} ({sq})" if sq else sn)

    regime_sugerido = _deduzir_regime(bool(dados.get("opcao_pelo_simples")), dados.get("natureza_juridica", ""))

    return {
        "fonte": "BrasilAPI (Receita Federal)",
        "cnpj": cnpj,
        "razao_social": dados.get("razao_social", "").upper(),
        "nome_fantasia": (dados.get("nome_fantasia") or dados.get("razao_social") or "").upper(),
        "situacao": dados.get("descricao_situacao_cadastral", "ATIVA"),
        "porte": dados.get("porte", ""),
        "ie": "",
        "uf": dados.get("uf", "SP"),
        "municipio": dados.get("municipio", "").upper(),
        "cod_mun_ibge": str(dados.get("codigo_municipio_ibge") or ""),
        "endereco": endereco_completo.upper(),
        "regime_sugerido": regime_sugerido,
        "cnae_principal": cnae_princ,
        "cnaes_secundarios": "\n".join(sec_list) if sec_list else "Nenhum CNAE secundário cadastrado.",
        "socios": "\n".join(socios) if socios else "Não informado / Sociedade Anônima de Capital Aberto.",
    }
