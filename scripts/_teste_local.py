import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config
from backend.database import garantir_esquema
from backend.llm_client import OllamaClient
from backend.rag_store import RagStore
from backend.search import responder

garantir_esquema(config.DB_PATH)
rag = RagStore(config.DOCS_DIR, config.RAG_CACHE_PATH)
llm = OllamaClient()
print("RAG:", rag.info())

CONSULTAS = [
    ("cliente", "Onde ficam as caixas?"),
    ("cliente", "peixaria"),
    ("cliente", "onde fica a padaria"),
    ("cliente", "leite"),
    ("cliente", "quanto custa o leite"),
    ("cliente", "vinho tinto"),
    ("cliente", "5600000000014"),
    ("cliente", "parafusos"),
    ("cliente", "quero um vinho Quinta do Noval"),
    ("colaborador", "arroz"),
    ("colaborador", "5600000000014"),
    ("cliente", "agua"),
    ("cliente", "onde e a frutaria"),
    ("cliente", "charcutaria"),
    ("cliente", "como devo validar o preco de um artigo?"),
    ("colaborador", "onde fica o atendimento"),
]


async def main():
    for perfil, pergunta in CONSULTAS:
        r = await responder(perfil, pergunta, config.DB_PATH, rag, llm)
        print("=" * 72)
        print(f"[{perfil}] {pergunta}")
        print(
            "resultado:", r["resultado"],
            "| zonas:", r["zonas"],
            "| origem:", r["origem"],
            "| llm:", r["usa_llm"],
        )
        print("resposta:", r["resposta"][:420].replace("\n", " | "))
        if r["artigo"]:
            print("artigo:", {
                k: r["artigo"].get(k)
                for k in ("nome", "estado", "loc_simplificada", "stock_linear", "stock_armazem")
            })
        if r["alternativas"]:
            print("alternativas:", [(a["nome"], a["score"]) for a in r["alternativas"]])
        if r["fontes"]:
            print("fontes:", [(f["titulo"], f["score"]) for f in r["fontes"]])


asyncio.run(main())
