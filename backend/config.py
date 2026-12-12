"""Configuração central do Rui — Assistente de Localização de Produtos."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "docs_loja"
FRONTEND_DIR = BASE_DIR / "frontend"
STATIC_DIR = FRONTEND_DIR / "static"

DB_PATH = Path(os.getenv("RUI_DB", str(DATA_DIR / "loja_rui.db")))
CSV_PATH = Path(os.getenv("RUI_CSV", str(DATA_DIR / "artigos.csv")))
MAPA_PATH = DATA_DIR / "setores_mapa.json"
RAG_CACHE_PATH = DATA_DIR / "rag_index.json"

OLLAMA_URL = os.getenv("RUI_OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("RUI_OLLAMA_MODEL", "qwen2.5:7b")

USAR_LLM = os.getenv("RUI_USAR_LLM", "1").lower() not in ("0", "false", "nao", "não", "off")
OLLAMA_TIMEOUT = float(os.getenv("RUI_OLLAMA_TIMEOUT", "25"))

PIN_COLABORADOR = os.getenv("RUI_PIN", "1234")
TOKEN_TTL_SEGUNDOS = int(os.getenv("RUI_TOKEN_TTL", "28800"))  # 8 horas (turno)
AUTH_SECRET_PATH = DATA_DIR / ".auth_secret"

IMPORTAR_NO_ARRANQUE = os.getenv("RUI_IMPORTAR_NO_ARRANQUE", "1").lower() not in (
    "0",
    "false",
    "nao",
    "não",
    "off",
)

APP_TITULO = "Rui — Assistente de Localização de Produtos"
APP_VERSAO = "1.0.0"


def garantir_diretorios() -> None:
    """Cria as pastas de dados necessárias, se ainda não existirem."""
    for pasta in (DATA_DIR, DOCS_DIR, STATIC_DIR):
        pasta.mkdir(parents=True, exist_ok=True)
