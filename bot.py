
import os
import json
import time
import hashlib
import urllib.request
import urllib.error
from urllib.parse import urlparse

API_URL = "https://open-api.affiliate.shopee.com.br/graphql"
APP_ID = os.environ["SHOPEE_APP_ID"]
SECRET = os.environ["SHOPEE_APP_SECRET"]

QUERY = """
query ProductOffers($page: Int!, $limit: Int!) {
  productOfferV2(listType: 0, page: $page, limit: $limit) {
    nodes {
      itemId
      productName
      productLink
      offerLink
      imageUrl
      priceMin
      priceMax
      priceDiscountRate
      sales
      ratingStar
      commissionRate
      commission
      shopName
    }
    pageInfo {
      hasNextPage
    }
  }
}
"""

def numero(valor):
    try:
        return float(valor or 0)
    except (ValueError, TypeError):
        return 0.0

def link_valido(link):
    try:
        url = urlparse(link or "")
        return url.scheme == "https" and bool(url.netloc)
    except Exception:
        return False

def buscar_ofertas():
    ofertas = []
    pagina = 1

    while True:
        timestamp = str(int(time.time()))

        payload = {
            "query": QUERY,
            "variables": {"page": pagina, "limit": 10}
        }

        body = json.dumps(
            payload, separators=(",", ":"), ensure_ascii=False
        )

        assinatura = hashlib.sha256(
            (APP_ID + timestamp + body + SECRET).encode("utf-8")
        ).hexdigest()

        headers = {
            "Content-Type": "application/json",
            "Authorization": (
                f"SHA256 Credential={APP_ID}, "
                f"Timestamp={timestamp}, Signature={assinatura}"
            )
        }

        request = urllib.request.Request(
            API_URL,
            data=body.encode("utf-8"),
            headers=headers,
            method="POST"
        )

        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                resultado = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            raise RuntimeError(
                f"Erro HTTP {erro.code}: {erro.read().decode('utf-8')}"
            )

        if resultado.get("errors"):
            raise RuntimeError(str(resultado["errors"]))

        dados = resultado.get("data", {}).get("productOfferV2", {})
        produtos = dados.get("nodes", [])

        for produto in produtos:
            if (
                numero(produto.get("ratingStar")) >= 4.5
                and numero(produto.get("sales")) > 0
                and numero(produto.get("priceDiscountRate")) > 0
                and numero(produto.get("commissionRate")) > 0
                and link_valido(produto.get("offerLink"))
            ):
                ofertas.append(produto)

        print(f"Página {pagina}: {len(produtos)} analisados.")

        if not dados.get("pageInfo", {}).get("hasNextPage"):
            break

        pagina += 1
        time.sleep(1)

    return ofertas

def pontuacao(produto):
    avaliacao = numero(produto.get("ratingStar"))
    desconto = numero(produto.get("priceDiscountRate"))
    comissao = numero(produto.get("commissionRate"))
    vendas = numero(produto.get("sales"))

    return (
        avaliacao * 10
        + min(desconto, 70) * 0.4
        + min(comissao, 1) * 20
        + min(vendas, 1000) * 0.005
    )

def identificar_categoria(nome):
    nome = nome.lower()

    categorias = {
        "beleza": ["creme", "perfume", "progressiva", "shampoo", "clareador", "maquiagem"],
        "roupas": ["camiseta", "calça", "short", "regata", "blusa", "vestido"],
        "acessorios": ["óculos", "relogio", "bolsa", "meias", "chinelo"],
        "cozinha": ["air fryer", "faca", "cozedor", "panela", "filtro", "coador"],
        "tecnologia": ["fone", "celular", "video game", "carregador", "led"],
        "ferramentas": ["chave", "catraca", "ferramenta", "furadeira"],
        "fitness": ["creatina", "halter", "academia", "suplemento"],
        "casa": ["suporte", "organizador", "limpeza", "escova"]
    }

    for categoria, palavras in categorias.items():
        if any(palavra in nome for palavra in palavras):
            return categoria

    return "outros"

def selecionar_ofertas(produtos):
    produtos.sort(key=pontuacao, reverse=True)

    selecionadas = []
    ids = set()
    lojas = {}
    categorias = {}

    # Primeira rodada: até 2 produtos por categoria e 3 por loja
    for produto in produtos:
        item_id = str(produto.get("itemId"))
        loja = produto.get("shopName", "Loja desconhecida")
        categoria = identificar_categoria(produto.get("productName", ""))

        if item_id in ids:
            continue
        if lojas.get(loja, 0) >= 3:
            continue
        if categorias.get(categoria, 0) >= 2:
            continue

        selecionadas.append(produto)
        ids.add(item_id)
        lojas[loja] = lojas.get(loja, 0) + 1
        categorias[categoria] = categorias.get(categoria, 0) + 1

        if len(selecionadas) >= 30:
            break

    # Segunda rodada: completa até 30 se faltarem produtos
    if len(selecionadas) < 30:
        for produto in produtos:
            item_id = str(produto.get("itemId"))
            loja = produto.get("shopName", "Loja desconhecida")

            if item_id in ids:
                continue
            if lojas.get(loja, 0) >= 3:
                continue

            selecionadas.append(produto)
            ids.add(item_id)
            lojas[loja] = lojas.get(loja, 0) + 1

            if len(selecionadas) >= 30:
                break

    return selecionadas

if __name__ == "__main__":
    print("Buscando e analisando ofertas...")

    produtos = buscar_ofertas()
    ofertas = selecionar_ofertas(produtos)

    with open("ofertas.json", "w", encoding="utf-8") as arquivo:
        json.dump(ofertas, arquivo, ensure_ascii=False, indent=2)

    print(f"Análise concluída! {len(ofertas)} ofertas variadas salvas.")
