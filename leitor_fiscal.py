import xml.etree.ElementTree as ET
from collections import defaultdict

# Namespace padrão da NF-e / NFC-e
NS = {'nfe': 'http://portalfiscal.inf.br'}

def pegar_valor(elemento, caminho_xml):
    """Busca uma tag dentro do XML e retorna como número (float), ou 0.0 se não existir."""
    if elemento is None:
        return 0.0
    tag = elemento.find(caminho_xml, NS)
    return float(tag.text) if tag is not None and tag.text else 0.0

def apurar_xml(caminho_arquivo):
    arvore = ET.parse(caminho_arquivo)
    raiz = arvore.getroot()

    num_nf = raiz.find('.//nfe:ide/nfe:nNF', NS).text
    print(f"=== Lendo NF-e nº {num_nf} ===\n")

    # Dicionário para agrupar os totais por CFOP
    resumo_cfop = defaultdict(lambda: {'vProd': 0.0, 'vICMS': 0.0, 'vPIS': 0.0, 'vCOFINS': 0.0})

    # Percorre todos os itens (<det>) da nota
    for item in raiz.findall('.//nfe:det', NS):
        cfop = item.find('nfe:prod/nfe:CFOP', NS).text
        v_prod = pegar_valor(item, 'nfe:prod/nfe:vProd')

        # O './/' busca a tag independente do grupo de CST (ICMS00, ICMS20, PISAliq, etc.)
        v_icms = pegar_valor(item, './/nfe:ICMS//nfe:vICMS')
        v_pis = pegar_valor(item, './/nfe:PIS//nfe:vPIS')
        v_cofins = pegar_valor(item, './/nfe:COFINS//nfe:vCOFINS')

        # Soma no CFOP correspondente
        resumo_cfop[cfop]['vProd'] += v_prod
        resumo_cfop[cfop]['vICMS'] += v_icms
        resumo_cfop[cfop]['vPIS'] += v_pis
        resumo_cfop[cfop]['vCOFINS'] += v_cofins

    # Exibe o relatório resumido por CFOP
    print(f"{'CFOP':<8} | {'V. Produtos':>12} | {'V. ICMS':>10} | {'V. PIS':>10} | {'V. COFINS':>10}")
    print("-" * 60)
    for cfop, valores in sorted(resumo_cfop.items()):
        print(f"{cfop:<8} | {valores['vProd']:>12.2f} | {valores['vICMS']:>10.2f} | {valores['vPIS']:>10.2f} | {valores['vCOFINS']:>10.2f}")

# Executa a função no arquivo de teste
apurar_xml('nota_teste.xml')
