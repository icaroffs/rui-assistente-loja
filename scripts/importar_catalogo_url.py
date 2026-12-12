"""Extrai artigos de catálogos iPaper (ex.: folhetos.recheio.pt) para staging CSV.

O catálogo do fornecedor não traz EAN nem preço. Este script gera:
  * EAN-13 válido e determinístico (prefixo 200, reservado a uso interno);
  * preço e stock simulados, apenas para demonstração.

Localização (corredor) é inferida pela secção do catálogo e pelas palavras do
nome. É uma sugestão: tem de ser confirmada por quem conhece a loja.

Uso:
    python scripts/importar_catalogo_url.py --url <link> --resumo
    python scripts/importar_catalogo_url.py --url <link> --staging data/staging_catalogo.csv
    python scripts/importar_catalogo_url.py --url <link> --staging data/staging_catalogo.csv --aplicar
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend import config  # noqa: E402
from backend.database import importar_csv, ligar, normalizar  # noqa: E402

CABECALHO = [
    "id_artigo",
    "codigo_barras",
    "nome",
    "marca",
    "setor",
    "corredor_rua",
    "modulo",
    "prateleira",
    "loc_simplificada",
    "stock_linear",
    "stock_armazem",
    "preco_pvp",
    "estado",
    "atualizado_em",
    "referencia_fornecedor",
    "secao_fornecedor",
    "fonte",
    "localizacao_a_confirmar",
]

# Secções do catálogo -> nome canónico usado no relatório/staging.
SECOES = [
    ("NON FOOD FOR PROFESSIONALS", "Ménage e Restauração"),
    ("DAIRY PRODUCTS AND EGGS", "Laticínios e Ovos"),
    ("FROZEN FOOD", "Congelados"),
    ("COLD MEATS", "Charcutaria"),
    ("FRESH FOOD", "Frescos"),
    ("CODFISH", "Bacalhau"),
    ("BEVERAGES", "Bebidas"),
    ("SPIRITS", "Destilados"),
    ("HOUSEHOLD", "Drogaria e Limpeza"),
    ("PERSONAL HYGIENE", "Higiene Pessoal"),
    ("CLEANING", "Limpeza"),
    ("BAZAAR", "Bazar"),
    ("COMPLEMENTS", "Complementos"),
    ("HEALTHY FOODS", "Saudável"),
    ("FACE CARE", "Cuidados de Rosto"),
    ("BODY CARE", "Cuidados de Corpo"),
    ("HAIR CARE", "Cuidados de Cabelo"),
    ("GROCERY", "Mercearia"),
    ("TAKE AWAY", "Take Away"),
]

# Frases de layout que aparecem no início de cada página e não são produtos.
RUIDO = [
    r"^\d{1,3}\s+",
    r"À FRENTE NA QUALIDADE, AO LADO DOS CHEFS\.",
    r"AHEAD IN QUALITY, ALONGSIDE THE CHEFS\.",
    r"BEM AO GOSTO DOS SEUS CLIENTES\.",
    r"TO YOUR CUSTOMERS[’'] TASTE\.",
    r"ESSENCIAIS PARA O DIA-A-DIA\.",
    r"TUDO O QUE PRECISA PARA UMA LIMPEZA COMPLETA\.",
    r"O COMPLEMENTO PERFEITO PARA O SEU NEGÓCIO\.",
    r"COUNT ON OUR BRANDS\.?",
    r"QUALITY\s+II\s+CONVENIENCE\s+II\s+SUSTAINABILITY\s+II\s+INNOVATION\.?",
    r"AN ENTIRELY NEW TYPE OF BEAUTY\.?",
    r"\bSUCESSO\b",
]

# Cabeçalho de secção: "MERCEARIA II GROCERY", "NIOS E OVOS II DAIRY PRODUCTS AND EGGS"
SECAO_RE = re.compile(
    r"(?:[A-ZÁÂÃÀÉÊÍÓÔÕÚÇ0-9'’&\-/ ]+\s+II\s+)?"
    r"(NON FOOD FOR PROFESSIONALS|DAIRY PRODUCTS AND EGGS|FROZEN FOOD|COLD MEATS|"
    r"FRESH FOOD|CODFISH|BEVERAGES|SPIRITS|HOUSEHOLD|PERSONAL HYGIENE|CLEANING|"
    r"BAZAAR|COMPLEMENTS|HEALTHY FOODS|FACE CARE|BODY CARE|HAIR CARE|GROCERY|TAKE AWAY)"
)

# Palavras que só (ou quase só) aparecem na versão inglesa do nome.
EN_TOKENS = set(
    """
    and with without for the of in on
    milk skimmed semi whole uht powder condensed evaporated yogurt yoghurt cheese butter
    cream eggs egg rice pasta flour sugar salt vinegar honey juice nectar beer wine sparkling
    still spring mineral water oil olive sunflower corn cooking
    tea coffee cocoa chocolate biscuits cookies crackers cereal cereals oats muesli granola
    bread toast flour yeast baking soda
    tomato tomatoes potato potatoes onion onions garlic pepper spices oregano cinnamon vanilla
    beans lentils chickpeas peas corn mushrooms olives pickles asparagus artichoke capers
    tuna sardine sardines cod salmon squid octopus clams mussels lobster crab shrimp prawns
    chicken beef pork lamb turkey duck rabbit bacon ham sausage sausages salami mortadella
    chorizo prosciutto pate meat meats
    frozen vegetables fruit fruits salad soup broth sauce ketchup mustard mayonnaise jam
    marmalade jelly nuts almonds walnuts peanuts raisins dates figs
    detergent detergents bleach soap soaps shampoo conditioner shower toothpaste
    toothbrush deodorant razor shaving cotton tissues toilet paper napkins kitchen towels
    foil aluminium aluminum cling film wrap bags bag bin liners gloves sponge sponges cloth
    broom mop bucket dishwashing fabric softener stain remover disinfectant air freshener
    candles matches lighter batteries bulbs lamp lamps torch tools screws nails paint brush
    notebooks notebook pens pen pencils markers envelopes tape glue scissors stapler folder
    files labels paper cardboard plastic wood stainless steel glass ceramic
    pet dog cat litter sand food treats
    bottle bottles can cans jar jars pack packs box boxes units unit sheets rolls capsules
    sachets sachet slices pieces kg g l ml cl cm mm
    classic white black red green virgin large
    sliced smoked wood leg giblets hen mixed ground minced skewers loins hake redfish
    deep peking balsamic high performance frying packaged sugarfree
    unsalted salted cured buttery sheep creamy dry regular
    fruit fruits apple pear peach mango pineapple passion banana melon watermelon cherry
    plum apricot fig date strawberry raspberry blueberry grape coconut lemon orange
    body hand foot face hair eye lip nail concentrated concentrate creamy peanut syrup
    norwegian iceland icelandic codfish dishwasher washing machine rinse aid liquid fruity
    ammonia multi purpose cleaner neutral alcaline all flowers removing wipes make
    strong hold hairspray nourishing mascara serum coloured protection citrus pure cane
    daytime nighttime regenerating moisturising rejuvenating exfoliating depilatory
    sunscreen bleaching scrub bath goosberry gooseberry soy oat
    wholemeal smooth silky pistachio ice terry fresh deepfrozen
    fried broad sweet pancakes rim block recharge marine electric insecticide mites
    mozambique wild prawn low traditional metallic scrubber wet pulp berliner
    broccoli almond universal roll stick shaped liqueur multipurpose grease cedar abrasive
    ultra easy ironing pre wash cooked biscuit biscuits golden
    unid units rolls scourer fingernail saver metalic scented ply cleansing
    tablets daily sanitary napkin incontinence pants protective layer canine
    droppings collection biodegradable ergonomic hypoallergenic liq lavender pine
    """.split()
)

SPEC_RE = re.compile(
    r"((?:\d+\s*[xX]\s*)?\d+(?:[.,]\d+)?\s*(?:kg|g|gr|l|ml|cl)\b"
    r"|\d+\s*(?:Unid\./Units|Unid\.|Unidades|Folhas/Sheets|Folhas|Rolos/Rolls|Rolos|"
    r"Saquetas|Latas|Cápsulas|Capsulas|Cápsulas)\b[^,;]*"
    r"|\bkg\b)",
    re.IGNORECASE,
)

REF_RE = re.compile(r"(?<![\d.])(\d{5,7})(?![\d.])")


def obter_texto_paginas(url: str, tentativas: int = 4) -> tuple[list[str], dict]:
    """Descarrega o HTML do flipbook e devolve os textos de todas as páginas."""
    erro: Exception | None = None
    html = ""
    for tentativa in range(tentativas):
        try:
            resposta = httpx.get(
                url,
                timeout=60,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (Rui Assistente Loja)"},
            )
            resposta.raise_for_status()
            html = resposta.text
            break
        except Exception as exc:  # rede instável / TLS
            erro = exc
            time.sleep(2 * (tentativa + 1))
    if not html:
        raise RuntimeError(f"Não foi possível ler {url}: {erro}")

    marca = html.find("window.staticSettings")
    if marca < 0:
        raise RuntimeError("Página sem 'window.staticSettings' — não é um flipbook iPaper.")
    dados, _ = json.JSONDecoder().raw_decode(html[html.find("{", marca):])
    paginas = dados.get("pageTexts") or []
    if not paginas:
        raise RuntimeError("O flipbook não expõe texto (catálogo digitalizado como imagem?).")
    meta = {
        "titulo": dados.get("pageTitle") or dados.get("name") or url,
        "paper_id": dados.get("paperId"),
        "paginas": len(paginas),
    }
    return paginas, meta


def detetar_secao(texto: str, anterior: str | None) -> str | None:
    """Identifica a secção a partir do cabeçalho da página."""
    cabecalho = texto[:400].upper()
    for chave, nome in SECOES:
        if chave in cabecalho:
            return nome
    return anterior


def limpar_cabecalho(texto: str) -> str:
    """Remove número de página, slogans e cabeçalho de secção do 1.º item."""
    limpo = texto
    for padrao in RUIDO:
        limpo = re.sub(padrao, " ", limpo, flags=re.IGNORECASE)
    # corta tudo até ao fim do cabeçalho de secção, se existir
    ultimo = None
    for encontro in SECAO_RE.finditer(limpo):
        ultimo = encontro
    if ultimo and ultimo.end() < len(limpo) - 5:
        limpo = limpo[ultimo.end():]
    return _sem_prefixo_layout(re.sub(r"\s+", " ", limpo).strip(" .,-–—|"))


def _sem_prefixo_layout(texto: str) -> str:
    """Descarta números de página e palavras todas em maiúsculas no início."""
    tokens = texto.split()
    while tokens:
        token = tokens[0].strip(".,;:-–—|/")
        if not token or token.isdigit() or (token.isupper() and any(c.isalpha() for c in token)):
            tokens.pop(0)
            continue
        break
    return " ".join(tokens)


def _limpar_repeticoes(texto: str) -> str:
    """Remove palavras/frases repetidas que vêm da versão bilingue."""
    tokens = texto.replace('"', "").replace("“", "").replace("”", "").split()

    # frases repetidas (ex.: "Beira Alta Seia ... Beira Alta Seia")
    for tamanho in (5, 4, 3):
        for i in range(len(tokens) - 2 * tamanho + 1):
            if [t.lower() for t in tokens[i:i + tamanho]] == [
                t.lower() for t in tokens[i + tamanho:i + 2 * tamanho]
            ]:
                tokens = tokens[:i + tamanho]
                break

    i = 0
    while i < len(tokens) - 1:
        if tokens[i].lower() == tokens[i + 1].lower():
            del tokens[i + 1]
            continue
        if i + 3 < len(tokens) and [t.lower() for t in tokens[i:i + 2]] == [
            t.lower() for t in tokens[i + 2:i + 4]
        ]:
            del tokens[i + 2:i + 4]
            continue
        i += 1

    # Remove palavras repetidas não adjacentes (ex.: "Spray WC Spray").
    vistos: set[str] = set()
    unicos = []
    for token in tokens:
        chave = token.strip(".,;:").lower()
        if len(chave) >= 3 and chave in vistos:
            continue
        vistos.add(chave)
        unicos.append(token)
    tokens = unicos

    if len(tokens) >= 3:
        chave = tokens[-1].strip(".,;:").lower()
        anteriores = {t.strip(".,;:").lower() for t in tokens[:-1]}
        if chave.isalnum() and chave in anteriores:
            tokens.pop()
    return " ".join(tokens).strip(" .,-/")


def _e_ingles(token: str) -> bool:
    limpo = re.sub(r"[^\wÀ-ÿ]", "", token).lower()
    if limpo in EN_TOKENS:
        return True
    for parte in re.split(r"[-/&]", token):
        parte = re.sub(r"[^\wÀ-ÿ]", "", parte).lower()
        if parte in EN_TOKENS:
            return True
    return False


def dividir_bilingue(texto: str) -> tuple[str, str]:
    """Separa o nome português da tradução inglesa (quando reconhecível)."""
    tokens = texto.split()
    for i, token in enumerate(tokens[1:], start=1):
        if not _e_ingles(token):
            continue
        cauda = " ".join(tokens[i:])
        # se o início da cauda tem acentos, provavelmente ainda é português
        if re.search(r"[ãõçáéíóúâêôà]", " ".join(tokens[i:i + 2]).lower()):
            continue
        cabeca = " ".join(tokens[:i]).strip(" .,-–—")
        # Evita reduzir um nome todo em inglês a uma única palavra
        # (ex.: "Butter Cookies 454g" → "Butter").
        if i == 1 and _e_ingles(tokens[0]):
            continue
        if not cabeca or len(cauda.split()) < 1:
            continue
        return cabeca, cauda
    return texto, ""


def nome_limpo(texto: str) -> str:
    """Nome final: parte portuguesa + formato (1L, 3kg, 6x25cl...)."""
    portugues, ingles = dividir_bilingue(texto)
    if not ingles:
        return _limpar_repeticoes(_normalizar_unidades(_sem_prefixo_layout(portugues)))

    formato = ""
    if not SPEC_RE.search(portugues):
        encontros = SPEC_RE.findall(ingles)
        if encontros:
            formato = re.sub(r"\s+", " ", encontros[-1]).strip(" .,-–—")

    nome = _limpar_repeticoes(_sem_prefixo_layout(portugues))
    if formato and normalizar(formato) not in normalizar(nome):
        nome = f"{nome} {formato}"
    return _limpar_repeticoes(_normalizar_unidades(nome))


def _normalizar_unidades(texto: str) -> str:
    """Traduz unidades bilingues do folheto para a forma portuguesa."""
    texto = re.sub(r"(?i)unid\./units", "unid.", texto)
    texto = re.sub(r"(?i)rolos/rolls", "rolos", texto)
    texto = re.sub(r"(?i)folhas/sheets", "folhas", texto)
    return texto


def ean13(referencia: str) -> str:
    """EAN-13 válido e determinístico a partir da referência do fornecedor."""
    corpo = "200" + str(referencia).zfill(9)
    soma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(corpo))
    return corpo + str((10 - soma % 10) % 10)


def _semente(referencia: str) -> int:
    return int(hashlib.sha256(referencia.encode()).hexdigest()[:8], 16)


QTD_RE = re.compile(
    r"(?:(?P<mult>\d+)\s*[xX]\s*)?(?P<qtd>\d+(?:[.,]\d+)?)\s*(?P<unidade>kg|g|gr|l|ml|cl)\b",
    re.IGNORECASE,
)


def _quantidade(nome: str) -> float | None:
    """Converte o formato do nome em litros ou quilos."""
    encontro = QTD_RE.search(nome)
    if not encontro:
        return None
    valor = float(encontro.group("qtd").replace(",", "."))
    multiplicador = int(encontro.group("mult") or 1)
    unidade = encontro.group("unidade").lower()
    if unidade in ("g", "gr"):
        valor /= 1000
    elif unidade == "ml":
        valor /= 1000
    elif unidade == "cl":
        valor /= 100
    return valor * multiplicador


def preco_simulado(referencia: str, secao: str | None, nome: str) -> float:
    """Preço plausível por unidade. Simulado — não vem do fornecedor."""
    semente = _semente(referencia)
    n = normalizar(nome)
    quantidade = _quantidade(nome)

    taxa: float | None = None
    if re.search(r"\bazeite\b", n):
        taxa = 8.5
    elif re.search(r"\boleo\b", n):
        taxa = 2.4
    elif re.search(r"\bvinagre\b", n):
        taxa = 1.8
    elif re.search(r"\bleite\b", n):
        taxa = 0.85
    elif re.search(r"\bagua\b", n):
        taxa = 0.4
    elif re.search(r"\b(sumo|nectar|refrigerante)\b", n):
        taxa = 1.3
    elif re.search(r"\bcerveja\b", n):
        taxa = 2.2
    elif re.search(r"\bvinho\b", n):
        taxa = 5.0
    elif re.search(r"\bcafe\b", n):
        taxa = 12.0
    elif re.search(r"\b(arroz|massa|esparguete)\b", n):
        taxa = 1.6
    elif re.search(r"\b(acucar|farinha)\b", n):
        taxa = 1.1
    elif re.search(r"\bmanteiga\b", n):
        taxa = 8.5
    elif re.search(r"\bqueijo\b", n):
        taxa = 9.5
    elif re.search(r"\bnatas?\b", n):
        taxa = 3.2
    elif re.search(r"\biogurte\b", n):
        taxa = 3.0
    elif re.search(r"\bchocolate\b", n):
        taxa = 9.0
    elif re.search(r"\b(fiambre|chourico|chouricao|paio|presunto)\b", n):
        taxa = 8.0
    elif re.search(r"\bmortadela\b", n):
        taxa = 5.0
    elif re.search(r"\b(whisky|gin|vodka|rum|licor|aguardente)\b", n):
        taxa = 15.0
    elif re.search(r"\bbacalhau\b", n):
        taxa = 9.5
    elif re.search(r"\bgelado\b", n):
        taxa = 6.0
    elif secao in ("Drogaria e Limpeza", "Limpeza", "Higiene Pessoal"):
        taxa = 2.6
    elif secao in ("Congelados",):
        taxa = 4.0
    elif secao in ("Charcutaria", "Bacalhau"):
        taxa = 6.0
    elif secao in ("Laticínios e Ovos", "Bebidas", "Mercearia"):
        taxa = 1.4

    if quantidade and taxa:
        valor = quantidade * taxa
        valor = max(valor, 0.59)
        valor *= 0.9 + (semente % 21) / 100  # variação determinística de ±10%
        preco = round(valor, 2)
    else:
        base = 1.49 if secao in ("Drogaria e Limpeza", "Limpeza", "Higiene Pessoal", "Bazar") else 1.09
        preco = round(base + (semente % 400) / 100, 2)

    return min(preco, 99.99)


def mapear_localizacao(nome: str, secao: str | None) -> tuple[str, str] | None:
    """Sugere setor/corredor a partir da secção e de palavras do nome.

    Segue a organização descrita em data/docs_loja/guia_planta.md.
    Devolve None quando a loja não tem zona equivalente (ex.: talho, ménage).
    """
    n = normalizar(nome)

    # animais de companhia aparecem em várias secções do catálogo
    if re.search(r"\b(cao|caes|gato|gatos|racao|petisco|areia para gato|areia de gato)\b", n):
        return "Setor Não Alimentar", "NA5"

    if secao == "Mercearia":
        if re.search(
            r"\b(cafe|cha|cereais|bolacha|biscoito|torrada|tosta|aveia|granola|muesli|"
            r"croissant|chocolate|amendoim|frutos secos|batata frita|aperitivo|snack|pipocas)\b",
            n,
        ):
            return "Setor Alimentar", "A3"
        if re.search(r"\b(arroz|massa|massas|esparguete|cotovelo|macarrao|azeite|oleo)\b", n):
            return "Setor Alimentar", "A1"
        if re.search(r"\b(acucar|farinha|sal|vinagre|mel)\b", n):
            return "Setor Alimentar", "A5"
        return "Setor Alimentar", "A2"

    if secao == "Bebidas":
        if re.search(r"\b(licor|aguardente|porto|moscatel|brandy)\b", n):
            return "Garrafeira", "G4"
        if re.search(r"\b(whisky|gin|vodka|rum|destilado)\b", n):
            return "Garrafeira", "G3"
        if re.search(r"\b(espumante|champanhe|rose|sangria)\b", n):
            return "Garrafeira", "G2"
        if re.search(r"\b(vinho|tinto|branco|verde|maduro|colheita)\b", n):
            return "Garrafeira", "G1"
        return "Setor Alimentar", "A6"

    if secao == "Destilados":
        if re.search(r"\b(licor|aguardente|porto|moscatel|brandy)\b", n):
            return "Garrafeira", "G4"
        return "Garrafeira", "G3"

    if secao == "Laticínios e Ovos":
        return "Setor Alimentar", "A4"

    if secao == "Congelados":
        if re.search(r"\b(gelado|pescada|pescado|peixe|bacalhau|camarao|marisco|salmao)\b", n):
            return "Congelados", "C2"
        return "Congelados", "C1"

    if secao == "Charcutaria":
        if re.search(r"\b(fiambre|mortadela|salsicha|bacon)\b", n):
            return "Charcutaria", "CH2"
        if re.search(r"\b(salmao|bacalhau|parmesao|azeitona)\b", n):
            return "Charcutaria", "CH3"
        return "Charcutaria", "CH1"

    if secao == "Bacalhau":
        return "Charcutaria", "CH3"

    if secao == "Saudável":
        return "Setor Alimentar", "A3"

    if secao in ("Drogaria e Limpeza", "Limpeza"):
        if re.search(r"\b(papel higienico|guardanapo|saco|sacos|toalha|rolo|rolos|toalhita)\b", n):
            return "Setor Não Alimentar", "NA2"
        return "Setor Não Alimentar", "NA1"

    if secao in ("Higiene Pessoal", "Cuidados de Rosto", "Cuidados de Corpo", "Cuidados de Cabelo"):
        return "Setor Não Alimentar", "NA3"

    if secao == "Bazar":
        # a loja demo não tem zona de bazar/papelaria descartável
        return None

    return None


def extrair_artigos(paginas: list[str], fonte: str) -> tuple[list[dict], dict]:
    """Converte os textos das páginas em linhas de catálogo."""
    artigos: list[dict] = []
    vistos: set[str] = set()
    nomes_vistos: set[tuple[str, str]] = set()
    secao_atual: str | None = None
    estatisticas = {
        "paginas": len(paginas),
        "primeiro_item_descartado": 0,
        "sem_localizacao": 0,
        "duplicados": 0,
        "suspeitos": 0,
    }

    for indice, texto in enumerate(paginas):
        if not texto.strip():
            continue
        secao_atual = detetar_secao(texto, secao_atual)

        # remove ids longos de links do flipbook (8+ dígitos)
        texto = re.sub(r"(?<![\d.])\d{8,}(?![\d.])", " ", texto)

        partes = REF_RE.split(texto)
        for posicao in range(1, len(partes), 2):
            referencia = partes[posicao]
            corpo = partes[posicao - 1]

            primeiro = posicao == 1
            if primeiro:
                corpo = limpar_cabecalho(corpo)
            else:
                corpo = re.sub(r"\s+", " ", corpo).strip()

            if len(referencia) not in (5, 6, 7) or referencia in vistos:
                continue

            corpo = re.sub(r"\s+", " ", corpo).strip(" .,-–—|")
            if len(re.sub(r"[^A-Za-zÀ-ÿ]", "", corpo)) < 3:
                if primeiro:
                    estatisticas["primeiro_item_descartado"] += 1
                continue
            # nomes todos em maiúsculas são cabeçalhos, não artigos
            if corpo.isupper() and len(corpo.split()) <= 6:
                if primeiro:
                    estatisticas["primeiro_item_descartado"] += 1
                continue
            # restos de slogans/layout que não são produtos
            if re.search(r"\bII\b|COUNT ON OUR BRANDS|ENTIRELY NEW TYPE", corpo):
                estatisticas["suspeitos"] += 1
                continue

            nome = nome_limpo(corpo)
            if len(nome) < 3 or len(nome) > 90:
                estatisticas["suspeitos"] += 1
                continue

            local = mapear_localizacao(nome, secao_atual)
            if local is None:
                estatisticas["sem_localizacao"] += 1
                continue

            chave_nome = (secao_atual or "", normalizar(nome))
            if chave_nome in nomes_vistos:
                estatisticas["duplicados"] += 1
                continue

            setor, corredor = local
            vistos.add(referencia)
            nomes_vistos.add(chave_nome)
            semente = _semente(referencia)
            stock_linear = 6 + semente % 30
            stock_armazem = 12 + (semente // 7) % 60
            estado = "sem_stock" if semente % 23 == 0 else "ativo"
            if estado == "sem_stock":
                stock_linear = 0

            artigos.append(
                {
                    "id_artigo": f"FORN{referencia}",
                    "codigo_barras": ean13(referencia),
                    "nome": nome,
                    "marca": "",
                    "setor": setor,
                    "corredor_rua": corredor,
                    "modulo": "",
                    "prateleira": "",
                    "loc_simplificada": (
                        f"{setor}, Corredor {corredor}"
                        if corredor[0] in "ACGN"
                        else f"{setor}, {corredor}"
                    ),
                    "stock_linear": stock_linear,
                    "stock_armazem": stock_armazem,
                    "preco_pvp": f"{preco_simulado(referencia, secao_atual, nome):.2f}",
                    "estado": estado,
                    "atualizado_em": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "referencia_fornecedor": referencia,
                    "secao_fornecedor": secao_atual or "",
                    "fonte": fonte,
                    "localizacao_a_confirmar": "sim",
                }
            )

    return artigos, estatisticas


def escrever_staging(artigos: list[dict], destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", encoding="utf-8-sig", newline="") as ficheiro:
        escritor = csv.DictWriter(ficheiro, fieldnames=CABECALHO, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(artigos)


def resumo(artigos: list[dict], estatisticas: dict) -> None:
    por_secao: dict[str, int] = {}
    for artigo in artigos:
        por_secao[artigo["secao_fornecedor"]] = por_secao.get(artigo["secao_fornecedor"], 0) + 1

    print(f"Páginas lidas: {estatisticas['paginas']}")
    print(f"Artigos extraídos: {len(artigos)}")
    print(f"Sem localização na planta (ignorados): {estatisticas['sem_localizacao']}")
    print(f"Duplicados ignorados: {estatisticas['duplicados']}")
    print(f"Textos suspeitos ignorados: {estatisticas['suspeitos']}")
    print("\nPor secção:")
    for secao, total in sorted(por_secao.items(), key=lambda par: -par[1]):
        print(f"  {total:4d}  {secao}")

    print("\nAmostra:")
    for artigo in artigos[:12]:
        print(
            f"  {artigo['codigo_barras']}  {artigo['nome'][:52]:52s} "
            f"{artigo['corredor_rua']:8s} {artigo['preco_pvp']} EUR"
        )
    print("\nNota: EAN, preço e stock são simulados; a localização é sugerida e deve ser confirmada.")


def aplicar(staging: Path, db: Path) -> None:
    """Backup da base e importação do staging."""
    if not db.exists():
        raise SystemExit(f"Base de dados inexistente: {db}")
    pasta_backup = db.parent / "backups"
    pasta_backup.mkdir(parents=True, exist_ok=True)
    backup = pasta_backup / f"{db.stem}_{datetime.now():%Y%m%d_%H%M%S}{db.suffix}"
    backup.write_bytes(db.read_bytes())

    info = importar_csv(db, staging)
    with ligar(db) as conn:
        total = conn.execute("SELECT COUNT(*) FROM artigos").fetchone()[0]
        forn = conn.execute(
            "SELECT COUNT(*) FROM artigos WHERE id_artigo LIKE 'FORN%'"
        ).fetchone()[0]
    print(f"Backup: {backup}")
    print(f"Importados/atualizados: {info['importados']} | total: {total} | do fornecedor: {forn}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extrai catálogo iPaper para staging do Rui.")
    parser.add_argument("--url", action="append", required=True, help="Link do flipbook (repetir para vários).")
    parser.add_argument("--staging", default="", help="Ficheiro CSV de saída.")
    parser.add_argument("--aplicar", action="store_true", help="Importa o staging para a base (com backup).")
    parser.add_argument("--db", default=str(config.DB_PATH), help="Base de dados SQLite de destino.")
    parser.add_argument("--resumo", action="store_true", help="Mostra apenas o resumo e a amostra.")
    args = parser.parse_args()

    todos: list[dict] = []
    for url in args.url:
        print(f"A ler {url} ...")
        paginas, meta = obter_texto_paginas(url)
        print(f"  {meta['titulo'][:60]} | {meta['paginas']} páginas")
        artigos, estatisticas = extrair_artigos(paginas, url)
        resumo(artigos, estatisticas)
        todos.extend(artigos)

    # remove duplicados entre catálogos (mesma referência)
    unicos: dict[str, dict] = {}
    for artigo in todos:
        unicos.setdefault(artigo["id_artigo"], artigo)
    todos = list(unicos.values())

    print(f"\nTOTAL único: {len(todos)} artigos")

    if args.staging:
        destino = Path(args.staging)
        escrever_staging(todos, destino)
        print(f"Staging escrito: {destino}")

    if args.aplicar:
        if not args.staging:
            raise SystemExit("--aplicar exige --staging.")
        aplicar(Path(args.staging), Path(args.db))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
