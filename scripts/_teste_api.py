import json
import sys
import time

import httpx

BASE = "http://127.0.0.1:8000"
FALHAS = []


def verificar(nome, condicao, detalhe=""):
    if condicao:
        print(f"OK   {nome}")
    else:
        print(f"FALHA {nome} {detalhe}")
        FALHAS.append(nome)


def esperar_servidor():
    for _ in range(40):
        try:
            resposta = httpx.get(f"{BASE}/api/health", timeout=1.5)
            if resposta.status_code == 200:
                return resposta.json()
        except Exception:
            pass
        time.sleep(0.3)
    raise SystemExit("Servidor não arrancou.")


saude = esperar_servidor()
print("HEALTH:", json.dumps(saude, ensure_ascii=False)[:400])
verificar("health ok", saude["estado"] == "ok" and saude["artigos"] >= 106, saude)
verificar("rag indexado", saude["rag"]["chunks"] > 0, saude["rag"])

raiz = httpx.get(BASE + "/")
verificar("index serve HTML", raiz.status_code == 200 and "Rui" in raiz.text)
verificar("css servido", httpx.get(BASE + "/static/style.css").status_code == 200)
verificar("js servido", httpx.get(BASE + "/static/app.js").status_code == 200)
verificar("planta svg servida", httpx.get(BASE + "/static/planta_loja.svg").status_code == 200)

planta = httpx.get(BASE + "/api/planta").json()
verificar("planta com 30 zonas", len(planta["zonas"]) == 30, len(planta["zonas"]))
verificar("imagem da planta", planta["imagem_url"].endswith("planta_loja.svg"))
verificar("coordenadas percentuais", all(0 <= z["x"] <= 100 and 0 <= z["y"] <= 100 for z in planta["zonas"]))

r = httpx.post(BASE + "/api/chat", json={"mensagem": "Onde ficam as caixas?", "perfil": "cliente"}).json()
verificar("zona caixas", r["zonas"] == ["Caixas"], r["zonas"])
verificar("sem stock no perfil cliente", r["artigo"] is None or "stock_linear" not in r["artigo"])

r = httpx.post(
    BASE + "/api/chat",
    json={"mensagem": "ola onde estão os azeites", "perfil": "cliente"},
).json()
verificar(
    "saudação + plural encontra azeite",
    r["artigo"] is not None and r["artigo"]["nome"] == "Azeite Virgem Extra 750ml",
    r.get("artigo"),
)
verificar("azeite no corredor A1", r["zonas"] == ["A1"], r["zonas"])

r = httpx.post(
    BASE + "/api/chat",
    json={"mensagem": "onde estão os congelados", "perfil": "cliente"},
).json()
verificar("congelados destacam C1", r["zonas"] == ["C1"], r["zonas"])

r = httpx.post(BASE + "/api/chat", json={"mensagem": "cafe sical", "perfil": "cliente"}).json()
verificar(
    "marca em falta sugere café",
    r["artigo"] is not None
    and r["artigo"]["nome"] == "Café Moído 250g"
    and "sical" in r["resposta"].lower(),
    r.get("artigo"),
)
verificar("café no corredor A3", r["zonas"] == ["A3"], r["zonas"])

r = httpx.post(BASE + "/api/chat", json={"mensagem": "setor do cafe", "perfil": "cliente"}).json()
verificar(
    "setor do café responde com o corredor",
    r["artigo"] is not None and r["zonas"] == ["A3"] and "Corredor A3" in r["resposta"],
    r.get("resposta", "")[:120],
)

r = httpx.post(BASE + "/api/chat", json={"mensagem": "chocolate", "perfil": "cliente"}).json()
verificar(
    "chocolate vai à mercearia",
    r["artigo"] is not None
    and r["artigo"]["nome"].startswith("Chocolate")
    and r["zonas"] == ["A3"],
    r.get("artigo"),
)

