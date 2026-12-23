import os
import json
import streamlit as st
import pandas as pd

from banco import (
    inicializar_banco, conectar, cadastrar_usuario, autenticar_usuario,
    cadastrar_empresa, obter_dados_apuracao_mensal, salvar_fechamento_mensal,
    CODIGOS_AJUSTE_ICMS_SP, listar_ajustes_apuracao, adicionar_ajuste_apuracao,
    excluir_ajuste_apuracao, resumo_aliquotas_mes, popular_regras_iniciais_sp,
    alterar_item_nota, excluir_nota_fiscal, agora_str
)
from importador_xml import importar_arquivos_upload
from importador_sped import importar_sped_fiscal
from auditor_regras import PERFIS_EMPRESA, executar_auditoria_entradas
from regras_sp import classificar_produto_por_descricao, _normalizar_texto
from exportador_sped import gerar_efd_icms_ipi, gerar_efd_contribuicoes

st.set_page_config(page_title="Auditor Fiscal Pro • Web", page_icon="📊", layout="wide")

inicializar_banco()
popular_regras_iniciais_sp()

# Garante admin padrão
conn = conectar()
if conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
    cadastrar_usuario("Administrador", "admin", "123")
conn.close()

if "usuario" not in st.session_state:
    st.session_state.usuario = None

# ==============================================================================
# TELA DE LOGIN
# ==============================================================================
if not st.session_state.usuario:
    col1, col2, col3 = st.columns([1, 1.2, 1])
    with col2:
        st.title("📊 AUDITOR FISCAL PRO")
        st.caption("Sistema de Escrita, Auditoria & Inteligência Tributária SP")
        with st.form("form_login"):
            login = st.text_input("Usuário", value="admin")
            senha = st.text_input("Senha", value="123", type="password")
            if st.form_submit_button("Entrar no Sistema", use_container_width=True):
                try:
                    st.session_state.usuario = autenticar_usuario(login, senha)
                    st.rerun()
                except PermissionError as e:
                    st.error(str(e))
    st.stop()

# ==============================================================================
# BARRA LATERAL & SELEÇÃO DE EMPRESA
# ==============================================================================
user = st.session_state.usuario
st.sidebar.title("📊 FISCAL PRO WEB")
st.sidebar.caption(f"👤 Operador: **{user['nome']}** (ID {user['id']})")

conn = conectar()
empresas = [dict(e) for e in conn.execute("SELECT * FROM empresas ORDER BY codigo_interno").fetchall()]
conn.close()

empresa_ativa = None
if empresas:
    opcoes_emp = {f"[{e['codigo_interno']}] {e['razao_social']} ({e['cnpj']})": e for e in empresas}
    escolha_emp = st.sidebar.selectbox("🏢 Empresa Ativa", list(opcoes_emp.keys()))
    empresa_ativa = opcoes_emp[escolha_emp]
else:
    st.sidebar.warning("Cadastre uma empresa primeiro.")

menu = st.sidebar.radio(
    "Navegação",
    [
        "📊 Dashboard & Apuração",
        "📥 Importar XML / SPED",
        "🧾 Auditoria de Notas & Perfil",
        "🏷️ Saneamento de Produtos",
        "📚 Matriz de Regras SP",
        "🔒 Apurações Mensais",
        "📤 Gerar Arquivos SPED",
        "🏢 Cadastro de Empresas",
    ]
)

if st.sidebar.button("Sair / Trocar Operador"):
    st.session_state.usuario = None
    st.rerun()

