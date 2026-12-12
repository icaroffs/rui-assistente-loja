# Rui — Assistente de Localização de Produtos

Assistente de loja, 100% local, que diz a clientes e colaboradores **onde está cada produto**,
com apoio de pesquisa inteligente (SQLite + RapidFuzz + RAG/FAISS + Ollama) e uma planta
interativa da loja.

> Funciona apenas na rede interna da loja. Nenhum dado sai da loja.

## Ferramenta de IA utilizada

Este projeto foi desenvolvido com o **OpenCode** como assistente de programação (pair programming com IA), conforme exigido pela UC00623. A IA foi usada para gerar esboços de funcionalidades, corrigir erros e integrar componentes, sendo que todo o código foi revisto, testado e compreendido pelo autor. O registo detalhado da interação encontra-se em `AI-LOG.md`.

---

## Funcionalidades

- **Pesquisa em cascata** — código de barras → catálogo SQLite → RapidFuzz → documentação (RAG/FAISS) → Ollama.
- **Nunca inventa dados** — se não souber, diz que não encontrou e sugere alternativas.
- **Marca/variedade inexistente** — explica que não a tem no catálogo e indica o artigo mais próximo (ex.: "cafe sical" → Café Moído 250g, Delta, corredor A3), sem a fazer passar por outra marca.
- **Dois perfis (RBAC)**
  - **Cliente** (sem login): localização simplificada, preço de referência com aviso; **nunca** mostra stock exato.
  - **Colaborador** (PIN de turno): ID interno, EAN, corredor/módulo/prateleira, stock linear/armazém, PVP, alertas e logs.
- **Planta interativa** em SVG com destaque pulsante da zona encontrada, legendas por setor e lista de corredores.
- **Leitor de código de barras** pela câmara (quando o browser suporta `BarcodeDetector`) com introdução manual como alternativa.
- **Painel de inteligência operacional** (colaborador): termos não encontrados, setores mais procurados, atenção de reposição, dúvidas de preço e exportação CSV.
- **Degradação graciosa** — sem Ollama ou sem FAISS a aplicação continua a responder com respostas determinísticas.

---

## Requisitos

