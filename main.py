from banco import conectar, inicializar_banco
from importador_xml import importar_pasta_xml

# 1. Cria o banco se ainda não existir
inicializar_banco()

# Dados da empresa que você está apurando (exemplo)
CNPJ_EMPRESA = "00000000000100"
UF_EMPRESA = "SP"

# 2. Importa a pasta de Saídas (com verificador ativado)
importar_pasta_xml(
    pasta="xml_saidas",
    cnpj_empresa=CNPJ_EMPRESA,
    uf_empresa=UF_EMPRESA,
    tipo_desejado="SAIDA",
    verificar_xml=True  # Mude para False se quiser desabilitar a trava
)

# 3. Importa a pasta de Entradas (com verificador ativado)
importar_pasta_xml(
    pasta="xml_entradas",
    cnpj_empresa=CNPJ_EMPRESA,
    uf_empresa=UF_EMPRESA,
    tipo_desejado="ENTRADA",
    verificar_xml=True
)

# 4. Consulta o resumo diretamente do Banco de Dados
conn = conectar()
cursor = conn.cursor()

print("\n=== APURAÇÃO CONSOLIDADA DO BANCO DE DADOS ===")
cursor.execute("""
SELECT
    nf.tipo_operacao,
    it.cfop_escriturado AS cfop,
    SUM(it.v_prod) AS total_produtos,
    SUM(it.v_icms) AS total_icms,
    SUM(it.v_pis) AS total_pis,
    SUM(it.v_cofins) AS total_cofins
FROM notas_itens it
JOIN notas_fiscais nf ON nf.chave_acesso = it.chave_acesso
WHERE nf.empresa_cnpj = ?
GROUP BY nf.tipo_operacao, it.cfop_escriturado
ORDER BY nf.tipo_operacao, it.cfop_escriturado
""", (CNPJ_EMPRESA,))

print(f"{'Tipo':<8} | {'CFOP':<6} | {'V. Produtos':>12} | {'ICMS':>10} | {'PIS':>10} | {'COFINS':>10}")
print("-" * 68)
for linha in cursor.fetchall():
    print(f"{linha['tipo_operacao']:<8} | {linha['cfop']:<6} | {linha['total_produtos']:>12.2f} | {linha['total_icms']:>10.2f} | {linha['total_pis']:>10.2f} | {linha['total_cofins']:>10.2f}")

conn.close()
