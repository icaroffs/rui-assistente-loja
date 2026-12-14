# Exercício de Reflexão: IA na Minha Profissão — Chatbot + RAG

**Projeto:** Rui — Assistente de Localização de Produtos  
**Área:** Retalho / Comércio a retalho  
**Data:** 14/12/2026  
**Curso:** UC00623 — Programar com sistemas de Inteligência Artificial

---

## Passo 1 — Conhecer o Cenário

### Área de trabalho
Retalho / Loja de alimentação e bens de consumo. O contexto é uma loja física com vários setores (Alimentar, Não Alimentar, Charcutaria, Garrafeira, Congelados, Frescos) e centenas de artigos no catálogo.

### Tarefa repetitiva / problema comum
Os clientes perdem tempo a procurar produtos nas prateleiras e precisam parar um colaborador para perguntar "Onde fica o X?". Os colaboradores, por sua vez, são interrompidos constantemente para responder a perguntas básicas de localização, o que retira tempo de tarefas operacionais (reposição, atendimento de caixa, gestão de stock).

### Exemplo concreto
Um cliente entra na loja e quer comprar "fraldas descartáveis" ou "queijo prato de mistura". Não sabe em que corredor estão e não quer andar à procura. Sem um assistente, tem de esperar por um colaborador ou andar pelos corredores à procura.

---

## Passo 2 — O Papel do Chatbot

### Nome e personalidade
**Nome:** Rui — Assistente de Loja.  
**Personalidade:** Acolhedor, educado, objetivo, em português de Portugal. Tom simpático mas direto, focado em ajudar o cliente a encontrar o produto rapidamente.

### Tipo de perguntas ou pedidos
O chatbot receberia pedidos como:
- "Onde ficam as fraldas descartáveis?"
- "Têm queijo prato de mistura?"
- "O vinho tinto está em que corredor?"
- "Quanto custa o leite meio-gordo?"
- "Onde são as caixas?"
- "Ler código de barras 5600000000014"

### Vantagens de ter este chatbot
- **Poupa tempo:** O cliente encontra o produto sozinho, sem esperar por um colaborador.
- **Disponível 24h:** Enquanto a loja estiver aberta, o Rui está sempre disponível.
- **Reduz interrupções:** Os colaboradores são menos interrompidos com perguntas básicas de localização.
- **Consistência:** Todas as respostas seguem a mesma lógica e usam os mesmos dados do catálogo.
- **Maior autonomia do cliente:** O cliente sente-se mais independente na loja.

### Desafios que poderiam surgir
- **Respostas incorretas:** Se o catálogo não estiver atualizado, o Rui pode indicar um corredor errado.
- **Falta de confiança:** O cliente pode preferir falar com um humano em vez de confiar no chatbot.
- **Perguntas complexas:** O Rui pode não entender pedidos muito vagos ou com erros de escrita.
- **Limite do perfil cliente:** O cliente não vê stock exato (por política da loja), o que pode gerar frustração se o produto estiver na prateleira mas esgotado.

---

## Passo 3 — O Poder do RAG

### O que é RAG
RAG (Retrieval-Augmented Generation) é um sistema que permite ao chatbot procurar informação em documentos ou bases de dados antes de responder. Em vez de confiar apenas no que o modelo "sabe", o RAG consulta fontes reais e atualizadas da loja para gerar uma resposta precisa.

### Documentos ou fontes de informação da área
No projeto Rui, as fontes usadas pelo RAG são:

| Fonte | Conteúdo | Uso |
|-------|----------|-----|
| `data/artigos.csv` | Catálogo de 106 artigos demo com nome, marca, setor, corredor, preço, stock | Respostas de localização e preço |
| `data/loja_rui.db` | Base SQLite com 1.883 artigos (106 demo + 1.777 importados Recheio) | Pesquisa principal de produtos |
| `data/docs_loja/` | Documentação da loja (guia da planta, procedimentos) | Respostas sobre zonas, horários, regras |
| `data/setores_mapa.json` | Zonas da loja, coordenadas da planta SVG | Destaque visual da zona no mapa |
| `data/sinonimos_retalho.json` | 760 sinónimos do retalho (ex.: biscoito ↔ bolacha) | Entender variações de linguagem do cliente |

