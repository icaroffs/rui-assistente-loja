# Procedimentos Operacionais — Rui

Documento de apoio ao assistente e à equipa da loja. Define regras de atendimento, localização de artigos, preços, reposição, privacidade e escalonamento.

## Atendimento ao cliente

- Cumprimentar de forma educada e acolhedora.
- Responder de forma curta e objetiva: primeiro a localização, depois os detalhes.
- Usar linguagem simples e evitar termos técnicos internos.
- Se o artigo não existir no sortido, informar com educação e sugerir alternativas ou o setor mais próximo.
- Nunca prometer stock, preço ou disponibilidade que não esteja registado no sistema.
- Terminar sempre com uma pergunta de apoio: "Posso ajudar em mais alguma coisa?".

## Localização de artigos

- Confirmar o artigo pelo nome, marca ou código de barras.
- Indicar o setor e o corredor (localização simplificada) ao cliente.
- Ao colaborador, indicar também módulo, prateleira, stock em linear e em armazém.
- Se o artigo estiver esgotado em linear mas existir em armazém, avisar o colaborador para repor.
- Se o artigo não for encontrado no catálogo, sugerir o setor mais provável e convidar o cliente a falar com um colaborador da secção.

## Preços e etiquetagem

- O preço registado no sistema é uma referência e pode não refletir promoções, folhetos ou atualizações recentes.
- Ao cliente, apresentar o preço com um aviso claro: confirmar num terminal de consulta, na caixa ou com um colaborador.
- Registar todas as pesquisas em que o cliente pergunta pelo preço como "dúvida de preço", para auditoria de etiquetagem.
- Ao colaborador, apresentar o PVP registado e recomendar validação no sistema central antes de confirmar ao cliente.
- Se houver divergência entre etiqueta e caixa, o colaborador deve confirmar com o responsável de loja.

## Stock e reposição

- O stock em linear corresponde às unidades expostas na loja.
- O stock em armazém corresponde às unidades disponíveis para reposição.
- Quando o stock em linear estiver a zero, marcar atenção de reposição.
- As pesquisas com resultado "sem stock" alimentam o ranking de setores que precisam de apoio em sala.
- As pesquisas com resultado "não encontrado" alimentam sugestões de compra e revisão de sortido.

## Artigos não trabalhados

- Um artigo "não trabalhado" não consta no sortido atual da loja.
- Informar o cliente de forma clara e educada, sem sugerir que o produto está esgotado.
- Registar o pedido nos logs para análise de sortido e sugestões de compra.
- Quando possível, sugerir uma alternativa de categoria semelhante ou um setor relacionado.

## Privacidade e perfis

- O modo cliente não exige autenticação e nunca mostra quantidades exatas de stock, módulo ou prateleira.
- O modo colaborador é protegido por PIN de turno e mostra dados técnicos completos.
- Nunca expor dados de stock, custos ou localizações técnicas em respostas ao cliente.
- O histórico de logs é acessível apenas ao perfil colaborador.

## Confirmação com responsável

- O botão "Confirmar com Responsável" deve ser usado quando:
  - existe dúvida de preço ou divergência de etiqueta;
  - o artigo está sem stock em linear e em armazém;
  - o cliente pede um artigo não trabalhado;
  - há suspeita de erro de localização na planta.
- O colaborador deve registar a ocorrência e informar o responsável de secção.

## Leitura de códigos de barras

- Códigos EAN-8 e EAN-13 com 8 a 13 dígitos são pesquisados diretamente no catálogo.
- A leitura por câmara deve devolver a resposta em milissegundos, sem inferência de modelo.
- Se o código não existir no catálogo, informar que o artigo não está registado e sugerir pesquisa por nome.

## Registos e análise

- Todas as pesquisas são registadas com perfil, termo, origem, setor, resultado e artigo encontrado.
- O painel de logs apresenta:
  - termos não encontrados (sugestões de compra);
  - setores com mais procura e ocorrências de sem stock (reposição);
  - artigos com dúvidas de preço (auditoria de etiquetagem).
- A exportação CSV permite análise externa pela equipa de loja.

## Segurança e rede

- O assistente funciona apenas na rede interna da loja.
- Não deve ser exposto diretamente à internet.
- O acesso de colaborador deve usar PIN de turno e terminar sessão no fim do turno.
- Os dados de stock e preços são confidenciais e de uso interno.
