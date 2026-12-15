"""Camada de acesso ao SQLite: catálogo, pesquisa e registo de logs."""
from __future__ import annotations

import csv
import json
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from rapidfuzz import fuzz

ESQUEMA = """
CREATE TABLE IF NOT EXISTS artigos (
    id_artigo        TEXT PRIMARY KEY,
    codigo_barras    TEXT UNIQUE,
    nome             TEXT NOT NULL,
    marca            TEXT,
    setor            TEXT NOT NULL,
    corredor_rua     TEXT NOT NULL,
    modulo           TEXT,
    prateleira       TEXT,
    loc_simplificada TEXT NOT NULL,
    stock_linear     INTEGER DEFAULT 0,
    stock_armazem    INTEGER DEFAULT 0,
    preco_pvp        REAL,
    estado           TEXT NOT NULL DEFAULT 'ativo'
                     CHECK (estado IN ('ativo', 'sem_stock', 'nao_trabalhado')),
    atualizado_em    DATETIME,
    categoria        TEXT
);

CREATE INDEX IF NOT EXISTS idx_artigos_codigo ON artigos(codigo_barras);
CREATE INDEX IF NOT EXISTS idx_artigos_nome ON artigos(nome);
CREATE INDEX IF NOT EXISTS idx_artigos_categoria ON artigos(categoria);

CREATE TABLE IF NOT EXISTS logs_pesquisa (
    id_log              INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora           DATETIME DEFAULT CURRENT_TIMESTAMP,
    perfil              TEXT NOT NULL,
    termo_pesquisado    TEXT NOT NULL,
    origem              TEXT NOT NULL,
    setor_identificado  TEXT,
    resultado           TEXT NOT NULL,
    id_artigo_encontrado TEXT
);

CREATE INDEX IF NOT EXISTS idx_logs_data ON logs_pesquisa(data_hora);
CREATE INDEX IF NOT EXISTS idx_logs_resultado ON logs_pesquisa(resultado);
"""


PALAVRAS_VAZIAS = {
    "a", "as", "ao", "aos", "com", "da", "das", "de", "do", "dos", "e", "em",
    "na", "nas", "no", "nos", "o", "os", "ou", "para", "por", "que", "sem",
    "um", "uma", "umas", "uns",
}

SINONIMOS_JSON_PATH = Path(__file__).resolve().parent.parent / "data" / "sinonimos_retalho.json"


