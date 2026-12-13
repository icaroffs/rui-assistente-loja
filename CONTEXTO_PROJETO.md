# 📋 CONTEXTO DO PROJETO — Rui — Assistente de Localização de Produtos
**Data:** 12/12/2026 | **Entrega:** 15/12/2026 (aula) | **Curso:** UC00623

## 📁 Localização do projeto
`C:\Users\icaro\OneDrive\Documents\Icaro Estudos\EISnt\UC00623\Assistente_loja`

## ✅ Estado atual do código

### Funcionalidades implementadas
- Cascata de pesquisa: código de barras → SQLite → RapidFuzz → RAG (FAISS) → Ollama
- Perfis RBAC: Cliente (sem login, sem stock exato) e Colaborador (PIN `1234`, stocks, PVP, logs)
- Planta interativa em SVG com destaque pulsante da zona
- Leitor de código de barras (BarcodeDetector + introdução manual)
- Interface mobile-first, tema verde para o cliente, personagem Rui (avatar/hero/favicon)
- Rui reconhece o próprio nome ("rui", "olá rui", "bom dia Rui")
- PWA: manifest.json, sw.js, ícones 192×192/512×512, registo de Service Worker
- Histórico de pesquisas do cliente (localStorage, max 6 entradas)
- Sinónimos: biscoito↔bolacha, cao↔racao, gato↔gatos, pet↔cao
- Painel de logs e exportação CSV (colaborador)
- Degradação graciosa sem Ollama/FAISS

### Dados
- Base: `data/loja_rui.db` — 1.883 artigos (106 demo + 1.777 importados Recheio)
- Staging: `data/staging_catalogo_recheio.csv` (1.777 artigos)
- Backups: `data/backups/`
- Logs de pesquisa: limpos (0 registos)

## 🐙 Git / GitHub

### Commits locais (25)
```
0d76a61 fix: corrige sobreposicao de botoes no mobile com word-break no bubble
bf2537f entrega: atualiza documentacao com 22 commits e movimento do sinonimos para data/
75ddf90 melhora: move sinonimos_retalho.json para data/ e atualiza caminho no backend
efda1dd fix: resposta de categoria nao repete o setor nem categorias contidas nele (ex.: nao alimentar)
e30888c fix: resposta de categoria nao repete o setor nem categorias genericas como nao alimentar
732beb0 melhora: integra ficheiro JSON de sinonimos do retalho (760 termos) ao dicionario de pesquisa
35f80b6 melhora: resposta de categoria mostra apenas o corredor, itens relacionados vao como botoes abaixo
820f808 melhora: remove 'Nenhum dado sai da loja' do aviso de rede interna
9a93141 melhora: texto da tela inicial mais claro (procure o produto na loja)
20e76ea fix: resposta de categoria nao renderiza cartao de produto unico
0fa6837 melhora: pesquisa sem correspondência exata trata como categoria quando não há correspondência parcial forte
04b4018 fix: 'tenho' ignorado como categoria; botoes de categoria com estilo visual distinto
b822119 melhora: esquema BD inclui coluna categoria, importacao CSV categoriza automaticamente
0c022a5 melhora: coluna categoria na base, resposta mostra categorias do corredor e botoes no frontend
9bcc4e3 fix: remove 'onde' e artigos da resposta de categoria (ex.: 'onde ficam as fraldas' nao diz mais 'Encontrei onde/as')
8e142b8 melhora: resposta de categoria sem cartao do artigo e nomes resumidos dos itens relacionados
5e10211 melhora: resposta de categoria para pesquisas genericas (ex.: fraldas descartaveis mostra corredor NA6 e itens relacionados)
e53e9fd fix: corrigir envio duplicado, aviso de campo vazio, atalho '/' e limpar EAN manual no scanner
a20a2db fix: elimina duplicacao do label 'Pesquisas recentes' no canto inferior (renderizado duas vezes)
d4d2eff entrega: atualiza CONTEXTO_PROJETO.md e AI-LOG.md com estado do git e proximos passos
c34becd documentacao: adiciona CONTEXTO_PROJETO.md e dados de catálogo (artigos.csv, setores_mapa.json, docs_loja)
d8477e7 documentacao IA: AI-LOG.md e README com ferramenta utilizada
896a674 interface mobile-first: index.html, estilo, app.js e planta SVG
9f79467 estrutura base do projeto: backend, scripts, requisitos, README e manual
```

