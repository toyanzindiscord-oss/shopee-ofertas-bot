
import os
import json
import time
import hashlib
import re
import unicodedata
import urllib.request
import urllib.error
from urllib.parse import urlparse

API_URL = "https://open-api.affiliate.shopee.com.br/graphql"
APP_ID = os.environ["SHOPEE_APP_ID"]
SECRET = os.environ["SHOPEE_APP_SECRET"]

LIMITE_ANALISE = 1000
META_PRIORITARIAS = 50
LIMITE_TOTAL = 100
LIMITE_POR_LOJA = 2
LIMITE_POR_CATEGORIA_PRIORITARIA = 20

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


def normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto).lower())
    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return texto.strip()


def buscar_ofertas():
    ofertas = []
    total_analisado = 0
    pagina = 1

    while total_analisado < LIMITE_ANALISE:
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

        restantes = LIMITE_ANALISE - total_analisado
        produtos = produtos[:restantes]

        total_analisado += len(produtos)

        for produto in produtos:
            if (
                numero(produto.get("ratingStar")) >= 4.5
                and numero(produto.get("sales")) > 0
                and numero(produto.get("priceDiscountRate")) > 0
                and numero(produto.get("commissionRate")) > 0
                and link_valido(produto.get("offerLink"))
            ):
                ofertas.append(produto)

        print(
            f"Página {pagina}: {len(produtos)} analisados. "
            f"Total: {total_analisado}/{LIMITE_ANALISE}"
        )

        if (
            not dados.get("pageInfo", {}).get("hasNextPage")
            or total_analisado >= LIMITE_ANALISE
            or not produtos
        ):
            break

        pagina += 1
        time.sleep(1)

    print(f"Produtos aprovados nos filtros: {len(ofertas)}")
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


def categoria_prioritaria(nome):
    nome = normalizar(nome)

    categorias = {
        "pecas_pc": [
            "memoria ram", "placa de video", "placa mae",
            "placa mae", "processador", "ssd", "nvme",
            "hd interno", "fonte atx", "gabinete gamer",
            "cooler processador", "water cooler"
        ],

        "acessorios_pc": [
            "mouse", "teclado", "mousepad", "webcam",
            "headset", "microfone gamer", "hub usb",
            "suporte monitor", "cabo hdmi",
            "adaptador bluetooth", "caixa de som",
            "cooler fan", "ventoinha pc"
        ],

        "acessorios_celular": [
            "carregador celular", "carregador rapido",
            "cabo usb", "cabo tipo c", "cabo iphone",
            "pelicula celular", "capinha celular",
            "capa celular", "suporte celular",
            "power bank", "bateria externa",
            "fonte celular", "adaptador celular",
            "lente celular"
        ],

        "eletrodomesticos": [
            "air fryer", "fritadeira eletrica",
            "liquidificador", "ventilador",
            "cafeteira", "chaleira eletrica",
            "sanduicheira", "microondas",
            "micro ondas", "aspirador de po",
            "ferro de passar", "panela eletrica",
            "torradeira", "batedeira",
            "mixer eletrico", "maquina de costura",
            "purificador de agua", "umidificador"
        ],

        "utilidades": [
            "barbeador", "maquina de barbear",
            "aparador de pelos", "aparador de barba",
            "fone de ouvido", "fone bluetooth",
            "filtro de linha", "extensao eletrica",
            "kit limpeza pc", "kit limpeza celular",
            "kit limpeza teclado", "limpa tela",
            "limpeza notebook", "limpeza computador",
            "escova eletrica", "lanterna recarregavel"
        ]
    }

    for categoria, palavras in categorias.items():
        for palavra in palavras:
            if palavra in nome:
                return categoria

    # Fones gamer e headsets ficam em acessórios para PC
    if "fone" in nome and (
        "gamer" in nome or "pc" in nome
    ):
        return "acessorios_pc"

    # Fones comuns ficam em utilidades
    if "fone" in nome:
        return "utilidades"

    # Filtro de linha deve ser identificado como utilidade
    if "filtro de linha" in nome:
        return "utilidades"

    return None


def categoria_geral(nome):
    nome = normalizar(nome)

    categorias = {
        "beleza": [
            "creme", "perfume", "progressiva", "shampoo",
            "maquiagem", "serum", "hidratante", "cabelo"
        ],
        "roupas": [
            "camiseta", "calca", "short", "regata",
            "blusa", "vestido", "bermuda", "moletom",
            "jaqueta", "roupa"
        ],
        "calcados": [
            "chinelo", "tenis", "sandalia", "sapato",
            "bota", "sapatilha"
        ],
        "acessorios": [
            "oculos", "relogio", "bolsa", "meias",
            "carteira", "bone", "mochila", "colar"
        ],
        "cozinha": [
            "faca", "panela", "coador", "garrafa",
            "frigideira"
        ],
        "casa": [
            "suporte", "organizador", "limpeza",
            "escova", "decoracao", "almofada",
            "luminaria", "tapete"
        ],
        "fitness": [
            "creatina", "halter", "academia",
            "suplemento", "whey", "proteina"
        ]
    }

    for categoria, palavras in categorias.items():
        for palavra in palavras:
            if palavra in nome:
                return categoria

    return "outros"