- Python **3.10+** (o manual sugere 3.11+; testado em 3.10.4).
- Windows, Linux ou macOS.
- Opcional: [Ollama](https://ollama.com) com um modelo (por omissão `qwen2.5:7b`) para respostas em linguagem natural.
- Opcional: `faiss-cpu` — se não estiver disponível, é usado um índice NumPy equivalente.

Tudo o resto corre localmente. Não é necessária ligação à Internet em produção.

---

## Instalação

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Em Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Arranque

### Forma rápida (Windows)

Duplo clique em **`start.bat`** (cria o ambiente virtual e instala dependências na primeira execução).

### Manual

```bat
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Abrir no browser: **http://localhost:8000**

O catálogo (`data/artigos.csv`) é importado automaticamente no arranque. Para importar manualmente:

```bat
.venv\Scripts\python.exe scripts\importar_catalogo.py
```

### Catálogos de fornecedor (iPaper)

Também é possível alimentar o catálogo a partir de um folheto online (ex.: Recheio). O script lê o texto das páginas, extrai nomes/referências, sugere a localização na planta e escreve primeiro um CSV de *staging* (sem alterar a base):

```bat
.venv\Scripts\python.exe scripts\importar_catalogo_url.py --url "https://folhetos.recheio.pt/.../?page=76" --staging data\staging_catalogo_recheio.csv
```

Depois de revisar o CSV, aplicar à base (cria backup automático em `data/backups/`):

```bat
.venv\Scripts\python.exe scripts\importar_catalogo_url.py --url "https://folhetos.recheio.pt/.../?page=76" --staging data\staging_catalogo_recheio.csv --aplicar
```

- EAN-13, preços e stocks são **simulados** (válidos e plausíveis), não vêm do folheto.
- As localizações são **sugeridas** por secção/palavras do nome e ficam marcadas para confirmação (`localizacao_a_confirmar=sim`).
- O sortido próprio (`data/artigos.csv`) tem prioridade sobre as referências importadas, que aparecem como alternativa.

---

## Acesso colaborador

- **PIN por omissão:** `1234`
- Configurável com a variável de ambiente `RUI_PIN` (recomendado alterar em produção).
- O PIN gera um token HMAC válido por 8 horas (duração de um turno).
- O segredo do token é guardado em `data/.auth_secret` (gerado automaticamente).

Botão **Cliente/Colaborador** no topo → introduzir PIN → desbloqueia stocks, localização técnica e logs.

---

## Variáveis de ambiente

| Variável | Omissão | Descrição |
|---|---|---|
| `RUI_PIN` | `1234` | PIN de turno do colaborador |
| `RUI_TOKEN_TTL` | `28800` | Validade do token em segundos (8 h) |
| `RUI_USAR_LLM` | `1` | `0` desativa o Ollama e usa só respostas determinísticas |
| `RUI_OLLAMA_URL` | `http://localhost:11434` | Endereço do Ollama |
| `RUI_OLLAMA_MODEL` | `qwen2.5:7b` | Modelo a usar |
| `RUI_OLLAMA_TIMEOUT` | `25` | Timeout das chamadas ao Ollama (segundos) |
| `RUI_IMPORTAR_NO_ARRANQUE` | `1` | `0` impede a importação automática do CSV |
| `RUI_DB` | `data/loja_rui.db` | Caminho da base SQLite |
| `RUI_CSV` | `data/artigos.csv` | Caminho do catálogo CSV |

Exemplo (Windows):

```bat
set RUI_PIN=9876
set RUI_USAR_LLM=0
```

---

## API

| Método | Rota | Acesso | Descrição |
|---|---|---|---|
| `GET` | `/` | público | Interface web |
| `GET` | `/api/health` | público | Estado do servidor, catálogo, RAG e Ollama |
| `GET` | `/api/planta` | público | Zonas da loja e URL da planta |
| `POST` | `/api/chat` | público / colaborador | Pesquisa por texto |
| `GET` | `/api/barcode/{codigo}` | público / colaborador | Pesquisa por EAN ou código interno |
| `POST` | `/api/auth/colaborador` | público | Login com PIN → token |
| `GET` | `/api/logs/resumo` | colaborador | Rankings e estatísticas |
| `GET` | `/api/logs/lista` | colaborador | Últimos registos |
| `GET` | `/api/logs/exportar` | colaborador | Exportação CSV (UTF-8 com BOM, `;`) |

Exemplos:

```bat
curl -X POST http://localhost:8000/api/chat -H "Content-Type: application/json" ^
     -d "{\"mensagem\":\"arroz\",\"perfil\":\"cliente\"}"

curl -X POST http://localhost:8000/api/auth/colaborador -H "Content-Type: application/json" ^
     -d "{\"pin\":\"1234\"}"
```

Nas rotas de colaborador, o token pode ir em `?token=...` ou no cabeçalho `X-Rui-Token`.

---

## Estrutura do projeto

```
Assistente_loja/
├── backend/
│   ├── main.py          # API FastAPI, arranque e autenticação
│   ├── config.py        # Configuração e variáveis de ambiente
│   ├── database.py      # SQLite, importação CSV, pesquisa fuzzy e logs
│   ├── search.py        # Cascata de pesquisa e respostas por perfil
│   ├── rag_store.py     # Chunking, embeddings locais e índice FAISS/NumPy
│   ├── llm_client.py    # Prompts e cliente Ollama com fallback
│   ├── auth.py          # Token HMAC do colaborador
│   └── schemas.py       # Modelos de pedido/resposta
├── data/
│   ├── artigos.csv      # Catálogo demo (106 artigos)
│   ├── setores_mapa.json# Zonas e coordenadas da planta
│   ├── docs_loja/       # Documentação usada pelo RAG
│   └── loja_rui.db      # Base SQLite (gerada)
├── frontend/
│   ├── index.html
│   └── static/
│       ├── style.css
│       ├── app.js
│       └── planta_loja.svg
├── scripts/
│   ├── importar_catalogo.py
│   └── _teste_api.py / _teste_local.py   # testes de fumo
├── requirements.txt
├── start.bat
└── README.md
```

---

## Catálogo

`data/artigos.csv` tem 106 artigos de demonstração com os campos:

`id_artigo`, `codigo_barras`, `nome`, `marca`, `setor`, `corredor_rua`, `modulo`,
`prateleira`, `loc_simplificada`, `stock_linear`, `stock_armazem`, `preco_pvp`,
`estado`, `atualizado_em`.

- `estado`: `ativo`, `sem_stock` ou `nao_trabalhado`.
- Os EAN são fictícios, únicos e com dígito de controlo válido.
- Para substituir por dados reais, mantenha as mesmas colunas e volte a importar.

**Setores mapeados:** Garrafeira (G1–G4), Alimentar (A1–A6), Não Alimentar (NA1–NA6),
Charcutaria (CH1–CH3), Congelados (C1–C2), Frescos (Padaria, Frutaria, Peixaria)
e áreas de apoio (Entrada, Saída, Caixas, Armazém, Receção, Atendimento).

---

## Testes de fumo

Com o servidor a correr:

```bat
.venv\Scripts\python.exe scripts\_teste_api.py
```

Valida saúde, páginas estáticas, planta, pesquisa, perfis, PIN, barcode, logs e exportação.

Sem servidor (respostas diretas):

```bat
set RUI_USAR_LLM=0
.venv\Scripts\python.exe scripts\_teste_local.py
```

---

## Limitações e notas

- **Câmara / leitor de código:** o `BarcodeDetector` e o acesso à câmara só funcionam em
  `localhost` ou **HTTPS**. Numa rede interna com IP, use `http://localhost` no dispositivo
  ou configure HTTPS; a introdução manual do EAN funciona sempre.
- **Ollama opcional:** sem Ollama ativo, as respostas são geradas por templates determinísticos
  (mais secas, mas corretas e sem invenções).
- **Embeddings offline:** são calculados localmente por hashing de palavras e n-gramas
  (dim. 512), sem downloads nem chamadas externas.
- **Preços:** são sempre apresentados como referência, com aviso para confirmar na caixa,
  num terminal ou com um colaborador.
- **Dados de demonstração:** os artigos, stocks, preços e EAN são fictícios.
- **Catálogo de fornecedor importado:** EAN, preços e stocks continuam simulados e as localizações são sugestões a confirmar; o sortido próprio tem prioridade nas respostas.

---

## Resolução de problemas

| Sintoma | Causa provável | Solução |
|---|---|---|
| `UNIQUE constraint failed: artigos.codigo_barras` | CSV com EAN duplicados | Garantir EAN únicos no CSV |
| Página abre mas sem respostas | Servidor ainda a arrancar | Aguardar o log `RAG pronto` e recarregar |
| Respostas “sem LLM” | Ollama indisponível | Arrancar `ollama serve` e `ollama pull qwen2.5:7b`, ou ignorar |
| Câmara não abre no telemóvel | Origem não segura (HTTP por IP) | Usar `localhost` ou HTTPS |
| PIN rejeitado | `RUI_PIN` diferente | Ver variável de ambiente ou usar `1234` |