### Como o RAG torna o chatbot mais útil
Um chatbot normal (sem RAG) responde com base no que aprendeu durante o treino — pode inventar preços, corredores ou produtos que não existem. Com RAG, o Rui:
- **Nunca inventa dados:** Só responde com base no catálogo real da loja.
- **Está sempre atualizado:** Quando o CSV ou a base de dados são atualizados, as respostas refletem a mudança imediatamente.
- **Indica localização exata:** Pode dizer o setor, corredor, módulo e prateleira porque consulta a base de dados real.
- **Usa sinónimos:** Entende que "biscoito" e "bolacha" são a mesma coisa graças ao dicionário de sinónimos carregado.

---

## Passo 4 — Sugestão de Implementação

### Nome do projeto
**Rui — Assistente de Localização de Produtos**

### Funcionalidade principal
Um chatbot de retalho que ajuda clientes e colaboradores a encontrar produtos na loja física, indicando o setor e corredor exatos, com suporte a pesquisa por texto, código de barras (EAN) e planta interativa com destaque pulsante da zona.

### Documentos para o RAG
- Catálogo de artigos (CSV/SQLite) com nome, marca, setor, corredor, localização, stock, preço.
- Documentação da loja (PDFs/Markdown) com procedimentos, horários, regras de funcionamento.
- Planta da loja em SVG com zonas mapeadas (coordenadas percentuais).
- Dicionário de sinónimos do retalho (760 termos).

### Ferramentas que usaria
| Camada | Ferramenta | Justificação |
|--------|-----------|--------------|
| Chatbot (LLM) | Ollama com modelo `qwen2.5:7b` (local) | Funciona 100% offline, sem dados saírem da loja |
| RAG / Vetorização | FAISS ou NumPy (embeddings locais por hashing) | Sem downloads, sem chamadas externas, privacidade total |
| Backend | FastAPI + Python 3.10+ | API rápida, documentação automática, fácil de manter |
| Base de dados | SQLite | Leve, sem servidor, adequado para loja única |
| Frontend | HTML/CSS/JS puro (mobile-first, sem CDN) | Leve, funciona em qualquer navegador, PWA instalável |
| PWA | Service Worker + manifest.json | Instalável no telemóvel, funciona parcialmente offline |

### Como mediria o sucesso
- **Redução de interrupções aos colaboradores:** Menos perguntas básicas de localização dirigidas ao staff.
- **Tempo médio de pesquisa:** Cliente encontra o produto mais rápido (ex.: de 3 minutos para 30 segundos).
- **Taxa de acerto:** Percentagem de pesquisas que devolvem uma localização correta.
- **Satisfação do utilizador:** Feedback direto de clientes e colaboradores.
- **Uso da PWA:** Número de instalações no telemóvel dos clientes.

---

## Passo 5 — Reflexão Final

### Riscos ou preocupações
**Exemplo:** "E se o Rui der uma resposta errada e indicar o corredor errado a um cliente?"

**Como minimizaria:**
- O Rui nunca inventa dados: se não encontrar o produto, diz claramente "Não encontrei" e sugere falar com um colaborador.
- O catálogo é atualizado regularmente via importação de CSV.
- Existe um perfil colaborador com dados técnicos para validação humana.
- Os logs de pesquisa registam termos "não encontrados", permitindo identificar lacunas no catálogo.

### Escalabilidade e acessibilidade
- **Barato:** Funciona em hardware modesto (um computador da loja), sem custos de API externa nem subscrições.
- **Fácil de usar:** Interface mobile-first, simples, com chips de pesquisa rápida e leitor de código de barras.
- **Acessível a todos:** PWA instalável, funciona em navegadores modernos, tema verde com bom contraste, suporte a leitores de ecrã (aria-labels).
- **Privacidade:** 100% local, nenhum dado de cliente sai da loja (cumpre RGPD por design).

---

## Pergunta para Discussão em Grupo

"Se o seu chatbot + RAG pudesse fazer apenas uma coisa para melhorar o seu dia-a-dia, o que seria?"

> No caso do Rui, a resposta seria: **indicar imediatamente em que corredor está cada produto, para que clientes e colaboradores não percam tempo à procura.**

---

## Conclusão

O projeto Rui nasceu exatamente desta reflexão: imaginar como um chatbot + RAG poderia resolver um problema real do retalho (encontrar produtos na loja) de forma 100% local, privada e acessível. O resultado é um assistente funcional que combina pesquisa em catálogo (SQLite + RapidFuzz), documentação (RAG/FAISS), planta interativa e dois perfis de utilizador (cliente e colaborador), tudo sem depender de serviços externos.
