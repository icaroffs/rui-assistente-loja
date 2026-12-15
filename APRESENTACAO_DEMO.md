# 🎤 Roteiro de Apresentação — Rui — Assistente de Localização de Produtos
**Curso:** UC00623 | **Data:** 15/12/2026 | **Duração:** 10 min | **Professor:** rsilva1977

---

## 1️⃣ ROTEIRO DA DEMONSTRAÇÃO (10 minutos)

| Tempo | Tela / Ação | O que mostrar | Script sugerido |
|-------|-------------|---------------|-----------------|
| **0:00–1:00** | **Tela inicial (boas-vindas)** | Abrir `http://localhost:8000` no navegador (desktop e mobile). Mostrar o herói Rui, chips de pesquisa rápidas, aviso "Funciona apenas na rede interna da loja". | "Boa tarde, professor. Sou o Rui, o assistente de localização de produtos da loja. Esta aplicação funciona 100% local, nenhum dado sai da loja." |
| **1:00–2:30** | **Pesquisa por texto (cliente)** | Pesquisar "queijo prato de mistura" → mostrar resposta com localização (Setor Alimentar, Corredor A4) + botão "Ver na planta". Pesquisar "fraldas descartáveis" → mostrar resposta de categoria com corredor + botões de categorias relacionadas. | "O cliente não precisa de login. Basta escrever o nome do produto. Se for um artigo específico, digo onde fica. Se for uma categoria genérica como 'fraldas', indico o corredor e mostro itens relacionados." |
| **2:30–3:30** | **Leitor de código de barras** | Clicar no ícone do scanner. Tentar leitura automática (câmera). Se não funcionar em HTTP/IP, usar a introdução manual do EAN (ex: `5600000000014`). | "Temos leitor de código de barras via câmera (BarcodeDetector). Se o navegador não suportar ou não houver câmera, o cliente digita o EAN manualmente." |
| **3:30–4:30** | **Planta interativa (SVG)** | Clicar em "Ver na planta" após uma pesquisa. Mostrar destaque pulsante da zona encontrada. Clicar nas zonas da planta para ver nomes e referências. | "A planta interativa em SVG destaca a zona do produto com um efeito pulsante. O cliente pode navegar pelas zonas da loja." |
| **4:30–5:30** | **Modo colaborador (PIN 1234)** | Clicar no botão "Cliente" → mudar para "Colaborador" → digitar PIN `1234`. Mostrar que agora aparecem: stocks (linear/armazém), PVP, código interno, EAN, módulo, prateleira, e o botão "Logs" fica visível. | "O colaborador faz login com o PIN de turno (1234 por padrão). Desbloqueia dados técnicos: stocks exatos, PVP, localização completa com módulo e prateleira. O cliente nunca vê stock exato." |
| **5:30–7:00** | **Painel de logs e exportação CSV** | Clicar em "Logs". Mostrar: resumo de pesquisas, termos não encontrados, setores mais procurados, atenção de reposição, dúvidas de preço. Clicar em "Exportar CSV". | "O colaborador tem um painel de inteligência operacional: quais termos não foram encontrados, quais setores são mais procurados, alertas de reposição e dúvidas de preço. Tudo exportável para CSV." |
| **7:00–8:30** | **Degradação graciosa / PWA** | Mostrar que sem Ollama as respostas continuam funcionando (templates determinísticos). Mostrar o ícone da PWA instalável e o service worker ativo. | "O Rui tem degradação graciosa: sem Ollama ou FAISS, continua respondendo com templates. É uma PWA instalável, funciona offline parcialmente." |
| **8:30–10:00** | **Encerramento e perguntas** | Resumir funcionalidades principais. Deixar o professor testar livremente. | "O Rui nunca inventa dados — se não souber, diz que não encontrou e sugere alternativas. Obrigado!" |

---

## 2️⃣ CASOS DE TESTE (PRODUTOS PARA PESQUISAR DURANTE A DEMO)

| # | Pesquisa | Tipo | Resultado esperado | Setor / Corredor |
|---|----------|------|-------------------|------------------|
| 1 | `queijo prato de mistura` | Artigo específico | Encontrado, localização mostrada | Setor Alimentar, A4 |
| 2 | `queijo galbani` ou `parmesão` | Marca específica | Encontrado (Parmesão Galbani) | Charcutaria, CH3 |
| 3 | `fraldas descartáveis` | Categoria genérica | Resposta de categoria + botões relacionados | NA6 (exemplo) |
| 4 | `leite meio-gordo` | Artigo específico | Encontrado com localização | Setor Alimentar |
| 5 | `vinho tinto` | Categoria / artigo | Encontrado | Garrafeira, G1 |
| 6 | `mopa` | Não encontrado | "Não encontrei" + sugestão de setor | — |
| 7 | `5600000000014` | Código de barras (EAN) | Encontrado via EAN | — |
| 8 | `rui` / `olá rui` / `bom dia` | Saudação | Apresentação do assistente | — |
| 9 | `Onde ficam as caixas?` | Zona da planta | Resposta direta da zona | Caixas |
| 10 | `biscoito` ou `bolacha` | Sinônimo | Mesmo resultado (sinônimos funcionam) | A3 |

