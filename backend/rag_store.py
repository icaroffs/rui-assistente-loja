"""Motor documental (RAG): chunking, embeddings locais e índice FAISS.

Os embeddings são gerados localmente com hashing de palavras e n-gramas de
caracteres (sem downloads), garantindo funcionamento 100% offline. Se a
biblioteca `faiss` estiver disponível é usada como índice vetorial; caso
contrário, recorre-se a uma pesquisa por similaridade com NumPy.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np

try:  # FAISS é opcional para permitir arranque em máquinas sem o pacote
    import faiss  # type: ignore

    FAISS_DISPONIVEL = True
except Exception:  # pragma: no cover - depende do ambiente
    faiss = None  # type: ignore
    FAISS_DISPONIVEL = False

from .database import normalizar

DIM = 512
VERSAO_CHUNKING = 4


class HashingEmbedder:
    """Embedding determinístico e offline baseado em hashing de features."""

    def __init__(self, dim: int = DIM) -> None:
        self.dim = dim

    def _features(self, texto: str) -> list[str]:
        norm = normalizar(texto)
        palavras = re.findall(r"[a-z0-9]{2,}", norm)
        features = list(palavras)
        for palavra in palavras:
            if len(palavra) >= 4:
                features.extend("#" + palavra[i : i + 4] for i in range(len(palavra) - 3))
        return features

    def embed(self, texto: str) -> np.ndarray:
        vetor = np.zeros(self.dim, dtype="float32")
        for feature in self._features(texto):
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            valor = int.from_bytes(digest, "little")
            indice = valor % self.dim
            sinal = 1.0 if (valor >> 63) & 1 else -1.0
            vetor[indice] += sinal
        norma = float(np.linalg.norm(vetor))
        if norma > 0:
            vetor /= norma
        return vetor


def _dividir_texto(texto: str, maximo: int = 480) -> list[str]:
    """Divide um bloco em parágrafos com tamanho controlado.

    Listas de perguntas frequentes (uma pergunta por linha, em negrito) são
    separadas linha a linha, para que cada resposta fique num chunk próprio.
    """
    paragrafos: list[str] = []
    for bloco in re.split(r"\n\s*\n", texto):
        bloco = bloco.strip()
        if not bloco:
            continue
        linhas = [linha.strip() for linha in bloco.splitlines() if linha.strip()]
        if len(linhas) > 1 and all(linha.startswith("**") for linha in linhas):
            paragrafos.extend(linhas)
        else:
            paragrafos.append(bloco)

    blocos: list[str] = []
    atual = ""
    for paragrafo in paragrafos:
        # Cada pergunta frequente fica isolada, para a resposta citar só a certa.
        if re.match(r"^\*\*.{3,140}\?\*\*", paragrafo):
            if atual:
                blocos.append(atual)
                atual = ""
            blocos.append(paragrafo)
            continue
        if len(atual) + len(paragrafo) + 2 <= maximo:
            atual = f"{atual}\n\n{paragrafo}".strip()
        else:
            if atual:
                blocos.append(atual)
            atual = paragrafo
    if atual:
        blocos.append(atual)
    return blocos


def carregar_chunks(docs_dir: Path) -> list[dict]:
    chunks: list[dict] = []
    for caminho in sorted(Path(docs_dir).glob("*.md")):
        titulo = caminho.stem
        secao = ""
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            if linha.lstrip().startswith("#"):
                if secao.strip():
                    for bloco in _dividir_texto(secao):
                        chunks.append(
                            {"fonte": caminho.stem, "titulo": titulo, "texto": bloco}
                        )
                titulo = linha.lstrip("#").strip() or caminho.stem
                secao = ""
            else:
                secao += linha + "\n"
        if secao.strip():
            for bloco in _dividir_texto(secao):
                chunks.append({"fonte": caminho.stem, "titulo": titulo, "texto": bloco})
    return chunks


class RagStore:
    def __init__(self, docs_dir: Path, cache_path: Path, dim: int = DIM) -> None:
        self.docs_dir = Path(docs_dir)
        self.cache_path = Path(cache_path)
        self.embedder = HashingEmbedder(dim)
        self.chunks: list[dict] = []
        self.matriz = np.zeros((0, dim), dtype="float32")
        self._indice = None
        self.construir()

    # ------------------------------------------------------------------ #
    def _assinatura(self) -> str:
        partes = []
        for caminho in sorted(self.docs_dir.glob("*.md")):
            stat = caminho.stat()
            partes.append(f"{caminho.name}:{stat.st_size}:{stat.st_mtime_ns}")
        return hashlib.sha256("|".join(partes).encode("utf-8")).hexdigest()

    def _carregar_cache(self) -> bool:
        if not self.cache_path.exists():
            return False
        try:
            dados = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        if (
            dados.get("assinatura") != self._assinatura()
            or dados.get("dim") != self.embedder.dim
            or dados.get("versao") != VERSAO_CHUNKING
        ):
            return False

        vetores = dados.get("vetores") or []
        if not vetores:
            return False

        self.chunks = dados.get("chunks", [])
        self.matriz = np.asarray(vetores, dtype="float32")
        return len(self.chunks) == len(self.matriz)

    def _gravar_cache(self) -> None:
        dados = {
            "assinatura": self._assinatura(),
            "dim": self.embedder.dim,
            "versao": VERSAO_CHUNKING,
            "chunks": self.chunks,
            "vetores": [[round(float(v), 6) for v in linha] for linha in self.matriz],
        }
        try:
            self.cache_path.write_text(
                json.dumps(dados, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass

    def _construir_indice(self) -> None:
        self._indice = None
        if not FAISS_DISPONIVEL or len(self.chunks) == 0:
            return
        try:
            indice = faiss.IndexFlatIP(self.embedder.dim)
            indice.add(np.ascontiguousarray(self.matriz, dtype="float32"))
            self._indice = indice
        except Exception:  # pragma: no cover
            self._indice = None

    def construir(self, forcar: bool = False) -> None:
        if not forcar and self._carregar_cache():
            self._construir_indice()
            return

        self.chunks = carregar_chunks(self.docs_dir)
        if not self.chunks:
            self.matriz = np.zeros((0, self.embedder.dim), dtype="float32")
            self._indice = None
            return

        vetores = [
            self.embedder.embed(f"{c['titulo']}. {c['texto']}") for c in self.chunks
        ]
        self.matriz = np.vstack(vetores).astype("float32")
        self._gravar_cache()
        self._construir_indice()

    # ------------------------------------------------------------------ #
    def consultar(self, texto: str, k: int = 4) -> list[dict]:
        if not self.chunks or not texto.strip():
            return []

        vetor = self.embedder.embed(texto).reshape(1, -1)
        k = max(1, min(k, len(self.chunks)))

        if self._indice is not None:
            pontuacoes, indices = self._indice.search(np.ascontiguousarray(vetor), k)
            pares = list(zip(indices[0].tolist(), pontuacoes[0].tolist()))
        else:
            pontuacoes = self.matriz @ vetor[0]
            ordem = np.argsort(-pontuacoes)[:k]
            pares = [(int(i), float(pontuacoes[i])) for i in ordem]

        resultados = []
        for indice, score in pares:
            if indice < 0 or indice >= len(self.chunks):
                continue
            chunk = dict(self.chunks[indice])
            chunk["score"] = round(float(score), 4)
            resultados.append(chunk)
        return resultados

    def info(self) -> dict:
        return {
            "chunks": len(self.chunks),
            "dimensao": self.embedder.dim,
            "backend": "faiss" if self._indice is not None else "numpy",
            "documentos": sorted({c["fonte"] for c in self.chunks}),
        }
