# Manual de Criação da Aplicação — Rui: Assistente de Localização de Produtos (IA + RAG)

**Versão:** 1.0  
**Área de Aplicação:** Retalho / Cash & Carry (Apoio ao Cliente, Caixa, Reposição e Encomendas)  
**Modo de Operação:** 100% Local (Rede Wi-Fi da Loja + Ollama + SQLite + FAISS)

---

## 1. Visão Geral, Acesso e Perfis de Utilização

### 1.1 Conceito e Objetivo
O **Rui** é um assistente conversacional concebido para operar exclusivamente dentro da loja física. O objetivo é reduzir o tempo gasto por clientes e colaboradores à procura de artigos, evitar interrupções constantes no atendimento e transformar as pesquisas dos clientes em inteligência operacional (sugestões de compra, atenção de reposição e alertas de etiquetagem/preço).

### 1.2 Arquitetura de Acesso na Loja
* **Rede Local:** O servidor corre localmente na rede interna da loja, sem exposição pública externa, garantindo velocidade e privacidade dos dados de stock e preços.
* **Entrada via QR Code:** Cartazes com QR Code distribuídos pela entrada, topos de corredor e balcões abrem diretamente a aplicação web no navegador do telemóvel, sem instalação.
* **Gestão de Perfis (RBAC):**
  * **Modo Cliente (Padrão):** Abertura imediata ao ler o QR Code, sem necessidade de autenticação.
  * **Modo Colaborador:** Acesso protegido por login/PIN de turno, desbloqueando dados técnicos de localização, stocks, preços exatos, confirmação com responsável e painel/exportação de logs.

### 1.3 Regras de Comportamento por Perfil

#### Perfil A — Cliente (Hospitalidade e Clareza)
* **Tom de voz:** Educado, acolhedor, natural e objetivo.
* **Artigo / marca trabalhada:** Confirma a disponibilidade e devolve a **localização simplificada** (Setor e Corredor/Rua), podendo acrescentar pontos de referência da loja (ex.: entrada, caixas ou espaço aberto de frescos).
* **Artigo / marca não trabalhada ou não encontrada:** Informa educadamente que o produto/marca não consta no sortido atual, sugere o setor ou corredores relacionados (quando aplicável) e convida o cliente a consultar um colaborador da secção.
* **Dúvidas sobre preço:** Fornece a referência registada quando aplicável, mas avisa de forma clara que promoções ativas, folhetos ou atualizações recentes podem alterar o valor final, recomendando confirmação num terminal de consulta, na caixa ou com um colaborador.
* **Regra de privacidade:** Nunca exibe quantidades exatas de stock (linear ou armazém) ao cliente.

#### Perfil B — Colaborador (Precisão e Velocidade Operacional)
* **Tom de voz:** Direto, estruturado e técnico, otimizado para consulta rápida durante o turno.
* **Campos apresentados na resposta:**
  * Código interno do artigo e Código de Barras (EAN)
  * Localização completa: **Setor, Corredor/Rua, Módulo e Prateleira**
  * **Stock em linear** e **Stock em armazém**
  * **Estado do artigo** (`ativo`, `sem_stock`, `nao_trabalhado`)
  * **Preço atualizado (PVP)**
* **Ferramentas adicionais:** Botão **"Confirmar com Responsável"**, visualização detalhada da planta e acesso aos **logs e alertas de procura**.

---

## 2. Arquitetura Técnica e Motor de Pesquisa em Cascata

### 2.1 Stack Tecnológica
* **Backend & API:** Python 3.11+ com **FastAPI** (serve os endpoints REST e os ficheiros estáticos da interface web).
* **Base de Dados Estruturada:** **SQLite** (`loja_rui.db`) para consultas exatas e instantâneas de catálogo, códigos de barras, localizações, stocks, preços e registos de pesquisa.
* **Fonte de Atualização:** Ficheiros **CSV / Excel** exportados do sistema da loja e importados periodicamente para o SQLite.
* **Motor RAG (Documental):** **FAISS** + embeddings locais para indexar documentos da loja (descrição espacial da planta, pontos de referência e manual de procedimentos).
* **LLM Local:** **Ollama** (ex.: `qwen2.5:7b` ou `llama3.1:8b`) dedicado exclusivamente à redação de respostas naturais com base no contexto recuperado e ao apoio em perguntas abertas.
* **Frontend:** HTML5, CSS3 (design responsivo mobile-first e desktop) e JavaScript puro com suporte a leitor de código de barras pela câmara do telemóvel (ex.: `html5-qrcode`).