def _carregar_sinonimos_json() -> dict[str, set[str]]:
    """Carrega o dicionário de sinônimos do ficheiro JSON e devolve um mapeamento
    bidirecional: cada termo aponta para o conjunto de todos os termos
    equivalentes do seu grupo (incluindo ele mesmo)."""
    sinonimos: dict[str, set[str]] = {}
    if not SINONIMOS_JSON_PATH.exists():
        return sinonimos
    try:
        dados = json.loads(SINONIMOS_JSON_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return sinonimos

    for _categoria, grupos in dados.items():
        if not isinstance(grupos, dict):
            continue
        for termo_principal, lista_sinonimos in grupos.items():
            if not isinstance(lista_sinonimos, list):
                continue
            grupo = {termo_principal, *lista_sinonimos}
            for termo in grupo:
                sinonimos.setdefault(termo, set()).update(grupo)

    return sinonimos


_SINONIMOS_JSON = _carregar_sinonimos_json()

# Sinônimos básicos mantidos no código (sempre disponíveis mesmo sem o JSON).
_SINONIMOS_BASE = {
    "biscoito": "bolacha",
    "biscoitos": "bolacha",
    "bolacha": "biscoito",
    "bolachas": "biscoito",
    "cao": "racao",
    "racao": "cao",
    "caes": "cao",
    "gato": "gatos",
    "gatos": "gato",
    "pet": "cao",
}


def _sinonimo_equivalente(termo: str) -> set[str]:
    """Devolve o conjunto de termos equivalentes a `termo` (incluindo ele mesmo),
    combinando o JSON de sinônimos e a lista base em código."""
    equivalentes = {termo}
    if termo in _SINONIMOS_JSON:
        equivalentes |= _SINONIMOS_JSON[termo]
    base_equivalente = _SINONIMOS_BASE.get(termo)
    if base_equivalente:
        equivalentes.add(base_equivalente)
        # também adiciona o inverso da lista base
        for chave, valor in _SINONIMOS_BASE.items():
            if valor == termo:
                equivalentes.add(chave)
    return equivalentes


def normalizar(texto: str | None) -> str:
    """Minúsculas e sem acentos, para comparação tolerante."""
    if not texto:
        return ""
    decomposto = unicodedata.normalize("NFKD", str(texto))
    sem_acentos = "".join(c for c in decomposto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos.lower()).strip()


def tokens_relevantes(texto: str | None) -> set[str]:
    """Palavras com significado para medir cobertura da pesquisa."""
    return {
        token
        for token in normalizar(texto).split()
        if len(token) >= 3 and token not in PALAVRAS_VAZIAS
    }


def radicais(token: str) -> set[str]:
    """Formas simples do token, para tolerar plurais (azeite/azeites)."""
    formas = {token}
    if len(token) > 4 and token.endswith("s"):
        formas.add(token[:-1])  # azeites -> azeite, ovos -> ovo
    if len(token) > 5 and token.endswith("es"):
        formas.add(token[:-2])  # couves -> couv
    return formas


def tokens_compativeis(a: str, b: str) -> bool:
    """Considera duas palavras iguais apesar de plural ou pequenas variantes."""
    if a == b:
        return True
    if radicais(a) & radicais(b):
        return True
    if _sinonimo_equivalente(a) & _sinonimo_equivalente(b):
        return True
    # prefixo comum suficientemente longo e próximo (azeit- vs azeite/azeites)
    menor, maior = sorted((a, b), key=len)
    if len(menor) >= 5 and len(maior) - len(menor) <= 2 and maior.startswith(menor):
        return True
    return fuzz.ratio(a, b) >= 88


@lru_cache(maxsize=4)
def vocabulario_catalogo(db_path: str) -> frozenset[str]:
    """Palavras existentes em nomes/marcas do catálogo (para detetar marcas)."""
    with ligar(db_path) as conn:
        linhas = conn.execute("SELECT nome, marca FROM artigos").fetchall()
    vocab: set[str] = set()
    for linha in linhas:
        vocab |= tokens_relevantes(f"{linha['nome']} {linha['marca'] or ''}")
    return frozenset(vocab)


@contextmanager
def ligar(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    caminho = Path(db_path)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(caminho), timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
        conn.commit()
    finally:
        conn.close()


def garantir_esquema(db_path: Path | str) -> None:
    with ligar(db_path) as conn:
        conn.executescript(ESQUEMA)
        # Migração: adicionar coluna categoria se não existir (bancos já criados)
        colunas = [row[1] for row in conn.execute("PRAGMA table_info(artigos)").fetchall()]
        if "categoria" not in colunas:
            conn.execute("ALTER TABLE artigos ADD COLUMN categoria TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_artigos_categoria ON artigos(categoria)")


def contar_artigos(db_path: Path | str) -> int:
    with ligar(db_path) as conn:
        return int(conn.execute("SELECT COUNT(*) FROM artigos").fetchone()[0])


def _inteiro(valor: str | None, padrao: int = 0) -> int:
    try:
        return int(float(str(valor).replace(",", ".")))
    except (TypeError, ValueError):
        return padrao


def _categorizar_nome(nome: str, setor: str) -> str:
    """Atribui uma categoria com base no nome do artigo e no setor."""
    nome_lower = (nome or "").lower()
    regras = [
        (["fralda", "fraldas"], "Fraldas"),
        (["toalhita", "toalhitas", "lenço umedecido"], "Toalhitas e Lenços"),
        (["bebê", "bebe", "baby", "infantil"], "Bebé"),
        (["absorvente", "proteção diária", "protetor"], "Higiene Feminina"),
        (["papel higiénico", "papel higienico"], "Papel Higiénico"),
        (["algodão", "algodao", "cotonete", "cotonetes"], "Higiene Pessoal"),
        (["escova", "creme dental", "dentífrico", "dentifrico"], "Higiene Oral"),
        (["sabonete", "shampoo", "xampu", "condicionador"], "Higiene Capilar"),
        (["desodorante", "desodorizador"], "Desodorizantes"),
        (["lâmina", "lâmina de barbear", "gilete"], "Barbear"),
        (["detergente", "sabão", "sabao", "limpa", "desinfetante", "desinfectante"], "Limpeza"),
        (["esponja", "palha de aço", "palha de aco"], "Limpeza"),
        (["ambientador", "ar"], "Ambiente"),
        (["ração", "raçao", "racao", "alimento p/cão", "alimento p/gato", "pet"], "Ração e Animais"),
        (["areia", "areia sanitária", "areia sanitaria"], "Ração e Animais"),
        (["leite", "iogurte", "iogurto", "queijo", "manteiga", "margarina"], "Laticínios"),
        (["pão", "pao", "torrada", "biscoito", "bolacha", "cereais"], "Padaria e Mercearia"),
        (["arroz", "massa", "massa de", "farinha", "açúcar", "acucar", "sal", "óleo", "oleo", "azeite"], "Mercearia"),
        (["enlatado", "conserva", "atum", "salsicha", "presunto", "fiambre"], "Conservas e Charcutaria"),
        (["sumo", "refrigerante", "água", "agua", "cerveja", "vinho", "espumante", "aguardente", "licor"], "Bebidas"),
        (["pilha", "bateria"], "Eletricidade"),
        (["lâmpada", "lampada", "iluminação", "iluminacao"], "Eletricidade"),
    ]
    for palavras, categoria in regras:
        for palavra in palavras:
            if palavra in nome_lower:
                return categoria
    if setor == "Setor Não Alimentar":
        return "Não Alimentar"
    if setor == "Setor Alimentar":
        return "Alimentar"
    if setor == "Garrafeira":
        return "Bebidas"
    return "Geral"


def _decimal(valor: str | None) -> float | None:
    try:
        return float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None


def importar_csv(db_path: Path | str, csv_path: Path | str) -> dict:
    """Importa/atualiza o catálogo a partir do CSV exportado pelo sistema da loja."""
    garantir_esquema(db_path)
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV do catálogo não encontrado: {csv_path}")

    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    importados = 0

    with csv_path.open("r", encoding="utf-8-sig", newline="") as ficheiro, ligar(db_path) as conn:
        leitor = csv.DictReader(ficheiro)
        for linha in leitor:
            id_artigo = (linha.get("id_artigo") or "").strip()
            nome = (linha.get("nome") or "").strip()
            setor = (linha.get("setor") or "").strip()
            corredor = (linha.get("corredor_rua") or "").strip()
            if not id_artigo or not nome or not setor or not corredor:
                continue

            codigo = (linha.get("codigo_barras") or "").strip() or None
            estado = (linha.get("estado") or "ativo").strip()
            if estado not in ("ativo", "sem_stock", "nao_trabalhado"):
                estado = "ativo"

            conn.execute(
                """
                INSERT INTO artigos (
                    id_artigo, codigo_barras, nome, marca, setor, corredor_rua,
                    modulo, prateleira, loc_simplificada, stock_linear, stock_armazem,
                    preco_pvp, estado, atualizado_em, categoria
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id_artigo) DO UPDATE SET
                    codigo_barras    = excluded.codigo_barras,
                    nome             = excluded.nome,
                    marca            = excluded.marca,
                    setor            = excluded.setor,
                    corredor_rua     = excluded.corredor_rua,
                    modulo           = excluded.modulo,
                    prateleira       = excluded.prateleira,
                    loc_simplificada = excluded.loc_simplificada,
                    stock_linear     = excluded.stock_linear,
                    stock_armazem    = excluded.stock_armazem,
                    preco_pvp        = excluded.preco_pvp,
                    estado           = excluded.estado,
                    atualizado_em    = excluded.atualizado_em,
                    categoria        = excluded.categoria
                """,
                (
                    id_artigo,
                    codigo,
                    nome,
                    (linha.get("marca") or "").strip() or None,
                    setor,
                    corredor,
                    (linha.get("modulo") or "").strip() or None,
                    (linha.get("prateleira") or "").strip() or None,
                    (linha.get("loc_simplificada") or "").strip() or f"{setor}, {corredor}",
                    _inteiro(linha.get("stock_linear")),
                    _inteiro(linha.get("stock_armazem")),
                    _decimal(linha.get("preco_pvp")),
                    estado,
                    (linha.get("atualizado_em") or "").strip() or agora,
                    _categorizar_nome(nome, setor),
                ),
            )
            importados += 1

    return {"importados": importados, "total": contar_artigos(db_path)}


def _artigo_para_dict(linha: sqlite3.Row) -> dict:
    return dict(linha)


def buscar_por_codigo(db_path: Path | str, codigo: str) -> dict | None:
    """Pesquisa exata por código de barras (EAN-8/EAN-13) ou código interno."""
    codigo = (codigo or "").strip()
    if not codigo:
        return None

    with ligar(db_path) as conn:
        linha = conn.execute(
            "SELECT * FROM artigos WHERE codigo_barras = ? LIMIT 1", (codigo,)
        ).fetchone()
        if linha is None:
            linha = conn.execute(
                "SELECT * FROM artigos WHERE UPPER(id_artigo) = UPPER(?) LIMIT 1", (codigo,)
            ).fetchone()
        return _artigo_para_dict(linha) if linha else None


def buscar_texto(db_path: Path | str, termo: str, limite: int = 6) -> list[dict]:
    """Pesquisa textual com correspondência exata, parcial e RapidFuzz."""
    alvo = normalizar(termo)
    if not alvo:
        return []

    with ligar(db_path) as conn:
        linhas = conn.execute("SELECT * FROM artigos ORDER BY nome").fetchall()

    resultados: list[dict] = []
    tokens = [t for t in alvo.split() if len(t) >= 3]

    for linha in linhas:
        artigo = _artigo_para_dict(linha)
        nome_n = normalizar(artigo["nome"])
        marca_n = normalizar(artigo["marca"] or "")
        setor_n = normalizar(artigo["setor"])
        corredor_n = normalizar(artigo["corredor_rua"])
        categoria_n = normalizar(artigo.get("categoria") or "")
        combinado = f"{nome_n} {marca_n}".strip()

        score = max(
            fuzz.WRatio(alvo, nome_n),
            fuzz.token_set_ratio(alvo, nome_n),
            fuzz.token_sort_ratio(alvo, nome_n),
            fuzz.WRatio(alvo, combinado) * 0.97,
        )

        if alvo == nome_n:
            score = 100.0
        elif alvo in nome_n.split():
            score = min(100.0, score + 6)

        if tokens and any(t in nome_n or t in marca_n or t in setor_n for t in tokens):
            score = min(100.0, score + 4)

        # Todas as palavras da pesquisa existem no nome/marca (tolerando plural):
        # é uma correspondência forte, mesmo que a frase tenha ruído.
        palavras_alvo = tokens_relevantes(alvo)
        palavras_nome = tokens_relevantes(nome_n)
        if palavras_alvo and all(
            any(tokens_compativeis(palavra, candidato) for candidato in palavras_nome)
            for palavra in palavras_alvo
        ):
            score = min(100.0, score + 8)

        # correspondência com o corredor/setor (ex.: "peixaria", "A1")
        correspondencia_zona = alvo == setor_n or alvo == corredor_n
        if correspondencia_zona:
            score = max(score, 88.0)

        # correspondência com a categoria do artigo (ex.: "mercearia", "laticínios")
        correspondencia_categoria = alvo == categoria_n
        if correspondencia_categoria:
            score = max(score, 88.0)

        # Se a pergunta tem palavras que não existem no artigo (ex.: marca
        # desconhecida), não deixar uma correspondência parcial parecer exata.
        if not correspondencia_zona and not correspondencia_categoria:
            palavras_pergunta = tokens_relevantes(alvo)
            palavras_artigo = tokens_relevantes(f"{nome_n} {marca_n}")
            if palavras_pergunta:
                cobertas = sum(
                    1
                    for palavra in palavras_pergunta
                    if any(tokens_compativeis(palavra, candidato) for candidato in palavras_artigo)
                )
                cobertura = cobertas / len(palavras_pergunta)
                if cobertura == 0:
                    score = min(score, 45.0)
                elif cobertura < 0.7:
                    score = min(score, 62.0)
                elif cobertura < 0.85:
                    score = min(score, 82.0)

        # Preferir nomes específicos: um artigo cujo nome é quase todo a pesquisa
        # ("Arroz Agulha 1kg") não deve perder para um nome comprido que apenas
        # contém a palavra ("Alimento Húmido ... & Arroz").
        palavras_alvo = tokens_relevantes(alvo)
        palavras_nome = tokens_relevantes(nome_n)
        if palavras_alvo and all(
            any(tokens_compativeis(palavra, candidato) for candidato in palavras_nome)
            for palavra in palavras_alvo
        ):
            extras = max(0, len(palavras_nome) - len(palavras_alvo))
            score -= min(12.0, 1.4 * extras)
            if nome_n == alvo or nome_n.startswith(alvo + " "):
                score += 4.0

        artigo["score"] = round(max(0.0, float(score)), 1)
        resultados.append(artigo)

    # O sortido próprio da loja (106 artigos) tem prioridade sobre as
    # referências importadas de catálogos de fornecedor (id FORN...), que
    # servem de alternativa. A diferença só decide empates próximos.
    resultados.sort(
        key=lambda a: (
            -(a["score"] - (3.5 if a["id_artigo"].startswith("FORN") else 0.0)),
            a["nome"],
        )
    )
    return resultados[:limite]


CATEGORIAS_GENERICAS = {
    "geral",
    "alimentar",
    "nao alimentar",
    "setor alimentar",
    "setor nao alimentar",
    "ambiente",
}


def resolver_categoria(db_path: Path | str, termo: str) -> str | None:
    """Associa um termo pesquisado (ex.: 'laticinios', 'mercearia') a uma
    categoria existente no catálogo, tolerando acentos e plural/singular."""
    alvo = normalizar(termo)
    if not alvo:
        return None
    alvo_tokens = alvo.split()

    with ligar(db_path) as conn:
        linhas = conn.execute(
            "SELECT DISTINCT categoria FROM artigos "
            "WHERE categoria IS NOT NULL AND TRIM(categoria) <> ''"
        ).fetchall()

    for (categoria,) in linhas:
        categoria = (categoria or "").strip()
        cat_norm = normalizar(categoria)
        if not cat_norm or cat_norm in CATEGORIAS_GENERICAS:
            continue
        if alvo == cat_norm:
            return categoria
        cat_tokens = cat_norm.split()
        if len(alvo_tokens) == len(cat_tokens) and all(
            tokens_compativeis(a, b) for a, b in zip(alvo_tokens, cat_tokens)
        ):
            return categoria
    return None


def artigos_por_categoria(db_path: Path | str, categoria: str) -> list[dict]:
    """Devolve todos os artigos associados a uma categoria do catálogo."""
    with ligar(db_path) as conn:
        linhas = conn.execute(
            "SELECT * FROM artigos WHERE categoria = ? ORDER BY nome", (categoria,)
        ).fetchall()
    return [_artigo_para_dict(linha) for linha in linhas]


def artigo_por_id(db_path: Path | str, id_artigo: str) -> dict | None:
    with ligar(db_path) as conn:
        linha = conn.execute(
            "SELECT * FROM artigos WHERE id_artigo = ? LIMIT 1", (id_artigo,)
        ).fetchone()
        return _artigo_para_dict(linha) if linha else None


def registar_log(
    db_path: Path | str,
    perfil: str,
    termo: str,
    origem: str,
    setor: str | None,
    resultado: str,
    id_artigo: str | None = None,
) -> None:
    termo = (termo or "").strip()
    if not termo:
        return

    with ligar(db_path) as conn:
        conn.execute(
            """
            INSERT INTO logs_pesquisa
                (perfil, termo_pesquisado, origem, setor_identificado, resultado, id_artigo_encontrado)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (perfil, termo[:300], origem, setor, resultado, id_artigo),
        )


def listar_logs(db_path: Path | str, limite: int = 200) -> list[dict]:
    with ligar(db_path) as conn:
        linhas = conn.execute(
            "SELECT * FROM logs_pesquisa ORDER BY id_log DESC LIMIT ?", (limite,)
        ).fetchall()
        return [dict(linha) for linha in linhas]


def resumo_logs(db_path: Path | str) -> dict:
    """Rankings operacionais apresentados no painel do colaborador."""
    with ligar(db_path) as conn:
        total = int(conn.execute("SELECT COUNT(*) FROM logs_pesquisa").fetchone()[0])
        por_perfil = {
            linha["perfil"]: int(linha["total"])
            for linha in conn.execute(
                "SELECT perfil, COUNT(*) AS total FROM logs_pesquisa GROUP BY perfil"
            )
        }
        nao_encontrados = [
            dict(linha)
            for linha in conn.execute(
                """
                SELECT termo_pesquisado AS termo, COUNT(*) AS total, MAX(data_hora) AS ultima
                FROM logs_pesquisa
                WHERE resultado = 'nao_encontrado'
                  AND TRIM(termo_pesquisado) <> ''
                GROUP BY LOWER(termo_pesquisado)
                ORDER BY total DESC, ultima DESC
                LIMIT 10
                """
            )
        ]
        setores = [
            dict(linha)
            for linha in conn.execute(
                """
                SELECT COALESCE(setor_identificado, '—') AS setor, COUNT(*) AS total
                FROM logs_pesquisa
                WHERE setor_identificado IS NOT NULL AND setor_identificado <> ''
                GROUP BY setor_identificado
                ORDER BY total DESC
                LIMIT 10
                """
            )
        ]
        sem_stock = [
            dict(linha)
            for linha in conn.execute(
                """
                SELECT COALESCE(setor_identificado, '—') AS setor, COUNT(*) AS total
                FROM logs_pesquisa
                WHERE resultado = 'sem_stock'
                GROUP BY setor_identificado
                ORDER BY total DESC
                LIMIT 10
                """
            )
        ]
        duvidas_preco = [
            dict(linha)
            for linha in conn.execute(
                """
                SELECT l.id_artigo_encontrado AS id_artigo, a.nome,
                       COUNT(*) AS total, MAX(l.data_hora) AS ultima
                FROM logs_pesquisa l
                LEFT JOIN artigos a ON a.id_artigo = l.id_artigo_encontrado
                WHERE l.resultado = 'duvida_preco'
                GROUP BY l.id_artigo_encontrado
                ORDER BY total DESC
                LIMIT 10
                """
            )
        ]
        ultimos = [
            dict(linha)
            for linha in conn.execute(
                "SELECT * FROM logs_pesquisa ORDER BY id_log DESC LIMIT 15"
            )
        ]

    return {
        "total": total,
        "por_perfil": por_perfil,
        "nao_encontrados": nao_encontrados,
        "setores": setores,
        "sem_stock": sem_stock,
        "duvidas_preco": duvidas_preco,
        "ultimos": ultimos,
    }