> **Dica:** Tenha esses termos copiados em um bloco de notas para colar rápido durante a demo.

---

## 3️⃣ MATERIAL DE APOIO — PONTOS-CHAVE PARA EXPLICAR AO PROFESSOR

### 🎯 O que o Rui faz
- Assistente de localização de produtos 100% local (sem internet em produção)
- Dois perfis: **Cliente** (simplificado, sem stock exato) e **Colaborador** (técnico, com stocks e PVP)
- Nunca inventa dados — se não encontra, diz claramente e sugere alternativas

### 🛠️ Arquitetura técnica
- **Backend:** FastAPI + Python 3.10+
- **Banco:** SQLite com 1.883 artigos (106 demo + 1.777 importados Recheio)
- **Cascata de pesquisa:** Código de barras → SQLite → RapidFuzz → RAG (FAISS/NumPy) → Ollama (opcional)
- **Frontend:** HTML/CSS/JS puro, mobile-first, sem CDN
- **PWA:** manifest.json, service worker, ícones 192×192/512×512
- **Embeddings:** Hashing local (offline, sem downloads)

### 🔐 Segurança e RBAC
- PIN de turno do colaborador (`1234` por padrão, configurável via `RUI_PIN`)
- Token HMAC válido por 8 horas (duração de um turno)
- Cliente nunca vê stock exato, códigos internos, módulos ou prateleiras

### 📊 Dados do catálogo
- 1.883 artigos no total
- Setores mapeados: Garrafeira (G1–G4), Alimentar (A1–A6), Não Alimentar (NA1–NA6), Charcutaria (CH1–CH3), Congelados (C1–C2), Frescos, Áreas de apoio
- Sinônimos do retalho (760 termos em `sinonimos_retalho.json`)

---

## 4️⃣ CHECKLIST DE FUNCIONAMENTO (ANTES DA DEMO)

### ✅ Servidor e backend
- [ ] Python 3.10+ instalado
- [ ] Ambiente virtual `.venv` ativo
- [ ] Dependências instaladas (`pip install -r requirements.txt`)
- [ ] Servidor rodando: `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000`
- [ ] `http://localhost:8000` carrega corretamente
- [ ] `/api/health` retorna `"estado": "ok"` com 1.883 artigos
- [ ] RAG indexado (FAISS ou NumPy backend)

### ✅ Frontend e PWA
- [ ] Ícone do Rui (favicon, avatar, hero) carregando
- [ ] Tema verde funcionando (cliente) e verde-escuro (colaborador)
- [ ] PWA instalável (ícone na tela inicial)
- [ ] Service Worker ativo (`/sw.js` com status 200)
- [ ] Ícones `/icon-192.png` e `/icon-512.png` servidos

### ✅ Funcionalidades principais
- [ ] Pesquisa por texto funciona (artigo específico)
- [ ] Pesquisa de categoria genérica (ex: "fraldas descartáveis")
- [ ] Leitor de código de barras (câmera ou manual)
- [ ] Planta interativa com destaque pulsante
- [ ] Login colaborador com PIN `1234`
- [ ] Painel de logs visível apenas para colaborador
- [ ] Exportação CSV de logs
- [ ] Histórico de pesquisas (localStorage, cliente)
- [ ] Botão "Limpar" no histórico
- [ ] Degradação graciosa sem Ollama

### ✅ Entrega (GitHub / Moodle)
- [ ] Repositório público no GitHub: `https://github.com/icaroffs/rui-assistente-loja`
- [ ] Professor `rsilva1977` adicionado como colaborador
- [ ] Código atualizado (último commit pushado)
- [ ] ZIP preparado para Moodle (excluir `.venv/`, `data/loja_rui.db`, `data/backups/`, `data/staging_*.csv`)

---

## 📝 COMANDOS RÁPIDOS

```bat
# Iniciar o servidor
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

# Ou duplo clique em start.bat

# Testes de fumo
.\.venv\Scripts\python.exe scripts\_teste_api.py

# Acessar
http://localhost:8000
PIN colaborador: 1234
```

---

Boa demonstração! 🍀