### 2.2 Fluxo de Pesquisa em Cascata (Determinístico + IA)
1. **Passo 1 — Deteção de Código de Barras / Código Numérico:**
   * Se o utilizador ler um código via câmara ou introduzir uma sequência numérica (8 a 13 dígitos / código interno), o sistema consulta diretamente o SQLite (`codigo_barras` ou `id_artigo`).
   * Não gasta inferência de LLM antes da busca: devolve o resultado em milissegundos adaptado ao perfil ativo e regista o evento nos logs.
2. **Passo 2 — Pesquisa Estruturada no Catálogo (Texto):**
   * Normaliza o texto (remoção de acentos/maiúsculas) e pesquisa no SQLite por correspondência exata, parcial (`LIKE`) e similaridade textual (`RapidFuzz`) nos campos `nome`, `marca` e `categoria`.
3. **Passo 3 — Pesquisa Documental (FAISS / RAG):**
   * Acionada quando a pergunta envolve orientação espacial geral (ex.: *"Onde ficam as caixas?"*, *"Onde é a peixaria?"*), procedimentos operacionais, ou quando o artigo não é encontrado no SQLite (para sugerir a secção adequada).
4. **Passo 4 — Geração de Resposta (Ollama):**
   * O backend monta um prompt restrito contendo apenas: o perfil ativo (`cliente` ou `colaborador`), os registos reais recuperados do SQLite e/ou os trechos do FAISS.
   * O modelo redige a resposta final sem inventar preços, stocks ou localizações inexistentes.

---

## 3. Modelo de Dados e Planta Física da Loja

### 3.1 Estrutura das Tabelas SQLite (`loja_rui.db`)

#### Tabela `artigos`
| Campo | Tipo | Descrição |
| :--- | :--- | :--- |
| `id_artigo` | `TEXT PRIMARY KEY` | Código interno do artigo na loja |
| `codigo_barras` | `TEXT UNIQUE` | Código EAN-13 / EAN-8 (indexado para leitura rápida) |
| `nome` | `TEXT NOT NULL` | Designação comercial do produto |
| `marca` | `TEXT` | Marca do fabricante |
| `setor` | `TEXT NOT NULL` | Setor da loja conforme planta oficial |
| `corredor_rua` | `TEXT NOT NULL` | Identificador da rua/bloco (ex.: `G2`, `A1`, `NA4`, `CH1`, `C2`, `Frutaria`) |
| `modulo` | `TEXT` | Número ou código do módulo na rua |
| `prateleira` | `TEXT` | Nível ou número da prateleira |
| `loc_simplificada` | `TEXT NOT NULL` | Texto amigável para o cliente (ex.: `Setor Alimentar, Corredor A1`) |
| `stock_linear` | `INTEGER DEFAULT 0` | Unidades expostas na loja |
| `stock_armazem` | `INTEGER DEFAULT 0` | Unidades disponíveis em armazém |
| `preco_pvp` | `REAL` | Preço de venda ao público atualizado |
| `estado` | `TEXT NOT NULL` | `ativo`, `sem_stock` ou `nao_trabalhado` |
| `atualizado_em` | `DATETIME` | Data/hora da última sincronização CSV/Excel |

#### Tabela `logs_pesquisa`
| Campo | Tipo | Descrição |
| :--- | :--- | :--- |
| `id_log` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Identificador sequencial do registo |
| `data_hora` | `DATETIME DEFAULT CURRENT_TIMESTAMP` | Momento da consulta |
| `perfil` | `TEXT NOT NULL` | `cliente` ou `colaborador` |
| `termo_pesquisado` | `TEXT NOT NULL` | Texto escrito ou código lido |
| `origem` | `TEXT NOT NULL` | `texto` ou `codigo_barras` |
| `setor_identificado` | `TEXT` | Setor associado à pesquisa (quando aplicável) |
| `resultado` | `TEXT NOT NULL` | `encontrado`, `nao_encontrado`, `sem_stock` ou `duvida_preco` |
| `id_artigo_encontrado` | `TEXT` | Referência ao artigo encontrado (opcional) |

### 3.2 Layout da Planta Baixa e Destaque Dinâmico
A planta oficial da loja encontra-se dividida nas seguintes zonas e corredores:
* **Garrafeira (4 corredores):** `G1`, `G2`, `G3`, `G4`
* **Setor Alimentar (6 corredores):** `A1`, `A2`, `A3`, `A4`, `A5`, `A6`
* **Setor Não Alimentar (6 corredores):** `NA1`, `NA2`, `NA3`, `NA4`, `NA5`, `NA6`
* **Charcutaria (3 corredores):** `CH1`, `CH2`, `CH3`
* **Congelados (2 corredores/zonas):** `C1`, `C2`
* **Espaço Aberto Frescos:** `Padaria & Pastelaria`, `Frutaria & Legumes` e `Peixaria` (delimitados por blocos abertos)
* **Áreas de Apoio:** `Entrada`, `Saída`, `Caixas`, `Atendimento`, `Receção de Encomendas / Cargas` e `Armazém Principal`

