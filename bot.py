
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
  productOfferV2(
    listType: 1,
    sortType: 5,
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
            "variables": {
                "page": pagina,
                "limit": 50
            }
        }

        body = json.dumps(
            payload,
            separators=(",", ":"),
            ensure_ascii=False
        )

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
        except Exception as erro:
            raise RuntimeError(f"Falha na Shopee API: {erro}")

        if resultado.get("errors"):
            raise RuntimeError(str(resultado["errors"]))

        dados = resultado.get("data", {}).get("productOfferV2", {})

        produtos = dados.get("nodes", [])
        info = dados.get("pageInfo", {})

        for produto in produtos:
            if (
                numero(produto.get("ratingStar")) >= 4.5
                and numero(produto.get("sales")) > 0
                and numero(produto.get("priceDiscountRate")) > 0
                and numero(produto.get("commissionRate")) > 0
                and link_valido(produto.get("offerLink"))
            ):
                ofertas.append(produto)

        print(f"Página {pagina}: {len(produtos)} produtos analisados.")

        if not info.get("hasNextPage"):
            break

        pagina += 1
        time.sleep(1)

    # Remove produtos repetidos
    unicos = {}

    for produto in ofertas:
        unicos[str(produto["itemId"])] = produto

    return list(unicos.values())


if __name__ == "__main__":
    print("Iniciando busca de ofertas...")

    ofertas = buscar_ofertas()

    with open("ofertas.json", "w", encoding="utf-8") as arquivo:
        json.dump(ofertas, arquivo, ensure_ascii=False, indent=2)

    print(f"Busca concluída! {len(ofertas)} ofertas selecionadas.")
