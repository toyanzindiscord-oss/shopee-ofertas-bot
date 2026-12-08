
import os
import json
import time
import hashlib
import urllib.request
import urllib.error

API_URL = "https://open-api.affiliate.shopee.com.br/graphql"

APP_ID = os.environ["SHOPEE_APP_ID"]
SECRET = os.environ["SHOPEE_APP_SECRET"]

QUERY = """
query ProductOffers($page: Int!, $limit: Int!) {
  productOfferV2(
    listType: 0,
    page: $page,
    limit: $limit
  ) {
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

def buscar_ofertas():
    pagina = 1
    produtos_encontrados = []

    while True:
        timestamp = str(int(time.time()))

        payload = {
            "query": QUERY,
            "variables": {
                "page": pagina,
                "limit": 10
            }
        }

        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)

        assinatura = hashlib.sha256(
            (APP_ID + timestamp + body + SECRET).encode("utf-8")
        ).hexdigest()

        headers = {
            "Content-Type": "application/json",
            "Authorization": (
                f"SHA256 Credential={APP_ID}, "
                f"Timestamp={timestamp}, "
                f"Signature={assinatura}"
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

        produtos_encontrados.extend(produtos)

        print(f"Página {pagina}: {len(produtos)} produtos encontrados.")

        if not dados.get("pageInfo", {}).get("hasNextPage"):
            break

        pagina += 1

    return produtos_encontrados


if __name__ == "__main__":
    print("Iniciando teste da API Shopee...")

    produtos = buscar_ofertas()

    with open("ofertas.json", "w", encoding="utf-8") as arquivo:
        json.dump(produtos, arquivo, ensure_ascii=False, indent=2)

    print(f"Teste concluído! {len(produtos)} produtos encontrados.")
