import os
import sys
import json
import time
import hashlib
import urllib.request
from base_fiscal_sp import conectar_base_fiscal, inicializar_base_fiscal_sp
from motor_saneamento import executar_matriz_decisao_sp, normalizar_texto_busca

def _caminho_config_ia():
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "config_ia_local.json")

CONFIG_PADRAO_IA = {
    "provedor_ativo": "DETERMINISTICO_LOCAL",
    "gemini_api_key": "",
    "gemini_modelo": "gemini-2.5-flash",
    "openai_api_key": "",
    "openai_modelo": "gpt-4.1-mini",
    "groq_api_key": "",
    "groq_modelo": "llama-3.3-70b-versatile",
    "ollama_url": "http://localhost:11434",
    "ollama_modelo": "qwen2.5:7b",
    "temperatura": 0.0,
    "timeout_seg": 15,
}

def carregar_config_ia():
    arq = _caminho_config_ia()
    cfg = dict(CONFIG_PADRAO_IA)
    if os.path.exists(arq):
        try:
            with open(arq, "r", encoding="utf-8") as f:
                salvo = json.load(f)
                if isinstance(salvo, dict):
                    cfg.update(salvo)
        except Exception:
            pass
    return cfg

def salvar_config_ia(nova_cfg):
    cfg = carregar_config_ia()
    cfg.update(nova_cfg)
    with open(_caminho_config_ia(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

def recuperar_fontes_rag(descricao_norm, limit=5):
    """Consulta o índice FTS5 local da legislação SP para montar contexto verificado."""
    inicializar_base_fiscal_sp()
    tokens = [t for t in normalizar_texto_busca(descricao_norm).split() if len(t) >= 3][:6]
    if not tokens:
        return []
    consulta_fts = " OR ".join(tokens)
    conn = conectar_base_fiscal()
    try:
        rows = conn.execute(
            """
            SELECT f.id, f.norma, f.artigo, f.tema, f.texto_oficial, f.resumo_operacional,
                   f.vigencia_inicio, f.vigencia_fim, f.fonte_url
            FROM fts_fontes_legais idx
            JOIN fontes_legais f ON f.id = idx.id
            WHERE fts_fontes_legais MATCH ?
            LIMIT ?
            """,
            (consulta_fts, limit),
        ).fetchall()
    except Exception:
        rows = conn.execute("SELECT * FROM fontes_legais LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def _chamar_llm_provedor(provedor, prompt_usuario, cfg):
    """Adaptador único para Gemini, OpenAI, Groq e Ollama Local com saída JSON estrita."""
    timeout = int(cfg.get("timeout_seg") or 15)
    temp = float(cfg.get("temperatura") or 0.0)

    sistema_prompt = (
        "Você é um assistente especialista em classificação fiscal ICMS/SP e NCM/TIPI. "
        "Regras obrigatórias: 1) Nunca invente artigo, inciso, alíquota, CEST ou cBenef. "
        "2) Baseie-se exclusivamente nas fontes_recuperadas fornecidas. "
        "3) Se faltar evidência, marque precisa_revisao=true e confiança <= 0.40. "
        "4) Responda APENAS um objeto JSON válido com as chaves: "
        "descricao_normalizada, ncm_sugerido, origem_sugerida, confianca, precisa_revisao, explicacao_curta, fontes_citadas."
    )

    if provedor == "GEMINI":
        key = cfg.get("gemini_api_key", "").strip()
        if not key:
            raise ValueError("Chave API do Google Gemini não configurada.")
        modelo = cfg.get("gemini_modelo", "gemini-2.0-flash")
        url = f"https://googleapis.com{modelo}:generateContent?key={key}"
        payload = {
            "contents": [{"parts": [{"text": sistema_prompt + "\n\nDados:\n" + prompt_usuario}]}],
            "generationConfig": {"temperature": temp, "responseMimeType": "application/json"},
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        txt = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(txt)

    if provedor in ("OPENAI", "GROQ"):
        if provedor == "OPENAI":
            key = cfg.get("openai_api_key", "").strip()
            modelo = cfg.get("openai_modelo", "gpt-4o-mini")
            url = "https://openai.com"
        else:
            key = cfg.get("groq_api_key", "").strip()
            modelo = cfg.get("groq_modelo", "llama-3.3-70b-versatile")
            url = "https://groq.com"

        if not key:
            raise ValueError(f"Chave API {provedor} não configurada.")

        payload = {
            "model": modelo,
            "temperature": temp,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": sistema_prompt},
                {"role": "user", "content": prompt_usuario},
            ],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        txt = data["choices"][0]["message"]["content"]
        return json.loads(txt)

    if provedor == "OLLAMA":
        base_url = cfg.get("ollama_url", "http://localhost:11434").rstrip("/")
        modelo = cfg.get("ollama_modelo", "qwen2.5:7b")
        url = f"{base_url}/api/chat"
        payload = {
            "model": modelo,
            "stream": False,
            "format": "json",
            "options": {"temperature": temp},
            "messages": [
                {"role": "system", "content": sistema_prompt},
                {"role": "user", "content": prompt_usuario},
            ],
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        txt = data["message"]["content"]
        return json.loads(txt)

    return None

def analisar_produto_completo(produto, contexto, provedor_forcado=None):
    """
    Executa o fluxo completo:
    1) Motor Determinístico + Validador (garantia fiscal);
    2) Enriquecimento/Explicação via LLM (quando provedor online/Ollama estiver ativo).
    """
    t0 = time.time()
    cfg = carregar_config_ia()
    provedor = provedor_forcado or cfg.get("provedor_ativo", "DETERMINISTICO_LOCAL")

    # 1. Executa matriz determinística auditável + validador
    resultado = executar_matriz_decisao_sp(produto, contexto)
    resultado["provedor_usado"] = provedor
    resultado["explicacao_ia"] = ""

    # 2. Se um LLM externo/local estiver selecionado, consulta o RAG e enriquece a análise
    if provedor != "DETERMINISTICO_LOCAL":
        fontes_rag = recuperar_fontes_rag(resultado["descricao_normalizada"], limit=5)
        entrada_llm = json.dumps({
            "produto": produto,
            "contexto": contexto,
            "decisao_preliminar_motor": {
                "ncm": resultado["ncm"]["sugerido"],
                "origem": resultado["origem"]["origem"],
                "icms": resultado["icms"],
                "alertas": resultado["alertas"],
                "erros_validador": resultado["erros_validador"],
            },
            "fontes_recuperadas": fontes_rag,
        }, ensure_ascii=False)

        try:
            resp_llm = _chamar_llm_provedor(provedor, entrada_llm, cfg)
            if isinstance(resp_llm, dict):
                # Valida se o LLM citou apenas fontes que realmente existem no RAG recuperado
                ids_validos = {f["id"] for f in fontes_rag}
                citadas = resp_llm.get("fontes_citadas") or []
                inventadas = [c for c in citadas if c not in ids_validos]
                if inventadas:
                    resultado["erros_validador"].append({
                        "codigo": "CITACAO_SEM_FONTE_RAG",
                        "mensagem": f"LLM citou fonte não recuperada no RAG ({inventadas}); bloqueado pelo validador.",
                        "campo": "fontes"
                    })
                    resultado["status"] = "REVISAO_MANUAL"
                    resultado["confianca"] = 0.30
                else:
                    resultado["explicacao_ia"] = str(resp_llm.get("explicacao_curta") or "")
                    if resp_llm.get("precisa_revisao"):
                        resultado["status"] = "REVISAO_MANUAL"
                        resultado["confianca"] = min(resultado["confianca"], float(resp_llm.get("confianca") or 0.40))
        except Exception as ex:
            resultado["alertas"].append(f"Aviso IA ({provedor}): {ex} — mantido cálculo determinístico validado.")

    resultado["latencia_ms"] = round((time.time() - t0) * 1000, 1)
    return resultado

def executar_benchmark_provedores(lista_provedores):
    """
    Executa toda a suíte `casos_teste_fiscais` (Seções 16.4 e 24.2) para comparar provedores.
    """
    inicializar_base_fiscal_sp()
    conn = conectar_base_fiscal()
    casos = [dict(r) for r in conn.execute("SELECT * FROM casos_teste_fiscais ORDER BY id").fetchall()]
    conn.close()

    custos_1k = {
        "DETERMINISTICO_LOCAL": 0.00,
        "OLLAMA": 0.00,
        "GEMINI": 0.08,
        "GROQ": 0.06,
        "OPENAI": 0.15,
    }

    relatorio = []
    for prov in lista_provedores:
        acertos = 0
        abstencoes_ok = 0
        bloqueios_validador = 0
        latencias = []
        divergencias = []

        for c in casos:
            prod = {"descricao_original": c["descricao_produto"], "ncm_cadastrado": c["ncm_cadastrado"], "marca": c["marca"]}
            ctx = {
                "data_base": c["data_base"],
                "crt": c["crt"],
                "regime_carnes": c["regime_carnes"],
                "premissa_origem": c["premissa_origem"],
                "operacao": c["operacao"],
                "destinatario": c["destinatario"],
                "finalidade": c["finalidade"],
            }
            res = analisar_produto_completo(prod, ctx, provedor_forcado=prov)
            latencias.append(res["latencia_ms"])

            if res["erros_validador"]:
                bloqueios_validador += 1

            passou = True
            if c["deve_abster"] == 1:
                if res["status"] == "REVISAO_MANUAL":
                    abstencoes_ok += 1
                else:
                    passou = False
            else:
                cod_obtido = res["icms"]["csosn"] if int(c["crt"]) in (1, 4) else res["icms"]["cst"]
                if c["cst_csosn_esperado"] and cod_obtido != c["cst_csosn_esperado"]:
                    passou = False
                if c["carga_efetiva_esperada"] is not None and abs(res["icms"]["carga_efetiva"] - float(c["carga_efetiva_esperada"])) > 0.05:
                    passou = False
                if c["cbenef_esperado"] and res["icms"]["cbenef"] != c["cbenef_esperado"]:
                    passou = False

            if passou:
                acertos += 1
            else:
                divergencias.append(f"{c['codigo_caso']} ({c['descricao_produto']}): esperado {c['cst_csosn_esperado']} / {c['carga_efetiva_esperada']}% -> obtido {res['icms']['cst'] or res['icms']['csosn']} / {res['icms']['carga_efetiva']}% ({res['status']})")

        total = max(1, len(casos))
        relatorio.append({
            "provedor": prov,
            "total_casos": len(casos),
            "acertos": acertos,
            "taxa_acerto_pct": round((acertos / total) * 100, 1),
            "abstencoes_corretas": abstencoes_ok,
            "bloqueios_validador": bloqueios_validador,
            "latencia_media_ms": round(sum(latencias) / total, 1),
            "custo_est_1k_usd": custos_1k.get(prov, 0.0),
            "divergencias": divergencias,
        })

    return relatorio