### 🐛 Correções e melhorias aplicadas nesta sessão
- **Bug visual:** label "Pesquisas recentes" duplicado no canto inferior (renderizado 2×) — corrigido.
- **Bug UX:** botão Enviar/input podiam ser acionados várias vezes durante a chamada à API — agora desativados durante a chamada.
- **Bug UX:** enviar campo vazio era ignorado silenciosamente — agora mostra toast e devolve foco ao input.
- **Melhoria:** atalho `/` foca o input de pesquisa.
- **Melhoria:** campo EAN manual do scanner é limpo após pesquisa.
- **Melhoria (UX):** pesquisas de categoria genérica (ex.: "fraldas descartáveis") indicam o corredor/setor e listam itens relacionados com nomes resumidos, sem mostrar cartão de um único produto.
- **Fix (UX):** "onde" e artigos (o/a/os/as) não aparecem mais como nome da categoria na resposta.
- **Nova funcionalidade:** coluna `categoria` adicionada à tabela `artigos` (populada com 1883 artigos). Pesquisas de categoria agora mostram as outras categorias disponíveis no mesmo corredor (ex.: "Também encontra: Fraldas, Não Alimentar, Toalhitas e Lenços"). Frontend renderiza botões de categoria que disparam nova pesquisa ao clicar.
- **Persistência:** esquema BD cria coluna `categoria` automaticamente; importação CSV categoriza artigos novos.
- **Fix (UX):** "tenho", "tenha", "tenham", "ter" ignorados como nome de categoria (ex.: "tenho fraldas" responde "Encontrei fraldas...").
- **Visual (CSS):** botões de categoria com fundo verde-claro distinto para destacar como elementos clicáveis.
- **Lógica de decisão:** pesquisa sem correspondência exata ao termo completo trata como categoria quando não há correspondência parcial forte com o nome do artigo (ex.: "onde tem fraldas" → categoria; "leite meio-gordo" → artigo específico).
- **Fix (UX):** resposta de categoria não renderiza mais cartão de produto único abaixo do texto (ex.: "onde tem fraldas" não mostra mais o cartão do Pampers).
- **Melhoria (UX):** texto da tela inicial alterado de "Encontro qualquer produto da loja" para "Procure o produto na loja e descubro em que corredor está" — mais claro e evita confusão.
- **Fix (UX):** resposta de categoria agora mostra apenas o corredor (ex.: "Encontrei fraldas no Setor Não Alimentar, Corredor NA6.") sem listar itens relacionados no texto — os itens relacionados aparecem como botões clicáveis abaixo da resposta.
- **Organização:** ficheiro `sinonimos_retalho.json` movido da raiz para `data/sinonimos_retalho.json` e caminho atualizado no `backend/database.py`.

### Configuração Git
- user.name: Icaro Estudos
- user.email: icaro.estudos@email.com
- Branch: `main` (renomeada de `master`)
- Repositório: inicializado localmente (sem remote ainda) — pronto para receber `origin` e fazer push

### ⏳ PENDENTE — Criar repositório no GitHub e fazer push
No GitHub (web): criar repositório público `rui-assistente-loja`, depois:
```bat
git remote add origin https://github.com/<SEU-USER>/rui-assistente-loja.git
git push -u origin main
```

### ⏳ PENDENTE — Adicionar professor como colaborador
No GitHub: Settings → Collaborators → Add people → `rsilva1977` (obrigatório para avaliação)

## 📝 Entregáveis UC00623 — Estado

| Entregável | Estado |
|---|---|
| Código fonte completo | ✅ |
| README.md com ferramenta de IA (OpenCode) | ✅ Atualizado |
| AI-LOG.md (diário IA) | ✅ Criado |
| .gitignore | ✅ Existe |
| Git com commits evolutivos | ✅ 3 commits locais |
| Repositório público GitHub | ❌ Não criado ainda |
| Professor rsilva1977 como colaborador | ❌ Não adicionado |
| Submissão no Moodle (ZIP + link) | ❌ Não feita |
| Demonstração ao vivo (15/12/2026) | ❌ Não preparada |

## 🚀 Como arrancar o projeto

```bat
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Ou duplo clique em `start.bat`

Aceder: `http://localhost:8000`  
PIN colaborador: `1234`  
LLM: desativado por defeito nos testes (`RUI_USAR_LLM=0`)

## 🧪 Testes validados
- `scripts/_teste_api.py`: 38 verificações OK (anteriormente)
- Teste móvel Playwright: 5 chips, 1 zona ativa, sem overflow, sem erros
- PWA: /manifest.json, /sw.js, ícones com status 200
- Sinónimos e saídas do Rui: funcionando

## 📌 Próximos passos (amanhã)
1. Criar repo público no GitHub e fazer push
2. Adicionar rsilva1977 como colaborador
3. Fazer ZIP para Moodle (excluir .venv/, data/loja_rui.db, data/backups/, data/staging_*.csv)
4. Submeter no Moodle com link do repo + nome
5. Ensaio da demonstração (10 min)

## 🛠️ Ficheiros-chave
- `backend/main.py` — API FastAPI, rotas PWA
- `backend/search.py` — cascata de pesquisa, deteção do nome "rui"
- `backend/database.py` — SQLite, sinónimos (_SINONIMOS), vocabulário
- `frontend/index.html` — HTML com manifest, meta PWA, registo SW
- `frontend/static/app.js` — lógica frontend, histórico pesquisas
- `frontend/static/style.css` — tema verde, layout
- `frontend/static/manifest.json` — manifesto PWA
- `frontend/static/sw.js` — service worker
- `AI-LOG.md` — diário IA
- `README.md` — documentação + ferramenta IA