# ==============================================================================
# 1. DASHBOARD & APURAÇÃO
# ==============================================================================
if menu == "📊 Dashboard & Apuração":
    if not empresa_ativa:
        st.warning("Cadastre ou selecione uma empresa.")
        st.stop()

    st.header(f"Resumo de Apuração • {empresa_ativa['razao_social']}")
    conn = conectar()
    meses = [r["mes"] for r in conn.execute("SELECT DISTINCT substr(data_emissao, 1, 7) AS mes FROM notas_fiscais WHERE empresa_cnpj = ? ORDER BY mes DESC", (empresa_ativa["cnpj"],)).fetchall() if r["mes"]]
    comp = st.selectbox("📅 Competência", ["Todas"] + meses)

    extra = " AND substr(nf.data_emissao, 1, 7) = ?" if comp != "Todas" else ""
    params = [empresa_ativa["cnpj"], comp] if comp != "Todas" else [empresa_ativa["cnpj"]]

    rows = conn.execute(f"""
    SELECT nf.tipo_operacao, it.cfop_escriturado, SUM(it.v_prod) AS v_prod,
           SUM(it.v_bc_icms) AS bc_icms, SUM(it.v_icms) AS v_icms,
           SUM(it.v_pis) AS v_pis, SUM(it.v_cofins) AS v_cofins
    FROM notas_itens it JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
    WHERE nf.empresa_cnpj = ? AND COALESCE(nf.cod_sit, '00') NOT IN ('02','03','04','05') {extra}
    GROUP BY nf.tipo_operacao, it.cfop_escriturado
    ORDER BY nf.tipo_operacao, it.cfop_escriturado
    """, params).fetchall()
    conn.close()

    df = pd.DataFrame([dict(r) for r in rows])
    if df.empty:
        st.info("Nenhuma movimentação encontrada para o filtro selecionado.")
    else:
        ent = df[df["tipo_operacao"] == "ENTRADA"]
        sai = df[df["tipo_operacao"] == "SAIDA"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Entradas (Compras)", f"R$ {ent['v_prod'].sum():,.2f}", f"Créd. ICMS: R$ {ent['v_icms'].sum():,.2f}")
        c2.metric("Saídas (Vendas)", f"R$ {sai['v_prod'].sum():,.2f}", f"Déb. ICMS: R$ {sai['v_icms'].sum():,.2f}")
        saldo = sai["v_icms"].sum() - ent["v_icms"].sum()
        c3.metric("Saldo ICMS", f"R$ {abs(saldo):,.2f}", "A Recolher" if saldo >= 0 else "Saldo Credor")
        c4.metric("PIS + COFINS (Saídas)", f"R$ {(sai['v_pis'].sum() + sai['v_cofins'].sum()):,.2f}")

        st.subheader("Demonstrativo por CFOP")
        st.dataframe(df, use_container_width=True, hide_index=True)

# ==============================================================================
# 2. IMPORTAR XML / SPED
# ==============================================================================
elif menu == "📥 Importar XML / SPED":
    if not empresa_ativa:
        st.stop()
    st.header("Central de Importação Fiscal")
    t1, t2, t3 = st.tabs(["📥 XMLs de Entrada", "📤 XMLs de Saída", "📄 Arquivo SPED (.txt)"])

    with t1:
        arqs_e = st.file_uploader("Selecione XMLs de Entrada", type=["xml"], accept_multiple_files=True, key="xml_e")
        ver_e = st.checkbox("Validar CNPJ destinatário", value=True, key="v_e")
        if st.button("Importar Entradas") and arqs_e:
            imp, dup, ign, logs = importar_arquivos_upload(arqs_e, empresa_ativa["codigo_interno"], user["id"], "ENTRADA", ver_e)
            st.success(f"Importados: {imp} | Duplicados: {dup} | Ignorados: {ign}")
            for l in logs:
                st.text(l)

    with t2:
        arqs_s = st.file_uploader("Selecione XMLs de Saída", type=["xml"], accept_multiple_files=True, key="xml_s")
        ver_s = st.checkbox("Validar CNPJ emitente", value=True, key="v_s")
        if st.button("Importar Saídas") and arqs_s:
            imp, dup, ign, logs = importar_arquivos_upload(arqs_s, empresa_ativa["codigo_interno"], user["id"], "SAIDA", ver_s)
            st.success(f"Importados: {imp} | Duplicados: {dup} | Ignorados: {ign}")
            for l in logs:
                st.text(l)

    with t3:
        arq_sped = st.file_uploader("Selecione o SPED Fiscal (.txt)", type=["txt"])
        if st.button("Processar SPED") and arq_sped:
            tmp = f"/tmp/{arq_sped.name}" if os.name != "nt" else arq_sped.name
            with open(tmp, "wb") as f:
                f.write(arq_sped.getbuffer())
            qp, qpr, qn = importar_sped_fiscal(tmp, empresa_ativa["codigo_interno"], user["id"], True, True)
            st.success(f"SPED importado: {qn} notas | {qpr} produtos | {qp} participantes.")

# ==============================================================================
# 3. AUDITORIA DE NOTAS & PERFIL
# ==============================================================================
elif menu == "🧾 Auditoria de Notas & Perfil":
    if not empresa_ativa:
        st.stop()
    st.header("Auditoria de Notas Fiscais por Perfil")

    col_p1, col_p2 = st.columns([2, 1])
    perfil = col_p1.selectbox("🏢 Perfil Fiscal da Empresa", PERFIS_EMPRESA)
    if col_p2.button("🤖 Auditar Entradas pelo Perfil", use_container_width=True):
        diag = executar_auditoria_entradas(empresa_ativa["cnpj"], perfil, "Todas")
        if diag["saidas_carne_45"] > 0:
            st.warning("⚠️ Saídas de carne a 4,5% detectadas (Decreto 62.647/2017 - SP): vedado crédito na entrada!")
        if not diag["divergencias"]:
            st.success("Nenhuma inconsistência encontrada para este perfil!")
        else:
            st.error(f"{len(diag['divergencias'])} divergências encontradas:")
            st.dataframe(pd.DataFrame(diag["divergencias"]), use_container_width=True, hide_index=True)

    op = st.radio("Operação", ["ENTRADA", "SAIDA"], horizontal=True)
    conn = conectar()
    notas = [dict(r) for r in conn.execute("SELECT chave_acesso, modelo, numero, data_emissao, participante_cnpj, valor_total, COALESCE(cod_sit,'00') AS situacao FROM notas_fiscais WHERE empresa_cnpj = ? AND tipo_operacao = ? ORDER BY data_emissao DESC", (empresa_ativa["cnpj"], op)).fetchall()]
    conn.close()
    st.dataframe(pd.DataFrame(notas), use_container_width=True, hide_index=True)

# ==============================================================================
# 4. SANEAMENTO DE PRODUTOS (PLANILHA EXCEL)
# ==============================================================================
elif menu == "🏷️ Saneamento de Produtos":
    if not empresa_ativa:
        st.stop()
    st.header("Saneamento & Tributação de Produtos (Saídas)")
    plan = st.file_uploader("📥 Importar Planilha do Cliente (.xlsx ou .csv)", type=["xlsx", "xls", "csv"])
    if plan:
        df_in = pd.read_csv(plan, sep=None, engine="python", dtype=str).fillna("") if plan.name.endswith(".csv") else pd.read_excel(plan, dtype=str).fillna("")
        cols = list(df_in.columns)
        c1, c2, c3 = st.columns(3)
        col_cod = c1.selectbox("Coluna Código", ["(Gerar automático)"] + cols)
        col_desc = c2.selectbox("Coluna Descrição*", cols)
        col_ncm = c3.selectbox("Coluna NCM Atual", ["(Não possui)"] + cols)

        if st.button("🚀 Classificar Produtos pelo Motor SP"):
            conn = conectar()
            cur = conn.cursor()
            cur.execute("DELETE FROM saneamento_itens WHERE empresa_cnpj = ?", (empresa_ativa["cnpj"],))
            for idx, row in df_in.iterrows():
                desc = str(row[col_desc]).strip()
                if not desc:
                    continue
                cod = str(row[col_cod]).strip() if col_cod != "(Gerar automático)" else str(idx + 1)
                ncm = str(row[col_ncm]).strip() if col_ncm != "(Não possui)" else ""
                res = classificar_produto_por_descricao(desc, ncm, empresa_ativa.get("regime_tributario", "Lucro Presumido"), conn)
                cur.execute("""
                INSERT INTO saneamento_itens (empresa_cnpj, codigo_produto, descricao_original, ncm_original, ncm_corrigido, cest, cst_icms, aliq_icms, cfop_saida, cbenef, cst_pis, cst_cofins, status_auditoria, observacao, dados_originais_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (empresa_ativa["cnpj"], cod, desc, ncm, res["ncm"], res["cest"], res["cst_icms"], res["aliq_icms"], res["cfop"], res["cbenef"], res["cst_pis"], res["cst_cofins"], res["status"], res["obs"], json.dumps(row.to_dict(), ensure_ascii=False)))
            conn.commit()
            conn.close()
            st.success("Produtos classificados com sucesso!")

    conn = conectar()
    itens_san = [dict(r) for r in conn.execute("SELECT id, codigo_produto, descricao_original, ncm_original, ncm_corrigido, cest, cst_icms, aliq_icms, cfop_saida, cbenef, cst_pis, cst_cofins, status_auditoria, observacao FROM saneamento_itens WHERE empresa_cnpj = ?", (empresa_ativa["cnpj"],)).fetchall()]
    conn.close()

    if itens_san:
        df_san = pd.DataFrame(itens_san)
        st.info("💡 Edite qualquer célula diretamente na tabela abaixo (estilo Excel) e clique em Salvar & Ensinar ao Banco:")
        df_editado = st.data_editor(df_san, use_container_width=True, hide_index=True, disabled=["id", "codigo_produto", "descricao_original", "ncm_original"])
        if st.button("💾 Salvar Edições & Ensinar ao Banco"):
            conn = conectar()
            cur = conn.cursor()
            for _, r in df_editado.iterrows():
                termo_norm = _normalizar_texto(r["descricao_original"])
                cur.execute("""
                UPDATE saneamento_itens SET ncm_corrigido=?, cest=?, cst_icms=?, aliq_icms=?, cfop_saida=?, cbenef=?, cst_pis=?, cst_cofins=?, observacao=? WHERE id=?
                """, (r["ncm_corrigido"], r["cest"], r["cst_icms"], float(r["aliq_icms"]), r["cfop_saida"], r["cbenef"], r["cst_pis"], r["cst_cofins"], r["observacao"], int(r["id"])))
            conn.commit()
            conn.close()
            st.success("Alterações salvas!")

# ==============================================================================
# 5. MATRIZ DE REGRAS SP
# ==============================================================================
elif menu == "📚 Matriz de Regras SP":
    st.header("Matriz de Regras Tributárias SP")
    conn = conectar()
    regras = [dict(r) for r in conn.execute("SELECT * FROM regras_fiscais_sp ORDER BY id").fetchall()]
    conn.close()
    st.dataframe(pd.DataFrame(regras), use_container_width=True, hide_index=True)

# ==============================================================================
# 6. APURAÇÕES MENSAIS
# ==============================================================================
elif menu == "🔒 Apurações Mensais":
    if not empresa_ativa:
        st.stop()
    st.header("Apuração Mensal de ICMS e PIS/COFINS")
    comp_ap = st.text_input("Competência (AAAA-MM)", value="2026-12")
    dados_icms = obter_dados_apuracao_mensal(empresa_ativa["cnpj"], comp_ap, "ICMS")
    mov = dados_icms["mov"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Débitos ICMS (Saídas)", f"R$ {mov['deb_icms']:,.2f}")
    c2.metric("Créditos ICMS (Entradas)", f"R$ {mov['cred_icms']:,.2f}")
    c3.metric("Saldo Credor Anterior", f"R$ {dados_icms['saldo_ant_1']:,.2f}")

# ==============================================================================
# 7. GERAR ARQUIVOS SPED
# ==============================================================================
elif menu == "📤 Gerar Arquivos SPED":
    if not empresa_ativa:
        st.stop()
    st.header("Gerador de Arquivos SPED")
    comp_sp = st.text_input("Competência SPED (AAAA-MM)", value="2026-12")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Gerar EFD ICMS/IPI (020)"):
            arq_out = f"SPED_FISCAL_{empresa_ativa['cnpj']}_{comp_sp.replace('-','')}.txt"
            gerar_efd_icms_ipi(empresa_ativa["codigo_interno"], comp_sp, arq_out)
            with open(arq_out, "rb") as f:
                st.download_button("⬇️ Baixar EFD ICMS/IPI (.txt)", f, file_name=arq_out)
    with c2:
        if st.button("Gerar EFD Contribuições (006)"):
            arq_out = f"EFD_CONTRIB_{empresa_ativa['cnpj']}_{comp_sp.replace('-','')}.txt"
            gerar_efd_contribuicoes(empresa_ativa["codigo_interno"], comp_sp, arq_out)
            with open(arq_out, "rb") as f:
                st.download_button("⬇️ Baixar EFD Contribuições (.txt)", f, file_name=arq_out)

# ==============================================================================
# 8. CADASTRO DE EMPRESAS
# ==============================================================================
elif menu == "🏢 Cadastro de Empresas":
    st.header("Cadastro de Empresas")
    with st.form("form_emp"):
        c1, c2, c3 = st.columns(3)
        cod = c1.text_input("Código Interno*")
        cnpj = c2.text_input("CNPJ*")
        ie = c3.text_input("Inscrição Estadual")
        razao = st.text_input("Razão Social*")
        c4, c5 = st.columns(2)
        uf = c4.selectbox("UF", ["SP", "MG", "RJ", "PR", "SC", "RS"])
        reg = c5.selectbox("Regime Tributário", ["Lucro Presumido", "Lucro Real", "Simples Nacional"])
        if st.form_submit_button("💾 Salvar Empresa"):
            cadastrar_empresa(cod, cnpj, razao, "", ie, uf, reg)
            st.success("Empresa salva!")
            st.rerun()
    st.dataframe(pd.DataFrame(empresas), use_container_width=True, hide_index=True)
