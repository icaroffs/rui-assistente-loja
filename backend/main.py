"""API FastAPI do Rui — assistente de localização de produtos."""
from __future__ import annotations

import csv
import io
import json
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import auth, config
from .database import (
    contar_artigos,
    garantir_esquema,
    listar_logs,
    resumo_logs,
)
from .llm_client import OllamaClient
from .rag_store import RagStore
from .schemas import PedidoChat, PedidoLogin
from .search import responder


def _verificar_colaborador(
    perfil: str,
    token: str | None = None,
    cabecalho: str | None = None,
) -> None:
    if perfil != "colaborador":
        return
    if not auth.validar_token(token or cabecalho):
        raise HTTPException(
            status_code=403,
            detail="Sessão de colaborador inválida ou expirada. Introduza o PIN novamente.",
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.garantir_diretorios()
    garantir_esquema(config.DB_PATH)

    app.state.rag = RagStore(config.DOCS_DIR, config.RAG_CACHE_PATH)
    app.state.llm = OllamaClient()
    info_rag = app.state.rag.info()
    print(
        f"[Rui] RAG pronto: {info_rag['chunks']} chunks, backend {info_rag['backend']}."
    )
    yield


app = FastAPI(
    title=config.APP_TITULO,
    version=config.APP_VERSAO,
    description="Assistente local de localização de produtos com SQLite + FAISS + Ollama.",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")


# --------------------------------------------------------------------------- #
# Ficheiros da PWA servidos na raiz (escopo do Service Worker).
# --------------------------------------------------------------------------- #
@app.get("/manifest.json", include_in_schema=False)
async def pwamanifest():
    caminho = config.STATIC_DIR / "manifest.json"
    return FileResponse(str(caminho), media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
async def pwasw():
    caminho = config.STATIC_DIR / "sw.js"
    return FileResponse(str(caminho), media_type="application/javascript")


@app.get("/icon-192.png", include_in_schema=False)
async def pwaicon192():
    caminho = config.STATIC_DIR / "icon-192.png"
    return FileResponse(str(caminho), media_type="image/png")


@app.get("/icon-512.png", include_in_schema=False)
async def pwaicon512():
    caminho = config.STATIC_DIR / "icon-512.png"
    return FileResponse(str(caminho), media_type="image/png")


@app.get("/ca.crt", include_in_schema=False)
async def certificado_ca():
    """Permite descarregar a CA local no telemóvel para confiar no HTTPS."""
    caminho = config.DATA_DIR / "certs" / "ca.crt"
    if not caminho.exists():
        raise HTTPException(
            status_code=404,
            detail="Certificado CA não encontrado. Execute scripts/gerar_certificado.py.",
        )
    return FileResponse(
        str(caminho),
        media_type="application/x-x509-ca-cert",
        filename="rui-ca.crt",
    )


# --------------------------------------------------------------------------- #
# Interface e saúde
# --------------------------------------------------------------------------- #
@app.get("/", include_in_schema=False)
async def pagina_inicial():
    return FileResponse(str(config.FRONTEND_DIR / "index.html"))


@app.get("/api/health")
async def saude():
    rag: RagStore = app.state.rag
    llm: OllamaClient = app.state.llm
    return {
        "estado": "ok",
        "versao": config.APP_VERSAO,
        "artigos": contar_artigos(config.DB_PATH),
        "rag": rag.info(),
        "ollama": {
            "disponivel": await llm.disponivel(),
            "modelo": llm.modelo,
            "url": llm.base_url,
            "ativo": config.USAR_LLM,
        },
        "hora_servidor": datetime.now().isoformat(timespec="seconds"),
    }


@app.get("/api/planta")
async def planta():
    try:
        mapa = json.loads(config.MAPA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erro:
        raise HTTPException(status_code=500, detail=f"Planta indisponível: {erro}") from erro
    mapa["imagem_url"] = "/" + mapa.get("imagem", "static/planta_loja.svg").lstrip("/")
    return mapa


# --------------------------------------------------------------------------- #
# Autenticação do colaborador
# --------------------------------------------------------------------------- #
@app.post("/api/auth/colaborador")
async def login_colaborador(pedido: PedidoLogin):
    import hmac

    if not hmac.compare_digest(pedido.pin.strip(), config.PIN_COLABORADOR):
        raise HTTPException(status_code=401, detail="PIN inválido.")
    dados = auth.criar_token()
    return {"perfil": "colaborador", **dados}


# --------------------------------------------------------------------------- #
# Pesquisa
# --------------------------------------------------------------------------- #
@app.post("/api/chat")
async def chat(pedido: PedidoChat):
    _verificar_colaborador(pedido.perfil, token=pedido.token)
    rag: RagStore = app.state.rag
    llm: OllamaClient = app.state.llm
    return await responder(pedido.perfil, pedido.mensagem, config.DB_PATH, rag, llm)


@app.get("/api/barcode/{codigo}")
async def codigo_barras(
    codigo: str,
    perfil: str = Query("cliente", pattern="^(cliente|colaborador)$"),
    token: str | None = Query(None),
    x_rui_token: str | None = Header(None, alias="X-Rui-Token"),
):
    _verificar_colaborador(perfil, token, x_rui_token)
    rag: RagStore = app.state.rag
    llm: OllamaClient = app.state.llm
    return await responder(perfil, codigo, config.DB_PATH, rag, llm)


# --------------------------------------------------------------------------- #
# Logs e analytics (apenas colaborador)
# --------------------------------------------------------------------------- #
@app.get("/api/logs/resumo")
async def logs_resumo(
    token: str | None = Query(None),
    x_rui_token: str | None = Header(None, alias="X-Rui-Token"),
):
    _verificar_colaborador("colaborador", token, x_rui_token)
    return resumo_logs(config.DB_PATH)


@app.get("/api/logs/lista")
async def logs_lista(
    limite: int = Query(100, ge=1, le=1000),
    token: str | None = Query(None),
    x_rui_token: str | None = Header(None, alias="X-Rui-Token"),
):
    _verificar_colaborador("colaborador", token, x_rui_token)
    return {"logs": listar_logs(config.DB_PATH, limite=limite)}


@app.get("/api/logs/exportar")
async def logs_exportar(
    token: str | None = Query(None),
    x_rui_token: str | None = Header(None, alias="X-Rui-Token"),
):
    _verificar_colaborador("colaborador", token, x_rui_token)

    registos = listar_logs(config.DB_PATH, limite=100000)
    buffer = io.StringIO()
    buffer.write("\ufeff")
    escritor = csv.writer(buffer, delimiter=";")
    escritor.writerow(
        [
            "id_log",
            "data_hora",
            "perfil",
            "termo_pesquisado",
            "origem",
            "setor_identificado",
            "resultado",
            "id_artigo_encontrado",
        ]
    )
    for registo in reversed(registos):
        escritor.writerow(
            [
                registo["id_log"],
                registo["data_hora"],
                registo["perfil"],
                registo["termo_pesquisado"],
                registo["origem"],
                registo.get("setor_identificado") or "",
                registo["resultado"],
                registo.get("id_artigo_encontrado") or "",
            ]
        )

    nome = f"logs_pesquisa_{datetime.now():%Y%m%d_%H%M}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )
