"""Pesquisa em cascata: código de barras → catálogo → documentação → resposta."""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

from . import config
from .database import (
    artigos_por_categoria,
    buscar_por_codigo,
    buscar_texto,
    normalizar,
    radicais,
    registar_log,
    resolver_categoria,
    tokens_compativeis,
    tokens_relevantes,
    vocabulario_catalogo,
)
from .llm_client import OllamaClient
from .rag_store import RagStore

LIMIAR_ARTIGO = 65.0
LIMIAR_DOCUMENTO = 0.14

INTENCAO_PRECO = re.compile(
    r"\b(preco|precos|quanto custa|quanto custam|quanto e|quanto fica|quanto vale|valor|custa|custam)\b"
)
INTENCAO_ESPACIAL = re.compile(
    r"\b(onde|fica|ficam|localizacao|localizar|chegar|chego|corredor|setor|planta|mapa|zona)\b"
)
INTENCAO_CONCEITUAL = re.compile(
    r"\b(como|qual|quais|posso|devo|preciso|quando|porque|horario|horarios|"
    r"funciona|abre|fecha|devolver|devolucao|garantia|pagamento|encomenda|entrega|"
    r"acessibilidade|informacao)\b|o que|para que"
)

_CODIGO_EAN = re.compile(r"\b\d{8,13}\b")
_CODIGO_INTERNO = re.compile(r"\b([A-Za-z]{2,5}\d{3,6})\b")

_ROTULOS_ESTADO = {
    "ativo": "ativo",
    "sem_stock": "sem stock",
    "nao_trabalhado": "não trabalhado",
}

# Variações de fechamento para evitar respostas robotizadas/repetitivas.
_FECHAMENTOS_CLIENTE = [
    " Posso ajudar em mais alguma coisa?",
    " Precisa de mais alguma coisa?",
    " Mais alguma coisa que possa pesquisar por si?",
    " Fico à disposição se precisar de mais algo.",
    " Está à vontade para pedir mais alguma ajuda.",
]

# Expressões de intenção/ruído que não ajudam a identificar o artigo.
_RUIDO = re.compile(
    r"\b(?:"
    r"quanto\s+(?:custa|custam|vale|valem|fica|e)|"
    r"qual\s+e\s+o\s+preco|"
    r"precos?|valor|"
    r"onde\b|onde\s+(?:fica|ficam|e|estao)|"
    r"quero|queria|gostaria|procuro|preciso|"
    r"podes?\s+(?:dizer|indicar|ajudar)|"
    r"encontrar|localizar|comprar|"
    r"por\s+favor|obrigado|obrigada|me\s+ajuda|"
    r"ola|oi|bom\s+dia|boa\s+tarde|boa\s+noite|"
    r"rui\b|"
    r"tem|tens|ha|existe|existem"
    r")\b"
)


def _limpar_consulta(termo: str) -> str:
    alvo = normalizar(termo)
    alvo = _RUIDO.sub(" ", alvo)
    # Remove artigos iniciais (pode haver mais do que um após o ruído).
    for _ in range(3):
        novo = re.sub(r"^(?:o|a|os|as|um|uma|uns|umas)\s+", "", alvo.strip())
        if novo == alvo:
            break
        alvo = novo
    alvo = re.sub(r"\s+", " ", alvo).strip(" ?!.,;:-")
    return alvo or normalizar(termo)


