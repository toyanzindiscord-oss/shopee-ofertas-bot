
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
META_OFERTAS = 30  # Meta desejada, não é limite máximo.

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


def contem_termo(nome, termo):
    return re.search(
        r"\b" + re.escape(termo) + r"\b",
        nome
    ) is not None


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
                resultado = json.loads(
                    response.read().decode("utf-8")
                )
        except urllib.error.HTTPError as erro:
            raise RuntimeError(
                f"Erro HTTP {erro.code}: "
                f"{erro.read().decode('utf-8')}"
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


def categoria_produto(nome):
    nome = normalizar(nome)

    # Produtos que não queremos, mesmo que tenham alguma
    # palavra parecida com uma categoria permitida.
    proibidos = [
        "creatina", "suplemento", "whey", "proteina em po",
        "pre treino", "hipercalorico",
        "shampoo", "condicionador", "hidratante",
        "creme", "perfume", "maquiagem", "batom",
        "base facial", "esmalte", "cosmetico",
        "skincare", "protetor solar", "sabonete",
        "camiseta", "calca", "bermuda", "vestido",
        "moletom", "jaqueta", "roupa",
        "chinelo", "sandalia", "tenis", "sapato",
        "bota", "meia", "bolsa", "colar"
    ]

    if any(contem_termo(nome, termo) for termo in proibidos):
        return None

    categorias = {
        "pecas_pc": [
            "memoria ram", "placa de video", "placa mae",
            "processador", "cpu", "ssd", "nvme",
            "hd interno", "hd externo", "fonte atx",
            "gabinete gamer", "cooler processador",
            "water cooler", "memoria ddr4", "memoria ddr5",
            "placa de captura"
        ],

        "acessorios_pc": [
            "mouse", "teclado", "mousepad", "webcam",
            "headset", "microfone", "hub usb",
            "suporte monitor", "cabo hdmi",
            "adaptador bluetooth", "cooler fan",
            "ventoinha pc", "placa de som usb",
            "adaptador usb", "leitor de cartao",
            "suporte notebook"
        ],

        "acessorios_celular": [
            "carregador celular", "carregador rapido",
            "carregador sem fio", "cabo usb",
            "cabo tipo c", "cabo iphone",
            "pelicula celular", "capinha celular",
            "capa celular", "suporte celular",
            "power bank", "bateria externa",
            "fonte celular", "adaptador celular",
            "lente celular", "carregador portatil",
            "suporte para celular"
        ],

        "eletronicos": [
            "smart tv", "televisao", "televisor",
            "tv", "monitor", "camera digital",
            "camera de seguranca", "camera wifi",
            "projetor", "videogame", "console",
            "playstation", "xbox", "nintendo switch",
            "controle gamer", "controle videogame",
            "smartwatch", "smart watch", "smartband",
            "roteador", "modem", "repetidor wifi",
            "impressora", "scanner", "nobreak",
            "estabilizador", "soundbar",
            "caixa de som", "alto falante",
            "tablet", "smartphone", "celular",
            "drone", "gps", "radio comunicador",
            "fechadura digital", "campainha inteligente",
            "lampada inteligente", "tomada inteligente",
            "interruptor inteligente"
        ],

        "eletrodomesticos": [
            "air fryer", "fritadeira eletrica",
            "liquidificador", "ventilador",
            "cafeteira", "chaleira eletrica",
            "sanduicheira", "microondas", "micro ondas",
            "aspirador de po", "ferro de passar",
            "panela eletrica", "torradeira", "batedeira",
            "mixer eletrico", "maquina de costura",
            "purificador de agua", "umidificador",
            "ar condicionado", "climatizador",
            "frigobar", "geladeira", "freezer",
            "lavadora de roupas", "maquina de lavar",
            "secadora de roupas", "lava loucas",
            "bebedouro eletrico", "extrator de suco",
            "espremedor eletrico", "forno eletrico",
            "cooktop", "fogao eletrico"
        ],

        "ferramentas": [
            "furadeira", "parafusadeira",
            "chave de impacto", "serra eletrica",
            "serra circular", "serra tico tico",
            "lixadeira", "esmerilhadeira",
            "motosserra", "retificadeira",
            "pistola de cola quente", "ferro de solda",
            "estacao de solda", "multimetro",
            "alicate amperimetro", "trena laser",
            "compressor de ar", "lavadora de alta pressao",
            "maquina de solda", "ferramenta eletrica",
            "chave eletrica", "bomba de ar eletrica"
        ],

        "utilidades": [
            "barbeador", "maquina de barbear",
            "maquina de cortar cabelo",
            "aparador de pelos", "aparador de barba",
            "cortador de cabelo", "fone de ouvido",
            "fone bluetooth", "filtro de linha",
            "extensao eletrica", "kit limpeza pc",
            "kit limpeza celular", "kit limpeza teclado",
            "limpa tela", "limpeza notebook",
            "limpeza computador", "escova eletrica",
            "lanterna recarregavel", "pilha recarregavel",
            "bateria recarregavel", "secador de cabelo",
            "chapinha", "maquina de cortar pelos"
        ]
    }

    for categoria, palavras in categorias.items():
        if any(contem_termo(nome, palavra) for palavra in palavras):
            return categoria

    # Fones comuns e gamer também são permitidos.
    if contem_termo(nome, "fone") or contem_termo(nome, "earbuds"):
        return "utilidades"

    return None


def palavras_importantes(nome):
    ignorar = {
        "de", "da", "do", "das", "dos", "com", "para",
        "por", "em", "e", "a", "o", "as", "os",
        "kit", "novo", "original", "promocao",
        "oferta", "premium", "unissex", "masculino",
        "feminino", "adulto", "profissional",
        "modelo", "cor"
    }

    palavras = normalizar(nome).split()

    return {
        palavra for palavra in palavras
        if palavra not in ignorar and len(palavra) > 2
    }


def produtos_parecidos(produto, selecionadas):
    categoria = categoria_produto(
        produto.get("productName", "")
    )

    palavras = palavras_importantes(
        produto.get("productName", "")
    )

    if not palavras:
        return False

    for escolhido in selecionadas:
        if categoria != categoria_produto(
            escolhido.get("productName", "")
        ):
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
    contagem_categorias = {}

    for produto in produtos:
        nome = produto.get("productName", "")
        categoria = categoria_produto(nome)

        # Ignora tudo que não pertence às categorias permitidas.
        if not categoria:
            continue

        item_id = str(produto.get("itemId"))

        if item_id in ids:
            continue

        # Evita produtos repetidos ou quase iguais.
        if produtos_parecidos(produto, selecionadas):
            continue

        selecionadas.append(produto)
        ids.add(item_id)

        contagem_categorias[categoria] = (
            contagem_categorias.get(categoria, 0) + 1
        )

    print("--------------------------------")
    print(f"Meta desejada: {META_OFERTAS}")
    print(f"Ofertas selecionadas: {len(selecionadas)}")
    print(f"Categorias encontradas: {contagem_categorias}")
    print("--------------------------------")

    if len(selecionadas) < META_OFERTAS:
        print(
            f"Foram encontradas {len(selecionadas)} ofertas. "
            "O bot vai aproveitar todas as aprovadas."
        )
    elif len(selecionadas) == META_OFERTAS:
        print("Meta de 30 ofertas atingida!")
    else:
        print(
            f"Meta superada! {len(selecionadas)} ofertas aprovadas."
        )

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
        "salvas em ofertas.json."
    )
