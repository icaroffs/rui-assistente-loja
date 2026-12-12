"""Cliente do Ollama local e prompts de sistema por perfil."""
from __future__ import annotations

import time
from typing import Any

import httpx

from . import config

SYSTEM_CLIENTE = """És o Rui, assistente de uma loja de retalho em Portugal.
Falas sempre em português de Portugal, com tom educado, acolhedor, natural e objetivo.

REGRAS OBRIGATÓRIAS:
1. Usa apenas a informação fornecida no CONTEXTO. Nunca inventes produtos, marcas, preços, stocks ou localizações.
2. Para localização, indica o setor e o corredor de forma simples e amigável.
3. Nunca reveles quantidades exatas de stock (linear ou armazém), códigos internos, módulos ou prateleiras.
4. Se existir preço no contexto, apresenta-o como referência e avisa que promoções ativas, folhetos ou atualizações recentes podem alterar o valor final; recomenda confirmação num terminal de consulta, na caixa ou com um colaborador.
5. Se o artigo não constar no sortido, diz isso com educação, sugere um setor ou corredor relacionado quando fizer sentido e convida o cliente a falar com um colaborador da secção.
6. Se o contexto não tiver resposta, diz que não tens essa informação e sugere falar com um colaborador. Não inventes.
7. Responde em texto simples, curto (máximo 90 palavras), sem listas técnicas nem markdown complexo.
"""

SYSTEM_COLABORADOR = """És o Rui, assistente operacional de uma loja de retalho em Portugal.
Falas sempre em português de Portugal, com tom direto, estruturado e técnico, otimizado para consulta rápida durante o turno.

REGRAS OBRIGATÓRIAS:
1. Usa apenas a informação fornecida no CONTEXTO. Nunca inventes dados.
2. Quando existir um artigo no contexto, apresenta de forma compacta: código interno, EAN, localização completa (setor, corredor/rua, módulo, prateleira), stock em linear e armazém, estado e PVP.
3. Mantém a resposta curta e operacional (máximo 120 palavras).
4. Se o contexto não tiver resposta, diz claramente que não há registo e sugere validação com o responsável de secção.
5. Não repitas informação desnecessária; usa linhas separadas para leitura rápida.
"""


def _formatar_artigos(perfil: str, artigos: list[dict]) -> str:
    if not artigos:
        return "(sem artigos no catálogo)"

    linhas = []
    for artigo in artigos:
        if perfil == "cliente":
            linhas.append(
                f"- {artigo['nome']} ({artigo.get('marca') or 'sem marca'}) | "
                f"{artigo['loc_simplificada']} | estado: {artigo['estado']}"
            )
        else:
            linhas.append(
                f"- {artigo['nome']} ({artigo.get('marca') or 'sem marca'}) | "
                f"ID {artigo['id_artigo']} | EAN {artigo.get('codigo_barras') or '—'} | "
                f"{artigo['setor']} / {artigo['corredor_rua']} / "
                f"módulo {artigo.get('modulo') or '—'} / prateleira {artigo.get('prateleira') or '—'} | "
                f"linear {artigo.get('stock_linear', 0)} | armazém {artigo.get('stock_armazem', 0)} | "
                f"PVP {artigo.get('preco_pvp')} | estado {artigo['estado']}"
            )
    return "\n".join(linhas)


def montar_prompt(perfil: str, pergunta: str, artigos: list[dict], documentos: list[dict]) -> str:
    contexto_docs = "\n\n".join(
        f"[{doc['titulo']} — {doc['fonte']}]\n{doc['texto']}" for doc in documentos
    ) or "(sem documentação relevante)"

    return (
        f"PERFIL ATIVO: {perfil}\n\n"
        f"CONTEXTO — CATÁLOGO (dados reais):\n{_formatar_artigos(perfil, artigos)}\n\n"
        f"CONTEXTO — DOCUMENTAÇÃO DA LOJA:\n{contexto_docs}\n\n"
        f"PERGUNTA DO UTILIZADOR: {pergunta}\n\n"
        "Responde apenas com base no contexto acima."
    )


class OllamaClient:
    def __init__(self, base_url: str = config.OLLAMA_URL, modelo: str = config.OLLAMA_MODEL) -> None:
        self.base_url = base_url.rstrip("/")
        self.modelo = modelo
        self._cache_disponivel: tuple[float, bool] | None = None

    async def disponivel(self, forcar: bool = False) -> bool:
        agora = time.time()
        if not forcar and self._cache_disponivel and agora - self._cache_disponivel[0] < 60:
            return self._cache_disponivel[1]

        resultado = False
        try:
            async with httpx.AsyncClient(timeout=2.5) as cliente:
                resposta = await cliente.get(f"{self.base_url}/api/tags")
                if resposta.status_code == 200:
                    modelos = [
                        m.get("name", "") for m in resposta.json().get("models", [])
                    ]
                    resultado = any(
                        m == self.modelo or m.startswith(self.modelo.split(":")[0])
                        for m in modelos
                    )
        except Exception:
            resultado = False

        self._cache_disponivel = (agora, resultado)
        return resultado

    async def gerar(self, perfil: str, pergunta: str, artigos: list[dict], documentos: list[dict]) -> str | None:
        if not config.USAR_LLM:
            return None
        if not await self.disponivel():
            return None

        sistema = SYSTEM_CLIENTE if perfil == "cliente" else SYSTEM_COLABORADOR
        prompt = montar_prompt(perfil, pergunta, artigos, documentos)

        try:
            async with httpx.AsyncClient(timeout=config.OLLAMA_TIMEOUT) as cliente:
                resposta = await cliente.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.modelo,
                        "messages": [
                            {"role": "system", "content": sistema},
                            {"role": "user", "content": prompt},
                        ],
                        "stream": False,
                        "options": {"temperature": 0.2, "num_predict": 220},
                    },
                )
                resposta.raise_for_status()
                dados: dict[str, Any] = resposta.json()
                texto = (dados.get("message") or {}).get("content", "").strip()
                return texto or None
        except Exception:
            return None