def grupo_produto(produto):
    nome = produto.get("productName", "")

    prioridade = categoria_prioritaria(nome)

    if prioridade:
        return prioridade

    return categoria_geral(nome)


def palavras_importantes(nome):
    ignorar = {
        "de", "da", "do", "das", "dos", "com", "para",
        "por", "em", "e", "a", "o", "as", "os",
        "kit", "novo", "original", "promocao",
        "oferta", "premium", "unissex", "masculino",
        "feminino", "adulto", "confortavel",
        "profissional", "modelo", "cor"
    }

    palavras = normalizar(nome).split()

    return {
        palavra for palavra in palavras
        if palavra not in ignorar and len(palavra) > 2
    }


def produtos_parecidos(produto, selecionadas):
    grupo = grupo_produto(produto)
    palavras = palavras_importantes(
        produto.get("productName", "")
    )

    if not palavras:
        return False

    for escolhido in selecionadas:
        if grupo != grupo_produto(escolhido):
            continue

        palavras_escolhidas = palavras_importantes(
            escolhido.get("productName", "")
        )

        if not palavras_escolhidas:
            continue

        intersecao = palavras & palavras_escolhidas
        uniao = palavras | palavras_escolhidas

        semelhanca = len(intersecao) / len(uniao)

        if semelhanca >= 0.40:
            return True

    return False


def selecionar_ofertas(produtos):
    produtos = sorted(
        produtos,
        key=pontuacao,
        reverse=True
    )

    selecionadas = []
    ids = set()
    lojas = {}
    categorias_prioritarias = {}

    # PRIMEIRA ETAPA:
    # Seleciona até 50 ofertas das categorias prioritárias.

    for produto in produtos:
        categoria = categoria_prioritaria(
            produto.get("productName", "")
        )

        if not categoria:
            continue

        item_id = str(produto.get("itemId"))
        loja = produto.get("shopName") or "Loja desconhecida"

        if item_id in ids:
            continue

        if lojas.get(loja, 0) >= LIMITE_POR_LOJA:
            continue

        if (
            categorias_prioritarias.get(categoria, 0)
            >= LIMITE_POR_CATEGORIA_PRIORITARIA
        ):
            continue

        if produtos_parecidos(produto, selecionadas):
            continue

        selecionadas.append(produto)
        ids.add(item_id)

        lojas[loja] = lojas.get(loja, 0) + 1
        categorias_prioritarias[categoria] = (
            categorias_prioritarias.get(categoria, 0) + 1
        )

        if len(selecionadas) >= META_PRIORITARIAS:
            break

    total_prioritarias = len(selecionadas)

    # SEGUNDA ETAPA:
    # Completa com até 50 produtos de outras categorias.

    for produto in produtos:
        if len(selecionadas) >= LIMITE_TOTAL:
            break

        if categoria_prioritaria(
            produto.get("productName", "")
        ):
            continue

        item_id = str(produto.get("itemId"))
        loja = produto.get("shopName") or "Loja desconhecida"

        if item_id in ids:
            continue

        if lojas.get(loja, 0) >= LIMITE_POR_LOJA:
            continue

        if produtos_parecidos(produto, selecionadas):
            continue

        selecionadas.append(produto)
        ids.add(item_id)
        lojas[loja] = lojas.get(loja, 0) + 1

    print("--------------------------------")
    print(f"Produtos prioritários: {total_prioritarias}")
    print(f"Outros produtos: {len(selecionadas) - total_prioritarias}")
    print(f"Total selecionado: {len(selecionadas)}")
    print(f"Categorias prioritárias: {categorias_prioritarias}")
    print("--------------------------------")

    return selecionadas


if __name__ == "__main__":
    print("Iniciando busca de ofertas da Shopee...")

    produtos = buscar_ofertas()
    ofertas = selecionar_ofertas(produtos)

    with open("ofertas.json", "w", encoding="utf-8") as arquivo:
        json.dump(
            ofertas,
            arquivo,
            ensure_ascii=False,
            indent=2
        )

    print(
        f"Concluído! {len(ofertas)} ofertas "
        f"salvas em ofertas.json."
    )