def _carregar_zonas() -> list[dict]:
    try:
        mapa = json.loads(config.MAPA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return mapa.get("zonas", [])


ZONAS = _carregar_zonas()
POR_CODIGO = {zona["codigo"]: zona for zona in ZONAS}

_ALIASES_ZONA = {
    "espaco aberto de frescos": "Padaria",
    "padaria e pastelaria": "Padaria",
    "frutaria e legumes": "Frutaria",
    "nao alimentar": "NA1",
    "peixaria": "Peixaria",
    "padaria": "Padaria",
    "pastelaria": "Padaria",
    "frutaria": "Frutaria",
    "frutas": "Frutaria",
    "legumes": "Frutaria",
    "caixa": "Caixas",
    "caixas": "Caixas",
    "entrada": "Entrada",
    "saida": "Saída",
    "atendimento": "Atendimento",
    "armazem": "Armazém",
    "rececao": "Receção",
    "charcutaria": "CH1",
    "congelados": "C1",
    "garrafeira": "G1",
    "alimentar": "A1",
    "frescos": "Padaria",
}


def _preco(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:.2f}".replace(".", ",") + " €"


def _marca(artigo: dict) -> str:
    marca = (artigo.get("marca") or "").strip()
    return f" ({marca})" if marca else ""


def extrair_codigo(texto: str) -> str | None:
    """Deteta um código de barras (8–13 dígitos) ou código interno no texto."""
    encontrado = _CODIGO_EAN.search(texto or "")
    if encontrado:
        return encontrado.group(0)
    encontrado = _CODIGO_INTERNO.search(texto or "")
    if encontrado:
        return encontrado.group(1).upper()
    return None


def _zona_da_pergunta(termo_norm: str) -> dict | None:
    """Identifica uma zona da planta referida na pergunta."""
    if not termo_norm:
        return None

    for alias, codigo in sorted(_ALIASES_ZONA.items(), key=lambda par: -len(par[0])):
        if re.search(rf"\b{re.escape(alias)}\b", termo_norm):
            return POR_CODIGO.get(codigo)

    for zona in ZONAS:
        if re.search(rf"\b{re.escape(normalizar(zona['codigo']))}\b", termo_norm):
            return zona
    return None


def _primeira_zona_nos_documentos(documentos: list[dict]) -> list[str]:
    """Destaca a zona mencionada mais cedo no texto (a que responde à pergunta)."""
    for documento in documentos[:2]:
        texto = normalizar(documento.get("texto", ""))
        melhor: tuple[int, str] | None = None

        for alias, codigo in _ALIASES_ZONA.items():
            encontrado = re.search(rf"\b{re.escape(alias)}\b", texto)
            if encontrado and (melhor is None or encontrado.start() < melhor[0]):
                melhor = (encontrado.start(), codigo)

        for zona in ZONAS:
            codigo_n = normalizar(zona["codigo"])
            encontrado = re.search(rf"\b{re.escape(codigo_n)}\b", texto)
            if encontrado and (melhor is None or encontrado.start() < melhor[0]):
                melhor = (encontrado.start(), zona["codigo"])

        if melhor:
            return [melhor[1]]
    return []


_TERMOS_IGNORADOS_DOC = {
    "onde", "fica", "ficam", "estao", "esta", "sao", "e", "qual", "quais",
    "como", "porque", "quando", "posso", "devo", "deve", "fazer", "saber",
}


def _documento_relevante(termo: str, documento: dict) -> bool:
    """Evita usar documentação que não partilha nenhuma palavra com a pergunta."""
    termos = {
        token
        for token in normalizar(termo).split()
        if len(token) >= 3 and token not in _TERMOS_IGNORADOS_DOC
    }
    if not termos:
        return True
    palavras = [
        palavra
        for palavra in normalizar(documento.get("texto", "")).split()
        if len(palavra) >= 3
    ]
    return any(
        tokens_compativeis(termo_doc, palavra)
        for termo_doc in termos
        for palavra in palavras
    )


def _artigo_publico(perfil: str, artigo: dict) -> dict:
    if perfil == "colaborador":
        return {
            chave: artigo.get(chave)
            for chave in (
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
            )
        }
    return {
        "nome": artigo.get("nome"),
        "marca": artigo.get("marca"),
        "setor": artigo.get("setor"),
        "loc_simplificada": artigo.get("loc_simplificada"),
        "preco_pvp": artigo.get("preco_pvp"),
        "estado": artigo.get("estado"),
    }


def _zona_do_artigo(artigo: dict) -> list[str]:
    corredor = (artigo.get("corredor_rua") or "").strip()
    if corredor in POR_CODIGO:
        return [corredor]
    alvo = normalizar(corredor)
    for zona in ZONAS:
        if alvo and alvo in (normalizar(zona["codigo"]), normalizar(zona["setor"])):
            return [zona["codigo"]]
    return []


def _resultado_do_artigo(artigo: dict, duvida_preco: bool) -> str:
    if artigo.get("estado") == "nao_trabalhado":
        return "nao_encontrado"
    if duvida_preco:
        return "duvida_preco"
    if artigo.get("estado") == "sem_stock":
        return "sem_stock"
    return "encontrado"


def _resposta_cliente(artigo: dict, duvida_preco: bool) -> str:
    nome = artigo["nome"]
    marca = _marca(artigo)
    estado = artigo.get("estado")
    local = artigo.get("loc_simplificada") or f"{artigo['setor']}, {artigo['corredor_rua']}"

    if estado == "nao_trabalhado":
        return (
            f"O artigo {nome}{marca} não consta no sortido atual da nossa loja. "
            "Posso sugerir um corredor com produtos semelhantes ou, se preferir, "
            "falar com um colaborador da secção para confirmar alternativas."
        )

    if estado == "sem_stock":
        resposta = (
            f"O artigo {nome}{marca} faz parte do nosso sortido, mas neste momento "
            "não temos unidades disponíveis em loja. Pode confirmar com um colaborador "
            f"da secção ({artigo['setor']}) — pode haver reposição prevista."
        )
        if duvida_preco:
            resposta += (
                f" O preço registado é {_preco(artigo.get('preco_pvp'))}, mas promoções ativas, "
                "folhetos ou atualizações recentes podem alterar o valor final; "
                "confirme num terminal de consulta, na caixa ou com um colaborador."
            )
        return resposta

    resposta = f"Encontrei o artigo {nome}{marca}. Está no {local}."

    if artigo.get("stock_linear") == 0 and (artigo.get("stock_armazem") or 0) > 0:
        resposta += (
            " As unidades expostas podem estar em reposição; se não encontrar, "
            "peça apoio a um colaborador da secção."
        )

    if duvida_preco:
        resposta += (
            f" O preço registado é {_preco(artigo.get('preco_pvp'))}, mas promoções ativas, "
            "folhetos ou atualizações recentes podem alterar o valor final. "
            "Confirme num terminal de consulta, na caixa ou com um colaborador."
        )

    resposta += random.choice(_FECHAMENTOS_CLIENTE)
    return resposta


def _resposta_colaborador(artigo: dict, duvida_preco: bool) -> str:
    estado = _ROTULOS_ESTADO.get(artigo.get("estado"), artigo.get("estado"))
    linhas = [
        f"Artigo: {artigo['nome']}{_marca(artigo)}",
        f"ID interno: {artigo['id_artigo']} | EAN: {artigo.get('codigo_barras') or '—'}",
        (
            "Localização: "
            f"{artigo['setor']} · Corredor {artigo['corredor_rua']} · "
            f"Módulo {artigo.get('modulo') or '—'} · Prateleira {artigo.get('prateleira') or '—'}"
        ),
        f"Stock: linear {artigo.get('stock_linear', 0)} un · armazém {artigo.get('stock_armazem', 0)} un",
        f"Estado: {estado} | PVP: {_preco(artigo.get('preco_pvp'))}",
    ]

    if artigo.get("estado") == "sem_stock":
        linhas.append("⚠ Sem unidades em linear — atenção de reposição.")
    elif artigo.get("estado") == "nao_trabalhado":
        linhas.append("⚠ Artigo não trabalhado — não consta no sortido atual.")
    elif (artigo.get("stock_linear") or 0) == 0 and (artigo.get("stock_armazem") or 0) > 0:
        linhas.append("⚠ Linear a zero mas com stock em armazém — repor.")

    if duvida_preco:
        linhas.append(
            f"⚠ Dúvida de preço registada. Validar {_preco(artigo.get('preco_pvp'))} "
            "no sistema central antes de confirmar ao cliente."
        )

    return "\n".join(linhas)


def _resposta_zona(perfil: str, zona: dict) -> str:
    if perfil == "colaborador":
        return (
            f"Zona: {zona['nome']}\n"
            f"Código da planta: {zona['codigo']}\n"
            f"Referência: {zona.get('referencia') or '—'}"
        )
    return (
        f"Segundo a planta da loja: {zona['nome']} — {zona.get('referencia') or ''} "
        "Se quiser, posso indicar também um produto específico."
    )


def _resposta_documentos_cliente(documentos: list[dict]) -> str:
    texto = documentos[0]["texto"].strip().replace("**", "")
    if len(texto) > 700:
        corte = texto[:700].rsplit(".", 1)[0]
        texto = (corte or texto[:700]).strip() + "."
    return (
        "Segundo a informação da loja:\n\n"
        f"{texto}\n\n"
        "Se precisar de mais detalhes, posso indicar o corredor exato ou pode falar com um colaborador."
    )


def _resposta_documentos_colaborador(documentos: list[dict]) -> str:
    linhas = ["Informação da documentação da loja:"]
    for documento in documentos[:2]:
        linhas.append(
            f"\n[{documento['titulo']} · {documento['fonte']}]\n{documento['texto'].strip()}"
        )
    return "\n".join(linhas)


_TERMOS_FUNCIONAIS = {
    "setor", "corredor", "corredores", "zona", "produto", "artigo", "loja",
    "marca", "tipo", "onde", "qual", "quais", "que", "mais", "coisa", "secao",
}


def _palavra_conhecida(palavra: str, vocabulario: frozenset[str]) -> bool:
    """Verifica se a palavra existe no catálogo (tolerando apenas plurais).

    Mais estrito do que `tokens_compativeis`: não usa semelhança difusa, para
    que uma marca desconhecida (ex.: "noval" vs "nova") não passe por engano.
    """
    return any(
        palavra == existente or radicais(palavra) & radicais(existente)
        for existente in vocabulario
    )


def _artigo_unico_por_termo(
    db_path: Path | str, resultados: list[dict], alvo: str
) -> tuple[dict | None, set[str]]:
    """Identifica o artigo mais próximo de um termo conhecido.

    Serve para perguntas como "cafe sical" (o café existe, a marca não) ou
    "setor do cafe" (a que corredor pertence). Devolve o artigo e as palavras
    que não existem em nenhum nome/marca do catálogo (provável marca em falta).
    Quando há vários artigos compatíveis, escolhe o de melhor pontuação e nome
    mais curto (o mais genérico), em vez de desistir.
    """
    palavras = tokens_relevantes(alvo) - _TERMOS_FUNCIONAIS
    if not palavras:
        return None, set()

    vocabulario = vocabulario_catalogo(str(db_path))
    conhecidas = {
        palavra
        for palavra in palavras
        if _palavra_conhecida(palavra, vocabulario)
    }
    desconhecidas = {
        palavra for palavra in palavras - conhecidas if palavra.isalpha()
    }
    if not conhecidas:
        return None, set()

    nucleo = []
    for artigo in resultados:
        palavras_artigo = tokens_relevantes(
            f"{artigo['nome']} {artigo.get('marca') or ''}"
        )
        if any(
            tokens_compativeis(palavra, candidata)
            for palavra in conhecidas
            for candidata in palavras_artigo
        ):
            nucleo.append(artigo)

    candidatos = [artigo for artigo in nucleo if float(artigo.get("score") or 0) >= 55]
    if not candidatos:
        return None, set()

    def prioridade(artigo: dict) -> tuple:
        palavras_artigo = tokens_relevantes(
            f"{artigo['nome']} {artigo.get('marca') or ''}"
        )
        cobertas = sum(
            1
            for palavra in conhecidas
            if any(tokens_compativeis(palavra, candidata) for candidata in palavras_artigo)
        )
        return (
            cobertas,
            round(float(artigo.get("score") or 0) - (3.5 if artigo["id_artigo"].startswith("FORN") else 0.0), 1),
            not artigo["id_artigo"].startswith("FORN"),
            -len(tokens_relevantes(artigo["nome"])),
            -len(artigo["nome"]),
        )

    return max(candidatos, key=prioridade), desconhecidas


def _resposta_marca_em_falta(
    perfil: str, artigo: dict, marcas: set[str], duvida_preco: bool
) -> str:
    lista = ", ".join(sorted(marca.capitalize() for marca in marcas))
    local = artigo.get("loc_simplificada") or f"{artigo['setor']}, {artigo['corredor_rua']}"
    nome = f"{artigo['nome']}{_marca(artigo)}"

    if perfil == "colaborador":
        aviso = (
            f"⚠ Marca {lista} não consta no catálogo — artigo alternativo mais próximo."
        )
        return f"{aviso}\n{_resposta_colaborador(artigo, duvida_preco)}"

    resposta = (
        f"Não tenho a marca {lista} no catálogo. O artigo mais próximo é "
        f"{nome}, no {local}."
    )
    if artigo.get("estado") == "sem_stock":
        resposta += " Neste momento está sem unidades disponíveis em loja."
    if duvida_preco:
        resposta += (
            f" O preço registado é {_preco(artigo.get('preco_pvp'))}, mas promoções "
            "ativas ou atualizações recentes podem alterar o valor; confirme na caixa "
            "ou com um colaborador."
        )
    else:
        resposta += (
            " Se procura outra marca ou variedade, posso indicar o corredor ou "
            "chamar um colaborador da secção."
        )
    return resposta


def _sugestoes_alternativas(resultados: list[dict], termo: str) -> list[dict]:
    palavras_pergunta = tokens_relevantes(termo)
    sugestoes = []
    for artigo in resultados:
        score = float(artigo.get("score") or 0)
        if not 55 <= score < LIMIAR_ARTIGO:
            continue
        palavras_artigo = tokens_relevantes(f"{artigo['nome']} {artigo.get('marca') or ''}")
        if not (palavras_pergunta & palavras_artigo):
            continue
        sugestoes.append(
            {
                "nome": artigo["nome"],
                "marca": artigo.get("marca"),
                "loc_simplificada": artigo["loc_simplificada"],
                "score": artigo.get("score"),
            }
        )
    return sugestoes[:3]


def _sem_resultado(perfil: str, termo: str, alternativas: list[dict]) -> str:
    if perfil == "cliente":
        resposta = (
            f"Não encontrei \"**{termo}**\" no catálogo da loja. "
            "Pode indicar-me o nome exato do produto ou a marca?"
        )
        if alternativas:
            nomes = ", ".join(alternativa["nome"] for alternativa in alternativas)
            resposta += f" Temos artigos semelhantes: {nomes}."
        resposta += " Se preferir, posso sugerir o setor mais próximo ou um colaborador pode ajudar."
        return resposta

    resposta = f"Sem correspondência para \"**{termo}**\" no catálogo nem na documentação."
    if alternativas:
        linhas = [
            f"- {alternativa['nome']} ({alternativa.get('marca') or 'sem marca'}) — "
            f"{alternativa['loc_simplificada']} (score {alternativa.get('score')})"
            for alternativa in alternativas
        ]
        resposta += "\nSugestões por similaridade:\n" + "\n".join(linhas)
    resposta += "\nRecomendo validação manual ou pesquisa por EAN."
    return resposta


def _termo_eh_categoria(alvo: str, artigo: dict) -> bool:
    """Deteta se a pesquisa parece ser uma categoria genérica (ex.: 'fraldas descartáveis')
    em vez de um produto específico.

    Só é considerado produto específico quando há correspondência exata ao nome
    do artigo. Qualquer outra coisa (ex.: 'fraldas', 'fraldas descartáveis') é
    tratada como categoria genérica — responde só com o corredor, sem card.
    """
    if not alvo:
        return False

    # Só é produto específico se houver correspondência exata ao nome.
    if _correspondencia_exata(alvo, artigo):
        return False

    return True


def _correspondencia_exata(termo_norm: str, artigo: dict) -> bool:
    """Verifica se o termo pesquisado corresponde exatamente ao nome do artigo."""
    nome_artigo = normalizar(artigo.get("nome", ""))
    marca = normalizar(artigo.get("marca") or "")
    combinado = f"{nome_artigo} {marca}".strip()
    return termo_norm == nome_artigo or termo_norm == combinado


def _resumir_nome(nome: str, max_palavras: int = 4) -> str:
    """Encurta nomes longos para exibição em listas de itens relacionados."""
    palavras = nome.split()
    if len(palavras) <= max_palavras:
        return nome
    return " ".join(palavras[:max_palavras]) + "…"


def _artigos_relacionados_corredor(
    db_path: Path | str, artigo: dict, termo: str, limite: int = 5
) -> list[dict]:
    """Busca artigos no mesmo setor/corredor que estejam relacionados ao termo."""
    from .database import ligar, _artigo_para_dict

    setor = artigo.get("setor")
    corredor = artigo.get("corredor_rua")
    id_artigo = artigo.get("id_artigo")
    termos = tokens_relevantes(termo)

    palavras_chave = {
        "fralda", "fraldas", "toalhita", "toalhitas", "lenço", "lenços",
        "bebe", "bebê", "higiene", "papel", "higienico",
    }

    resultados: list[dict] = []
    with ligar(db_path) as conn:
        linhas = conn.execute(
            "SELECT * FROM artigos WHERE setor = ? AND id_artigo != ? ORDER BY nome",
            (setor, id_artigo),
        ).fetchall()

    for linha in linhas:
        art = _artigo_para_dict(linha)
        nome_n = normalizar(art["nome"])
        marca_n = normalizar(art["marca"] or "")
        combinado = f"{nome_n} {marca_n}".strip()

        relevante = False
        for t in termos:
            if t in nome_n or t in marca_n or t in combinado:
                relevante = True
                break
        if not relevante:
            for pc in palavras_chave:
                if pc in nome_n or pc in marca_n:
                    relevante = True
                    break

        if relevante:
            art["score"] = 50.0
            art["nome_resumido"] = _resumir_nome(art["nome"])
            resultados.append(art)

    return resultados[:limite]


_PALAVRAS_IGNORAR_CATEGORIA = {
    "o", "a", "os", "as", "um", "uma", "uns", "umas",
    "onde", "fica", "ficam", "esta", "estao", "tem", "tens", "temos", "tenham", "tenho", "tenha", "ter",
    "ha", "existe", "existem",
    "quero", "queria", "gostaria", "procuro", "preciso",
    "encontrar", "localizar", "comprar", "rui",
}

_CONECTORES_CATEGORIA = {"em", "no", "na", "de", "do", "da", "corredor", "setor"}


def _zona_contexto_categoria(termo_alvo: str) -> dict | None:
    """Deteta um código de corredor/zona no texto (ex.: 'bebidas em g1')."""
    for token in termo_alvo.split():
        for codigo, zona in POR_CODIGO.items():
            if normalizar(codigo) == token:
                return zona
    return None


def _artigo_na_zona(artigo: dict, zona: dict) -> bool:
    return normalizar(artigo.get("corredor_rua")) == normalizar(zona.get("codigo"))


def _categorias_do_corredor(
    db_path: Path | str, setor: str, corredor: str, excluir: str | None = None
) -> list[str]:
    """Busca as categorias únicas presentes num corredor."""
    from .database import ligar

    categorias_genéricas = {"geral", "alimentar", "não alimentar", "setor alimentar", "setor não alimentar", "ambiente"}
    categorias: set[str] = set()
    setor_normalizado = setor.strip().lower()
    with ligar(db_path) as conn:
        # Só sugere categorias com pelo menos 2 artigos no corredor: evita
        # associações estranhas causadas por um único artigo mal classificado.
        linhas = conn.execute(
            """
            SELECT categoria FROM artigos
            WHERE setor = ? AND corredor_rua = ?
              AND categoria IS NOT NULL AND categoria <> ''
              AND categoria <> 'Geral'
            GROUP BY categoria
            HAVING COUNT(*) >= 2
            """,
            (setor, corredor),
        ).fetchall()
    for (cat,) in linhas:
        if not cat:
            continue
        cat_normalizada = cat.strip()
        cat_lower = cat_normalizada.lower()
        if cat_lower in categorias_genéricas:
            continue
        if cat_lower == setor_normalizado:
            continue
        if cat_lower == (excluir or "").strip().lower():
            continue
        # Evita duplicação quando a categoria está contida no nome do setor
        # (ex.: setor "Setor Não Alimentar" e categoria "Não Alimentar")
        if cat_lower in setor_normalizado or setor_normalizado in cat_lower:
            continue
        categorias.add(cat_normalizada)
    return sorted(categorias)


def _corredor_principal_categoria(
    artigos: list[dict], limite: int = 5
) -> tuple[dict | None, list[dict]]:
    """Escolhe o corredor onde a categoria tem mais artigos do sortido próprio
    e devolve um artigo representativo + itens desse corredor."""
    contagem: dict[tuple[str, str], int] = {}
    proprios: dict[tuple[str, str], int] = {}
    for art in artigos:
        chave = (art.get("setor") or "", art.get("corredor_rua") or "")
        contagem[chave] = contagem.get(chave, 0) + 1
        if not str(art.get("id_artigo", "")).startswith("FORN"):
            proprios[chave] = proprios.get(chave, 0) + 1
    if not contagem:
        return None, []

    melhor = sorted(
        contagem,
        key=lambda chave: (-proprios.get(chave, 0), -contagem[chave], chave),
    )[0]
    no_corredor = [
        art
        for art in artigos
        if (art.get("setor") or "", art.get("corredor_rua") or "") == melhor
    ]
    # Prefere o sortido próprio e artigos ativos como representativos.
    no_corredor.sort(
        key=lambda art: (
            str(art.get("id_artigo", "")).startswith("FORN"),
            art.get("estado") != "ativo",
            art.get("nome") or "",
        )
    )
    return no_corredor[0], no_corredor[:limite]


def _resposta_categoria(
    db_path: Path | str,
    perfil: str,
    termo: str,
    artigo: dict,
    relacionados: list[dict],
    nome_categoria: str | None = None,
) -> tuple[str, list[str]]:
    """Resposta para pesquisa de categoria: indica o corredor e lista itens relacionados.
    Devolve (texto_resposta, categorias_do_corredor)."""
    zona = artigo.get("loc_simplificada") or f"{artigo.get('setor')}, {artigo.get('corredor_rua')}"
    if not nome_categoria:
        palavras = [p for p in termo.split() if p not in _PALAVRAS_IGNORAR_CATEGORIA]
        nome_categoria = palavras[0] if palavras else "esta categoria"

    categorias_raw = _categorias_do_corredor(
        Path(db_path), artigo.get("setor"), artigo.get("corredor_rua"), excluir=nome_categoria
    )
    # Remove categorias que sejam similares ao termo pesquisado (evita redundância
    # tipo "Também encontra: Papel Higiênico" quando pesquisou "papel higienico").
    termo_norm = normalizar(termo)
    nome_cat_norm = normalizar(nome_categoria)
    categorias = []
    for cat in categorias_raw:
        cat_norm = normalizar(cat)
        if cat_norm == termo_norm or cat_norm == nome_cat_norm:
            continue
        if termo_norm in cat_norm or cat_norm in termo_norm:
            continue
        if nome_cat_norm in cat_norm or cat_norm in nome_cat_norm:
            continue
        categorias.append(cat)

    if perfil == "colaborador":
        linhas = [
            f"Categoria: {nome_categoria}",
            f"Localização: {artigo.get('setor')} · Corredor {artigo.get('corredor_rua')} · {zona}",
            f"Itens relacionados neste corredor ({len(relacionados)}):",
        ]
        for art in relacionados:
            marca = f" ({art.get('marca')})" if art.get("marca") else ""
            stock = f"linear {art.get('stock_linear', 0)} · armazém {art.get('stock_armazem', 0)}"
            linhas.append(f"- {art.get('nome_resumido', art['nome'])}{marca} — {stock}")
        if categorias:
            linhas.append("")
            linhas.append(f"Outras categorias neste corredor: {', '.join(categorias)}")
        linhas.append(
            "Pesquise por um nome ou EAN específico para ver o preço e stock detalhado."
        )
        return "\n".join(linhas), categorias

    nomes = ", ".join(art.get("nome_resumido", art.get("nome", "")) for art in relacionados[:4])
    resposta = (
        f"A categoria **{nome_categoria}** fica no {zona}. "
    )
    if categorias:
        resposta += f" Também encontra: {', '.join(categorias)}."
    if artigo.get("estado") == "sem_stock":
        resposta += " Alguns itens estão sem unidades disponíveis neste momento."
    resposta += " Pesquise por um nome ou marca específica para ver o preço e a localização exata."
    return resposta, categorias


async def responder(
    perfil: str,
    mensagem: str,
    db_path: Path | str,
    rag: RagStore,
    llm: OllamaClient,
) -> dict:
    """Executa a cascata de pesquisa e devolve a resposta estruturada."""
    perfil = "colaborador" if perfil == "colaborador" else "cliente"
    termo = (mensagem or "").strip()
    termo_norm = normalizar(termo)
    alvo_busca = _limpar_consulta(termo)
    duvida_preco = bool(INTENCAO_PRECO.search(termo_norm))
    pergunta_espacial = bool(INTENCAO_ESPACIAL.search(termo_norm))
    codigo = extrair_codigo(termo)
    origem = "codigo_barras" if codigo else "texto"

    # O cliente chama o assistente pelo nome ("rui", "olá rui", "rui existem...",
    # "bom dia Rui", etc.). Se a consulta for apenas saudação + nome do Rui,
    # identificar o Rui em vez de pesquisar um produto chamado "rui".
    _SAUDACOES = {"ola", "ola", "oi", "bom", "dia", "boa", "tarde", "noite", "rui"}
    if not codigo and termo_norm and all(
        palavra in _SAUDACOES for palavra in termo_norm.split()
    ):
        resposta = (
            "Olá! Sou o Rui, o assistente da loja. "
            "Diga-me o que procura — nome do produto, marca ou código de barras — "
            "e digo-lhe onde fica."
            if perfil == "cliente"
            else "Olá! Sou o Rui, o assistente da loja. Em que posso ajudar nesta pesquisa?"
        )
        setor = None
        id_artigo = None
        registar_log(db_path, perfil, termo, origem, setor, "encontrado", id_artigo)
        return {
            "resposta": resposta,
            "resultado": "encontrado",
            "perfil": perfil,
            "origem": origem,
            "artigo": None,
            "zonas": [],
            "fontes": [],
            "alternativas": [],
            "usa_llm": False,
            "categorias": [],
        }

    artigo: dict | None = None
    documentos: list[dict] = []
    alternativas: list[dict] = []
    zonas: list[str] = []
    categorias: list[str] = []
    usa_llm = False
    respondeu_documentos = False
    zona_alvo = _zona_da_pergunta(termo_norm)

    # ------------------------- Passo 1 — código ------------------------- #
    if codigo:
        artigo = buscar_por_codigo(db_path, codigo)
        if artigo:
            zonas = _zona_do_artigo(artigo)
            resposta = (
                _resposta_colaborador(artigo, duvida_preco)
                if perfil == "colaborador"
                else _resposta_cliente(artigo, duvida_preco)
            )
        else:
            resposta = (
                f"Não encontrei o código {codigo} no catálogo. "
                + (
                    "Verifique se o código está completo ou pesquise pelo nome do produto."
                    if perfil == "cliente"
                    else "Validar EAN no sistema central ou pesquisar por nome/marca."
                )
            )

    else:
        # Pesquisa direta por uma categoria do catálogo (ex.: botões
        # "Laticínios" / "Mercearia" mostrados nas respostas de categoria).
        # Remove palavras de intenção ("onde ficam os ...") e o contexto de
        # corredor ("bebidas em G1") antes de associar a categoria.
        zona_contexto = _zona_contexto_categoria(alvo_busca)
        alvo_categoria = " ".join(
            p
            for p in alvo_busca.split()
            if p not in _PALAVRAS_IGNORAR_CATEGORIA
            and p not in _CONECTORES_CATEGORIA
            and not (
                zona_contexto
                and p == normalizar(zona_contexto.get("codigo"))
            )
        ).strip()
        categoria_detectada = resolver_categoria(
            db_path, alvo_categoria or alvo_busca
        )
        artigo_categoria: dict | None = None
        relacionados_categoria: list[dict] = []
        if categoria_detectada:
            artigos_cat = artigos_por_categoria(db_path, categoria_detectada)
            if zona_contexto:
                no_corredor = [
                    art for art in artigos_cat if _artigo_na_zona(art, zona_contexto)
                ]
                if no_corredor:
                    artigos_cat = no_corredor
            artigo_categoria, relacionados_categoria = _corredor_principal_categoria(
                artigos_cat
            )
            # Usa o nome da categoria e não o texto com o corredor no título.
            alvo_categoria = categoria_detectada

        # ---------------- Passo 2 — catálogo estruturado ---------------- #
        resultados = (
            []
            if artigo_categoria
            else buscar_texto(db_path, alvo_busca, limite=6)
        )
        melhor = resultados[0] if resultados else None
        artigo_forte = (
            melhor if melhor and float(melhor.get("score", 0)) >= LIMIAR_ARTIGO else None
        )
        artigo_aproximado, marcas_em_falta = _artigo_unico_por_termo(
            db_path, resultados, alvo_busca
        )

        # ---------------- Passo 3 — documentação (RAG) ------------------ #
        # Só entra documentação com pontuação mínima E que partilhe palavras
        # com a pergunta (evita respostas de um bloco não relacionado).
        documentos = [
            documento
            for documento in rag.consultar(termo, k=4)
            if documento["score"] >= LIMIAR_DOCUMENTO
            and _documento_relevante(termo, documento)
        ]
        doc_forte = documentos[0] if documentos else None

        zona_exata = bool(
            zona_alvo
            and (
                termo_norm == normalizar(zona_alvo["codigo"])
                or termo_norm == normalizar(zona_alvo["setor"])
                or termo_norm in _ALIASES_ZONA
            )
        )

        # Categoria do catálogo identificada diretamente (ex.: "laticínios"):
        # indica o corredor principal e as outras categorias desse corredor.
        if artigo_categoria:
            for art in relacionados_categoria:
                art["nome_resumido"] = _resumir_nome(art["nome"])
            zonas = _zona_do_artigo(artigo_categoria)
            documentos = []
            resposta, categorias = _resposta_categoria(
                db_path,
                perfil,
                alvo_busca,
                artigo_categoria,
                relacionados_categoria,
                nome_categoria=categoria_detectada,
            )

        # Perguntas sobre a planta respondem-se diretamente com a zona.
        elif zona_alvo and (zona_exata or pergunta_espacial) and (
            not artigo_forte or float(artigo_forte["score"]) < 95
        ):
            resposta = _resposta_zona(perfil, zona_alvo)
            zonas = [zona_alvo["codigo"]]
            documentos = []

        # Artigo identificado com confiança: a localização é a resposta certa,
        # mesmo que a pergunta comece por "onde fica…". Não se aplica a
        # pesquisas de categoria genérica (ex.: "fraldas descartáveis"),
        # que listam o corredor e os itens relacionados. Também não se aplica
        # quando não há correspondência exata ao termo pesquisado (ex.:
        # "onde tem fraldas" não deve mostrar apenas "Fraldas Tamanho 3").
        elif (
            artigo_forte
            and not INTENCAO_CONCEITUAL.search(termo_norm)
            and not _termo_eh_categoria(alvo_busca, artigo_forte)
            and _correspondencia_exata(termo_norm, artigo_forte)
        ):
            # ---------------- Passo 4 — resposta do artigo ---------------- #
            artigo = artigo_forte
            zonas = _zona_do_artigo(artigo)
            documentos = []
            resposta = (
                _resposta_colaborador(artigo, duvida_preco)
                if perfil == "colaborador"
                else _resposta_cliente(artigo, duvida_preco)
            )

        # Artigo forte mas sem correspondência exata ao termo: tratar como
        # categoria genérica quando não há correspondência exata com o nome
        # do artigo (ex.: "fraldas" ou "fraldas descartáveis" → corredor +
        # categorias do corredor, sem card de produto único).
        # Termos com correspondência exata ("Fraldas Tamanho 3 50 Unidades")
        # mantêm o artigo específico com card.
        elif (
            artigo_forte
            and not _correspondencia_exata(termo_norm, artigo_forte)
            and _termo_eh_categoria(termo_norm, artigo_forte)
        ):
            relacionados = _artigos_relacionados_corredor(
                db_path, artigo_forte, alvo_busca
            )
            if relacionados:
                zonas = _zona_do_artigo(artigo_forte)
                documentos = []
                resposta, categorias = _resposta_categoria(
                    db_path, perfil, alvo_busca, artigo_forte, relacionados
                )
            else:
                # Categoria sem itens relacionados no mesmo corredor:
                # mostra apenas o corredor, sem card de artigo específico.
                zonas = _zona_do_artigo(artigo_forte)
                documentos = []
                categoria_simples = alvo_busca.split()[0] if alvo_busca.split() else "esta categoria"
                if perfil == "colaborador":
                    resposta = (
                        f"Categoria: {categoria_simples}\n"
                        f"Localização: {artigo_forte.get('setor')} · Corredor {artigo_forte.get('corredor_rua')}\n"
                        "Pesquise por um nome ou EAN específico para ver o preço e a localização exata."
                    )
                else:
                    resposta = (
                        f"A categoria {categoria_simples} fica no {artigo_forte.get('setor')}, "
                        f"Corredor {artigo_forte.get('corredor_rua')}. "
                        "Pesquise por um nome ou marca específica para ver o preço e a localização exata."
                    )

        # Termo conhecido com um único artigo possível (ex.: marca que não
        # temos, ou "setor do café"): responder com esse artigo/corredor em
        # vez de despejar a documentação do setor inteiro.
        elif artigo_aproximado:
            # Pesquisa de categoria genérica (ex.: "fraldas descartáveis"):
            # indica o corredor e lista os itens relacionados, em vez de limitar
            # a um único produto da prateleira.
            if _termo_eh_categoria(alvo_busca, artigo_aproximado):
                relacionados = _artigos_relacionados_corredor(
                    db_path, artigo_aproximado, alvo_busca
                )
                if relacionados:
                    zonas = _zona_do_artigo(artigo_aproximado)
                    documentos = []
                    resposta, categorias = _resposta_categoria(
                        db_path, perfil, alvo_busca, artigo_aproximado, relacionados
                    )
                else:
                    zonas = _zona_do_artigo(artigo_aproximado)
                    documentos = []
                    categoria_simples = alvo_busca.split()[0] if alvo_busca.split() else "esta categoria"
                    if perfil == "colaborador":
                        resposta = (
                            f"Categoria: {categoria_simples}\n"
                            f"Localização: {artigo_aproximado.get('setor')} · Corredor {artigo_aproximado.get('corredor_rua')}\n"
                            "Pesquise por um nome ou EAN específico para ver o preço e a localização exata."
                        )
                    else:
                        resposta = (
                            f"A categoria {categoria_simples} fica no {artigo_aproximado.get('setor')}, "
                            f"Corredor {artigo_aproximado.get('corredor_rua')}. "
                            "Pesquise por um nome ou marca específica para ver o preço e a localização exata."
                        )
            elif marcas_em_falta:
                resposta = _resposta_marca_em_falta(
                    perfil, artigo_aproximado, marcas_em_falta, duvida_preco
                )
            else:
                resposta = (
                    _resposta_colaborador(artigo_aproximado, duvida_preco)
                    if perfil == "colaborador"
                    else _resposta_cliente(artigo_aproximado, duvida_preco)
                )

        # Pesquisa de categoria genérica (ex.: "fraldas descartáveis"):
        # indica o corredor e lista os itens relacionados, em vez de limitar
        # a um único produto da prateleira.
        elif artigo_forte and _termo_eh_categoria(alvo_busca, artigo_forte):
            relacionados = _artigos_relacionados_corredor(
                db_path, artigo_forte, alvo_busca
            )
            if relacionados:
                zonas = _zona_do_artigo(artigo_forte)
                documentos = []
                resposta, categorias = _resposta_categoria(
                    db_path, perfil, alvo_busca, artigo_forte, relacionados
                )
            else:
                zonas = _zona_do_artigo(artigo_forte)
                documentos = []
                categoria_simples = alvo_busca.split()[0] if alvo_busca.split() else "esta categoria"
                if perfil == "colaborador":
                    resposta = (
                        f"Categoria: {categoria_simples}\n"
                        f"Localização: {artigo_forte.get('setor')} · Corredor {artigo_forte.get('corredor_rua')}\n"
                        "Pesquise por um nome ou EAN específico para ver o preço e a localização exata."
                    )
                else:
                    resposta = (
                        f"A categoria {categoria_simples} fica no {artigo_forte.get('setor')}, "
                        f"Corredor {artigo_forte.get('corredor_rua')}. "
                        "Pesquise por um nome ou marca específica para ver o preço e a localização exata."
                    )

        elif doc_forte and (
            pergunta_espacial
            or INTENCAO_CONCEITUAL.search(termo_norm)
            or float(doc_forte["score"]) >= 0.28
        ):
            documentos = documentos[:2]
            zonas = _primeira_zona_nos_documentos(documentos) if pergunta_espacial else []
            respondeu_documentos = True

            texto_llm = await llm.gerar(perfil, termo, [], documentos)
            if texto_llm:
                resposta = texto_llm
                usa_llm = True
            else:
                resposta = (
                    _resposta_documentos_colaborador(documentos)
                    if perfil == "colaborador"
                    else _resposta_documentos_cliente(documentos)
                )

        elif artigo_forte and not _termo_eh_categoria(alvo_busca, artigo_forte):
            # ---------------- Passo 4 — resposta do artigo ---------------- #
            # Só mostra card quando não é categoria genérica.
            artigo = artigo_forte
            zonas = _zona_do_artigo(artigo)
            documentos = []
            resposta = (
                _resposta_colaborador(artigo, duvida_preco)
                if perfil == "colaborador"
                else _resposta_cliente(artigo, duvida_preco)
            )

        else:
            alternativas = _sugestoes_alternativas(resultados, alvo_busca)
            resposta = _sem_resultado(perfil, alvo_busca or termo, alternativas)
            documentos = []

    # ------------------------------ Logs ------------------------------- #
    if artigo:
        resultado = _resultado_do_artigo(artigo, duvida_preco)
        setor = artigo.get("setor")
        id_artigo = artigo.get("id_artigo")
    elif zonas:
        resultado = "encontrado"
        setor = POR_CODIGO.get(zonas[0], {}).get("setor")
        id_artigo = None
    elif respondeu_documentos:
        resultado = "encontrado"
        setor = None
        id_artigo = None
    else:
        resultado = "nao_encontrado"
        setor = None
        id_artigo = None

    registar_log(db_path, perfil, termo, origem, setor, resultado, id_artigo)

    return {
        "resposta": resposta,
        "resultado": resultado,
        "perfil": perfil,
        "origem": origem,
        "artigo": _artigo_publico(perfil, artigo) if artigo else None,
        "zonas": zonas,
        "fontes": list(
            {
                (documento["fonte"], documento["titulo"]): {
                    "fonte": documento["fonte"],
                    "titulo": documento["titulo"],
                    "score": documento["score"],
                }
                for documento in documentos[:3]
            }.values()
        ),
        "alternativas": alternativas,
        "usa_llm": usa_llm,
        "categorias": categorias,
    }
