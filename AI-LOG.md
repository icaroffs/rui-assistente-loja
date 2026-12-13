# AI-LOG — Diário de interação com IA

Projeto: Rui — Assistente de Localização de Produtos  
Curso: UC00623 · Programar com sistemas de Inteligência Artificial  
Ferramenta de IA usada: OpenCode (agente de programação com modelos Nemotron / DeepSeek)

---

## Ferramenta e utilização

Utilizei o OpenCode como assistente de programação ao longo de todo o projeto. A IA foi usada para:
- Implementar a cascata de pesquisa (código de barras → SQLite → RapidFuzz → RAG/FAISS → Ollama)
- Criar o frontend mobile-first (HTML/CSS/JS puro, sem CDN)
- Implementar a planta interativa em SVG com destaque pulsante
- Implementar perfis RBAC (cliente / colaborador com PIN)
- Adicionar suporte a PWA (manifest, service worker, ícones)
- Adicionar histórico de pesquisas do cliente (localStorage)
- Expandir o dicionário de sinónimos (biscoito/bolacha, cao/racao, gato/gatos, pet/cao)
- Corrigir o layout (efeito branco no fundo do chat)

---

## Prompts significativos

### Prompt 1 — Interface móvel com personagem Rui e tema verde
**O que escrevi:** "vamos adicionar ele a nossa interface, junto com uma interface mais limpa usando mais a cor verde predominante para o cliente" (acompanhado de duas imagens de referência do personagem Rui e de um mockup de app móvel)

**O que esperava:** Substituir o logotipo "R" por uma imagem do personagem Rui, mudar a paleta de azul para verde predominante no perfil cliente, manter todas as funcionalidades (pesquisa, planta, PIN, scanner, logs).

**O que obtive:** Avatar do Rui na barra superior e nas respostas do bot, hero com o Rui na tela de boas-vindas, favicon, tema verde em bolhas do utilizador, botão Enviar, pills, chips, links de zona, cartões de artigos. Layout mantido sem overflow.

---

### Prompt 2 — PWA (Progressive Web App)
**O que escrevi:** "vamos ao pwa"

**O que esperava:** Tornar a aplicação instalável no telemóvel (ícone no ecrã inicial, abertura sem barra de endereços, funcionamento parcial offline).

**O que obtive:** `manifest.json` com nome, ícones 192×192 e 512×512, atalhos; `sw.js` com cache-first para assets estáticos e rede-first para a API; rotas no backend para servir `/manifest.json`, `/sw.js`, `/icon-192.png`, `/icon-512.png`; meta tags PWA no `index.html`; registo do Service Worker no frontend. Validado em Chrome headless (recursos servidos com status 200, sem erros).

---

### Prompt 3 — Histórico de pesquisas do cliente
**O que escrevi:** "sim vamos ao historico de pesquisas"

**O que esperava:** O cliente pudesse ver e reaceder rapidamente às últimas pesquisas feitas.

**O que obtive:** Secção "Pesquisas recentes" fora da tela de boas-vindas (visível sempre para o cliente), guardada em `localStorage` (chave `rui_pesquisas_recentes`), máximo 6 entradas, sem duplicados, mais recente primeiro. Clicar num chip reenvia a pesquisa. Persiste após recarregar a página.

---

## Iteração de correção

**Problema:** Após adicionar o Rui e o tema verde, o ecrã ficava com um efeito branco no fundo da página quando havia pouco conteúdo. A área de `.app` usava `background: rgba(255,255,255,0.55)` (semi-transparente), deixando transparecer o gradiente do `body`, e `.chat` não tinha `min-height: 0`, impedindo o grid de preencher o espaço.

**Correção:** Alterei `.app` para `background: #ffffff` (branco sólido) e adicionei `min-height: 0` a `.chat`. Validei com Playwright (viewport 430×900): `appH = 900`, `chatH = 773`, overflow 0, sem erros de consola.

---

## Reflexão