r = httpx.post(BASE + "/api/chat", json={"mensagem": "biscoito maria", "perfil": "cliente"}).json()
verificar(
    "biscoito encontra bolachas",
    r["artigo"] is not None and "Bolachas Maria" in r["artigo"]["nome"],
    r.get("artigo"),
)

r = httpx.post(
    BASE + "/api/chat",
    json={"mensagem": "quero um vinho Quinta do Noval", "perfil": "cliente"},
).json()
verificar(
    "marca de vinho em falta",
    r["artigo"] is not None and "noval" in r["resposta"].lower(),
    r.get("resposta", "")[:120],
)

r = httpx.post(BASE + "/api/chat", json={"mensagem": "arroz", "perfil": "cliente"}).json()
verificar("cliente encontra arroz", r["artigo"]["nome"] == "Arroz Agulha 1kg", r.get("artigo"))
verificar("cliente sem stock exato", "stock_linear" not in r["artigo"] and "stock_armazem" not in r["artigo"])
verificar("cliente com localização", "A1" in r["zonas"], r["zonas"])

r = httpx.get(BASE + "/api/barcode/5600000000014", params={"perfil": "cliente"}).json()
verificar("barcode cliente", r["origem"] == "codigo_barras" and r["artigo"]["nome"].startswith("Vinho Tinto"))

r = httpx.get(BASE + "/api/barcode/2000000534077", params={"perfil": "cliente"}).json()
verificar(
    "barcode do catálogo importado",
    r["origem"] == "codigo_barras" and r["artigo"]["nome"] == "Azeite 3L",
    r.get("artigo"),
)

r = httpx.post(BASE + "/api/chat", json={"mensagem": "arroz", "perfil": "colaborador"}).json()
verificar("colaborador exige token (403)", r.get("detail") is not None)

r = httpx.post(BASE + "/api/auth/colaborador", json={"pin": "errado"})
verificar("PIN errado dá 401", r.status_code == 401, r.status_code)

r = httpx.post(BASE + "/api/auth/colaborador", json={"pin": "1234"})
verificar("PIN correto dá token", r.status_code == 200 and "token" in r.json())
token = r.json()["token"]

r = httpx.post(
    BASE + "/api/chat",
    json={"mensagem": "arroz", "perfil": "colaborador", "token": token},
).json()
verificar("colaborador vê stock", r["artigo"]["stock_linear"] == 24 and r["artigo"]["stock_armazem"] == 30, r.get("artigo"))
verificar("colaborador vê EAN", r["artigo"]["codigo_barras"] == "5600000000182")

r = httpx.get(BASE + "/api/barcode/5600000000014", params={"perfil": "colaborador", "token": token}).json()
verificar("barcode colaborador", r["artigo"]["modulo"] == "M1" and r["artigo"]["prateleira"] == "P2")

r = httpx.get(BASE + "/api/logs/resumo", params={"token": token})
dados = r.json()
verificar("resumo de logs", r.status_code == 200 and dados["total"] > 0)
verificar("rankings presentes", all(k in dados for k in ("nao_encontrados", "setores", "sem_stock", "duvidas_preco")))

r = httpx.get(BASE + "/api/logs/exportar", params={"token": token})
verificar("exportação CSV", r.status_code == 200 and "termo_pesquisado" in r.text)
verificar("CSV com BOM", r.content.startswith(b"\xef\xbb\xbf"))

r = httpx.get(BASE + "/api/logs/resumo", params={"token": "invalido"})
verificar("logs protegidos por token", r.status_code == 403, r.status_code)

r = httpx.post(BASE + "/api/chat", json={"mensagem": "   ", "perfil": "cliente"})
verificar("mensagem vazia rejeitada", r.status_code == 422, r.status_code)

r = httpx.post(BASE + "/api/chat", json={"mensagem": "teste", "perfil": "admin"})
verificar("perfil inválido rejeitado", r.status_code == 422, r.status_code)

print("\nFALHAS:", FALHAS if FALHAS else "nenhuma")
sys.exit(1 if FALHAS else 0)