**Funcionamento do Destaque Dinâmico (`setores_mapa.json`):**
* Cada código de setor ou corredor (`G1`–`G4`, `A1`–`A6`, `NA1`–`NA6`, `CH1`–`CH3`, `C1`–`C2`, `Padaria`, `Frutaria`, `Peixaria`) possui coordenadas percentuais (`x`, `y`, `width`, `height`) e cor identificativa mapeadas sobre a imagem base da planta.
* Sempre que um produto é localizado, o modal **"Ver Planta da Loja"** desenha automaticamente um marcador pulsante sobre o corredor exato na planta.

---

## 4. Inteligência Operacional e Analytics (Logs)

Todos os pedidos realizados no modo Cliente alimentam automaticamente métricas úteis para a equipa de loja (acessíveis no modo Colaborador):
1. **Sugestões de Compra / Sortido:** Ranking de termos com resultado `nao_encontrado` (ex.: marcas de vinho ou artigos frequentemente pedidos que a loja ainda não trabalha).
2. **Atenção de Reposição e Apoio em Sala:** Ranking de setores e corredores com maior volume de pesquisas ou ocorrências de `sem_stock`.
3. **Auditoria de Preços / Etiquetagem:** Listagem de artigos que geraram `duvida_preco` por parte dos clientes.
4. **Exportação:** Endpoint e botão para descarregar o histórico de `logs_pesquisa` em formato **CSV/Excel**.

---

## 5. Estrutura de Diretórios do Projeto

```text
rui-assistente-loja/
├── backend/
│   ├── main.py                 # Aplicação FastAPI, rotas de chat, EAN, planta, auth e logs
│   ├── database.py             # Gestão SQLite, queries exatas/aproximadas e gravação de logs
│   ├── rag_store.py            # Criação e consulta do índice vetorial FAISS
│   ├── llm_client.py           # Cliente Ollama local e templates de System Prompt por perfil
│   └── schemas.py              # Modelos Pydantic de entrada e saída da API
├── data/
│   ├── loja_rui.db             # Base de dados SQLite (gerada automaticamente)
│   ├── artigos.csv             # Ficheiro fonte de artigos, localizações, stocks e preços
│   ├── setores_mapa.json       # Coordenadas dos corredores/setores sobre a planta da loja
│   └── docs_loja/
│       ├── guia_planta.md      # Descrição espacial dos setores, corredores e referências
│       └── procedimentos.md    # Regras de atendimento, reposição e validação de preços
├── frontend/
│   ├── index.html              # Interface única responsiva (Mobile QR Code + Desktop)
│   └── static/
│       ├── style.css           # Estilos limpos (branco, azul e verde, balões de chat)
│       ├── app.js              # Lógica de chat, troca de perfil, leitor EAN e modal da planta
│       └── planta_loja.png     # Imagem oficial da planta baixa da loja
├── scripts/
│   └── importar_catalogo.py    # Script CLI para importar/atualizar artigos.csv no SQLite
└── requirements.txt            # Dependências Python (fastapi, uvicorn, rapidfuzz, faiss-cpu, etc.)
```

---

## 6. Plano de Execução (Fases de Desenvolvimento)

1. **Etapa 1 — Configuração Base e Dados:**
   * Criar a estrutura de pastas, o ficheiro `requirements.txt`, o `setores_mapa.json` alinhado com a imagem da planta e um `artigos.csv` inicial com produtos reais distribuídos pelos setores (`G1`–`G4`, `A1`–`A6`, `NA1`–`NA6`, `CH1`–`CH3`, `C1`–`C2` e `Frescos`).
2. **Etapa 2 — Base de Dados SQLite e Importador:**
   * Implementar `database.py` e `scripts/importar_catalogo.py` para criar as tabelas `artigos` e `logs_pesquisa` e carregar os dados do CSV.
3. **Etapa 3 — Motor RAG (FAISS) + Cliente Ollama:**
   * Implementar `rag_store.py` para indexar `guia_planta.md` e `procedimentos.md`, e `llm_client.py` com os prompts separados para **Cliente** e **Colaborador**.
4. **Etapa 4 — API FastAPI:**
   * Expor os endpoints `/api/chat`, `/api/barcode/{codigo}`, `/api/auth/colaborador`, `/api/planta` e `/api/logs/exportar`.
5. **Etapa 5 — Interface Web Mobile & Desktop:**
   * Desenvolver `index.html`, `style.css` e `app.js` com suporte a leitura de código de barras via câmara, modal interativo da planta da loja, botão *"Confirmar com Responsável"* e painel de logs para colaboradores.