A IA ajudou mais na geração de código repetitivo e na estruturação de funcionalidades novas (PWA, histórico, tema). Conseguia produzir esboços funcionais rapidamente, que depois testei e ajustei. Tive de intervir sobretudo em detalhes de integração (ex.: mover o histórico de pesquisas para fora da tela de boas-vindas porque era removida ao iniciar uma pesquisa, ajustar a deteção do nome "rui" para funcionar com saudações como "olá rui", corrigir o layout do fundo). No geral, a IA acelerou muito o desenvolvimento, mas foi necessário compreender e explicar cada parte do código para consegui-lo corrigir e validar.

---

## Validação executada

- Teste móvel (Playwright, Chrome headless, 430×900): 5 chips iniciais, 1 zona ativa na planta, pesquisa de azeite OK, stocks ocultos para cliente e visíveis para colaborador, sem overflow, sem erros de consola
- Teste da PWA: `/manifest.json`, `/sw.js`, `/icon-192.png`, `/icon-512.png` servidos com status 200 e content-types corretos
- Teste de sinónimos: "cao" → Ração Cão Adulto (NA5), "racao" → mesmo artigo, "biscoito" ↔ "bolacha" → Bolachas Maria (A3)
- Teste de saudações: "rui", "olá rui", "bom dia Rui" → apresentação do assistente

---

## Sessão de preparação para entrega (13/12/2026)

- Commit `c34becd`: adicionado `CONTEXTO_PROJETO.md` e dados de catálogo (`data/artigos.csv`, `data/setores_mapa.json`, `data/docs_loja/`)
- Branch renomeada de `master` para `main`
- Backend importa corretamente (`fastapi`, `uvicorn`, `backend.config/database/search`)
- Pronto para: criar repo público no GitHub, adicionar `origin`, fazer push, adicionar `rsilva1977` como colaborador, gerar ZIP para Moodle (excluir `.venv/`, `data/loja_rui.db`, `data/backups/`, `data/staging_*.csv`) e submeter no Moodle

---

## Sessão de correções e melhorias (13/12/2026)

- Commit `a20a2db`: fix — elimina duplicação do label "Pesquisas recentes" no canto inferior
- Commit `e53e9fd`: fix — envio duplicado, aviso de campo vazio, atalho "/", limpar EAN manual no scanner
- Commit `5e10211`: melhora — resposta de categoria para pesquisas genéricas (ex.: "fraldas descartáveis" mostra corredor NA6 e itens relacionados como fraldas, toalhitas, lenços)
- Commit `8e142b8`: melhora — resposta de categoria sem cartão do artigo e nomes resumidos dos itens relacionados
- Commit `9bcc4e3`: fix — remove 'onde' e artigos da resposta de categoria (ex.: 'onde ficam as fraldas' não diz mais 'Encontrei onde/as')
- Commit `0c022a5`: melhora — coluna categoria na base, resposta mostra categorias do corredor e botões no frontend
- Commit `b822119`: melhora — esquema BD inclui coluna categoria, importacao CSV categoriza automaticamente
- Commit `04b4018`: fix — 'tenho' ignorado como categoria; botoes de categoria com estilo visual distinto
- Commit `0fa6837`: melhora — pesquisa sem correspondência exata trata como categoria quando não há correspondência parcial forte
- Commit `20e76ea`: fix — resposta de categoria nao renderiza cartao de produto unico
- Commit `820f808`: melhora — remove 'Nenhum dado sai da loja' do aviso de rede interna
- Commit `35f80b6`: melhora — resposta de categoria mostra apenas o corredor, itens relacionados vao como botoes abaixo
- Commit `517f67f`: entrega — atualiza documentacao com 18 commits e resposta de categoria simplificada
- Commit `732beb0`: melhora — integra ficheiro JSON de sinonimos do retalho (760 termos) ao dicionario de pesquisa
- Commit `efda1dd`: fix — resposta de categoria nao repete o setor nem categorias contidas nele (ex.: nao alimentar)
- Commit `75ddf90`: melhora — move sinonimos_retalho.json para data/ e atualiza caminho no backend
- Commit `0d76a61`: fix — corrige sobreposicao de botoes no mobile com word-break no bubble
