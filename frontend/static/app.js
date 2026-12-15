(() => {
  "use strict";

  /* ------------------------------------------------------------------ */
  /* Estado                                                              */
  /* ------------------------------------------------------------------ */
  const estado = {
    perfil: "cliente",
    token: localStorage.getItem("rui_token") || null,
    planta: null,
    mapaConstruido: false,
    ultimoArtigo: null,
    aEnviar: false,
    stream: null,
    detector: null,
    zxingReader: null,
    zxingControls: null,
    zxingScanning: false,
    scanTimer: null,
    scanFechado: true,
    toastTimer: null,
    conteudoInicial: "",
    pesquisasRecentes: [],
  };
  const MAX_PESQUISAS_RECENTES = 6;
  const CHAVE_PESQUISAS = "rui_pesquisas_recentes";
  const el = {
    chat: document.getElementById("chat"),
    boasVindas: document.getElementById("boas-vindas"),
    chips: document.getElementById("chips"),
    pesquisasRecentes: document.getElementById("chips-recentes"),
    entrada: document.getElementById("entrada"),
    enviar: document.getElementById("btn-enviar"),
    scan: document.getElementById("btn-scan"),
    planta: document.getElementById("btn-planta"),
    perfil: document.getElementById("btn-perfil"),
    logs: document.getElementById("btn-logs"),
    status: document.getElementById("status"),
    pin: document.getElementById("pin"),
    pinErro: document.getElementById("pin-erro"),
    entrar: document.getElementById("btn-entrar"),
    mapaImg: document.getElementById("mapa-img"),
    mapaOverlay: document.getElementById("mapa-overlay"),
    mapaInfo: document.getElementById("mapa-info"),
    legenda: document.getElementById("legenda"),
    logsConteudo: document.getElementById("logs-conteudo"),
    exportar: document.getElementById("btn-exportar"),
    video: document.getElementById("video-scan"),
    scanEstado: document.getElementById("scan-estado"),
    scanManual: document.getElementById("scan-manual"),
    scanManualBtn: document.getElementById("btn-scan-manual"),
    toast: document.getElementById("toast"),
  };

  const NOMES_GRUPO = {
    garrafeira: "Garrafeira",
    alimentar: "Alimentar",
    nao_alimentar: "Não alimentar",
    charcutaria: "Charcutaria",
    congelados: "Congelados",
    frescos: "Frescos",
    apoio: "Áreas de apoio",
  };

  /* ------------------------------------------------------------------ */
  /* Utilitários                                                         */
  /* ------------------------------------------------------------------ */
  const api = async (caminho, { metodo = "GET", corpo = null, token = null, bruto = false } = {}) => {
    const cabecalhos = {};
    if (corpo) cabecalhos["Content-Type"] = "application/json";
    const usarToken = token || estado.token;
    if (usarToken) cabecalhos["X-Rui-Token"] = usarToken;

    const resposta = await fetch(caminho, {
      method: metodo,
      headers: cabecalhos,
      body: corpo ? JSON.stringify(corpo) : undefined,
    });

    if (!resposta.ok) {
      let detalhe = `Erro ${resposta.status}`;
      try {
        const dados = await resposta.json();
        detalhe = dados.detail || detalhe;
      } catch (_) {
        /* resposta sem JSON */
      }
      const erro = new Error(detalhe);
      erro.status = resposta.status;
      throw erro;
    }

    return bruto ? resposta : resposta.json();
  };

  const fmtPreco = (valor) => {
    if (valor === null || valor === undefined) return "—";
    return Number(valor).toLocaleString("pt-PT", {
      style: "currency",
      currency: "EUR",
    });
  };

  const fmtData = (texto) => {
    if (!texto) return "—";
    const data = new Date(String(texto).replace(" ", "T"));
    if (Number.isNaN(data.getTime())) return texto;
    return data.toLocaleString("pt-PT", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const rotuloEstado = (estadoArtigo) => {
    if (estadoArtigo === "sem_stock") return "Sem stock";
    if (estadoArtigo === "nao_trabalhado") return "Não trabalhado";
    return "Disponível";
  };

  const mostrarToast = (mensagem) => {
    el.toast.textContent = mensagem;
    el.toast.classList.add("visivel");
    clearTimeout(estado.toastTimer);
    estado.toastTimer = setTimeout(() => el.toast.classList.remove("visivel"), 3200);
  };

  const rolarParaFim = () => {
    el.chat.scrollTop = el.chat.scrollHeight;
  };

  /* ------------------------------------------------------------------ */
  /* Histórico de pesquisas (cliente)                                   */
  /* ------------------------------------------------------------------ */
  const carregarPesquisasRecentes = () => {
    try {
      const guardado = localStorage.getItem(CHAVE_PESQUISAS);
      if (guardado) {
        estado.pesquisasRecentes = JSON.parse(guardado);
      }
    } catch (_) {
      estado.pesquisasRecentes = [];
    }
  };

  const guardarPesquisasRecentes = () => {
    try {
      localStorage.setItem(
        CHAVE_PESQUISAS,
        JSON.stringify(estado.pesquisasRecentes.slice(0, MAX_PESQUISAS_RECENTES))
      );
    } catch (_) {
      /* localStorage indisponível — ignora silenciosamente */
    }
  };

  const adicionarPesquisaRecente = (texto) => {
    const termo = (texto || "").trim();
    if (!termo) return;
    estado.pesquisasRecentes = estado.pesquisasRecentes.filter(
      (t) => t.toLowerCase() !== termo.toLowerCase()
    );
    estado.pesquisasRecentes.unshift(termo);
    guardarPesquisasRecentes();
  };

  const limparPesquisasRecentes = () => {
    estado.pesquisasRecentes = [];
    guardarPesquisasRecentes();
    renderizarPesquisasRecentes();
    mostrarToast("Histórico de pesquisas limpo.");
  };

  const renderizarPesquisasRecentes = () => {
    if (!el.pesquisasRecentes) return;
    el.pesquisasRecentes.innerHTML = "";
    if (!estado.pesquisasRecentes.length) return;

    const label = criar("div", "chips-label", "Pesquisas recentes");
    const btnLimpar = criar("button", "link-btn", "Limpar");
    btnLimpar.type = "button";
    btnLimpar.addEventListener("click", limparPesquisasRecentes);
    label.appendChild(btnLimpar);
    el.pesquisasRecentes.appendChild(label);

    estado.pesquisasRecentes.forEach((termo) => {
      const botao = criar("button", null, termo);
      botao.type = "button";
      botao.addEventListener("click", () => enviar(termo));
      el.pesquisasRecentes.appendChild(botao);
    });
  };

  const criar = (tag, classe, texto) => {
    const elemento = document.createElement(tag);
    if (classe) elemento.className = classe;
    if (texto !== undefined && texto !== null) elemento.textContent = texto;
    return elemento;
  };

  const formatarNegrito = (texto) => {
    return texto.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
  };

  const criarAvatar = () => {
    const avatar = criar("div", "avatar");
    const img = document.createElement("img");
    img.src = "/static/rui-avatar.png";
    img.alt = "Rui";
    img.width = 36;
    img.height = 36;
    avatar.appendChild(img);
    return avatar;
  };

  const esconderBoasVindas = () => {
    const boasVindas = document.getElementById("boas-vindas");
    if (boasVindas) boasVindas.remove();
  };

  const reiniciarConversa = () => {
    el.chat.innerHTML = estado.conteudoInicial;
    estado.ultimoArtigo = null;
    rolarParaFim();
  };

  /* ------------------------------------------------------------------ */
  /* Mensagens                                                           */
  /* ------------------------------------------------------------------ */
  const adicionarMensagem = (autor, texto) => {
    const linha = criar("div", `msg ${autor === "user" ? "user" : "bot"}`);
    if (autor !== "user") {
      linha.appendChild(criarAvatar());
    }
    linha.appendChild(criar("div", "bubble", texto));
    el.chat.appendChild(linha);
    rolarParaFim();
    return linha;
  };

  const adicionarIndicador = () => {
    const linha = criar("div", "msg bot typing");
    linha.appendChild(criarAvatar());
    const bolha = criar("div", "bubble");
    bolha.appendChild(criar("i"));
    bolha.appendChild(criar("i"));
    bolha.appendChild(criar("i"));
    linha.appendChild(bolha);
    el.chat.appendChild(linha);
    rolarParaFim();
    return linha;
  };

  const nomeDaZona = (codigo) => {
    if (!estado.planta) return codigo;
    const zona = estado.planta.zonas.find((z) => z.codigo === codigo);
    return zona ? zona.nome : codigo;
  };

  const corDaZona = (codigo) => {
    if (!estado.planta) return "#1565c0";
    const zona = estado.planta.zonas.find((z) => z.codigo === codigo);
    return zona ? zona.cor : "#1565c0";
  };

  const criarCartaoArtigo = (artigo, zonas) => {
    const cartao = criar("div", "artigo-card");
    const topo = criar("div", "topo");
    const identidade = criar("div");
    identidade.appendChild(criar("h3", null, artigo.nome));
    if (artigo.marca) identidade.appendChild(criar("div", "marca", artigo.marca));
    topo.appendChild(identidade);
    topo.appendChild(criar("span", `badge ${artigo.estado || "ativo"}`, rotuloEstado(artigo.estado)));
    cartao.appendChild(topo);

    if (estado.perfil === "cliente") {
      const local = criar("div", "local");
      local.innerHTML =
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7Zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5Z"/></svg>';
      local.appendChild(criar("span", null, artigo.loc_simplificada || `${artigo.setor}`));
      cartao.appendChild(local);

      if (artigo.preco_pvp !== null && artigo.preco_pvp !== undefined) {
        const preco = criar("div", "preco", fmtPreco(artigo.preco_pvp));
        preco.appendChild(
          criar("small", null, "Preço de referência — confirme na caixa, num terminal ou com um colaborador.")
        );
        cartao.appendChild(preco);
      }

      if (artigo.estado === "sem_stock") {
        cartao.appendChild(
          criar("div", "nota", "Sem unidades disponíveis neste momento. Pode confirmar a reposição com a equipa da secção.")
        );
      } else if (artigo.estado === "nao_trabalhado") {
        cartao.appendChild(
          criar("div", "nota", "Este artigo não consta no sortido atual da loja.")
        );
      }
    } else {
      const dados = criar("dl", "dados");
      const pares = [
        ["ID interno", artigo.id_artigo || "—"],
        ["Código de barras", artigo.codigo_barras || "—"],
        ["Setor", artigo.setor || "—"],
        ["Corredor / Rua", artigo.corredor_rua || "—"],
        ["Módulo", artigo.modulo || "—"],
        ["Prateleira", artigo.prateleira || "—"],
        ["PVP", fmtPreco(artigo.preco_pvp)],
        ["Estado", rotuloEstado(artigo.estado)],
        ["Atualizado", fmtData(artigo.atualizado_em)],
      ];
      pares.forEach(([rotulo, valor]) => {
        const bloco = criar("div");
        bloco.appendChild(criar("dt", null, rotulo));
        bloco.appendChild(criar("dd", null, valor));
        dados.appendChild(bloco);
      });
      cartao.appendChild(dados);

      const stock = criar("div", "stock");
      const linear = criar("span", artigo.stock_linear ? "" : "alerta");
      linear.textContent = `Linear: ${artigo.stock_linear ?? 0} un`;
      const armazem = criar("span", artigo.stock_armazem ? "" : "alerta");
      armazem.textContent = `Armazém: ${artigo.stock_armazem ?? 0} un`;
      stock.appendChild(linear);
      stock.appendChild(armazem);
      cartao.appendChild(stock);
    }

    const acoes = criar("div", "card-acoes");
    if (estado.perfil === "colaborador") {
      const confirmar = criar("button", "confirmar", "Confirmar com Responsável");
      confirmar.type = "button";
      confirmar.addEventListener("click", () => {
        mostrarToast(
          `Pedido de confirmação registado para o responsável de secção (${artigo.nome}).`
        );
      });
      acoes.appendChild(confirmar);
    }

    if (zonas && zonas.length) {
      const verPlanta = criar("button", null, "Ver na planta");
      verPlanta.type = "button";
      verPlanta.addEventListener("click", () => abrirPlanta(zonas));
      acoes.appendChild(verPlanta);
    }

    if (acoes.childElementCount) cartao.appendChild(acoes);
    return cartao;
  };

  const renderizarResposta = (dados) => {
    const linha = criar("div", "msg bot");
    linha.appendChild(criarAvatar());

    const conteudo = criar("div", "conteudo-bot");
    const bubble = criar("div", "bubble");
    bubble.innerHTML = formatarNegrito(dados.resposta || "Sem resposta.");
    conteudo.appendChild(bubble);

    if (dados.artigo) {
      estado.ultimoArtigo = dados.artigo;
      conteudo.appendChild(criarCartaoArtigo(dados.artigo, dados.zonas));
    }

    if (dados.zonas && dados.zonas.length) {
      const acoes = criar("div", "acoes");
      dados.zonas.forEach((codigo) => {
        const botao = criar("button", "link-btn zona");
        botao.type = "button";
        const ponto = criar("span", "ponto");
        ponto.style.background = corDaZona(codigo);
        botao.appendChild(ponto);
        botao.appendChild(criar("span", null, nomeDaZona(codigo)));
        botao.addEventListener("click", () => abrirPlanta([codigo]));
        acoes.appendChild(botao);
      });
      conteudo.appendChild(acoes);
    }

    if (dados.categorias && dados.categorias.length) {
      const categoriasAcoes = criar("div", "acoes");
      const label = criar("div", "chips-label", "Também encontra neste corredor:");
      categoriasAcoes.appendChild(label);
      const zonaContexto = dados.zonas && dados.zonas.length ? dados.zonas[0] : null;
      dados.categorias.forEach((categoria) => {
        const botao = criar("button", "link-btn categoria", categoria);
        botao.type = "button";
        botao.addEventListener("click", () =>
          enviar(zonaContexto ? `${categoria} em ${zonaContexto}` : categoria)
        );
        categoriasAcoes.appendChild(botao);
      });
      conteudo.appendChild(categoriasAcoes);
    }

    if (dados.alternativas && dados.alternativas.length) {
      const sugestoes = criar("div", "acoes");
      dados.alternativas.forEach((alternativa) => {
        const botao = criar("button", "link-btn", `Experimentar: ${alternativa.nome}`);
        botao.type = "button";
        botao.addEventListener("click", () => enviar(alternativa.nome));
        sugestoes.appendChild(botao);
      });
      conteudo.appendChild(sugestoes);
    }

    if (estado.perfil === "colaborador" && dados.fontes && dados.fontes.length) {
      const fonte = dados.fontes[0];
      conteudo.appendChild(
        criar("div", "fontes", `Fonte: ${fonte.fonte} · ${fonte.titulo}${dados.usa_llm ? " · resposta Ollama" : ""}`)
      );
    }

    linha.appendChild(conteudo);
    el.chat.appendChild(linha);
    rolarParaFim();
  };

  const tratarSessaoExpirada = () => {
    estado.token = null;
    estado.perfil = "cliente";
    localStorage.removeItem("rui_token");
    atualizarPerfilUI();
    reiniciarConversa();
    mostrarToast("Sessão de colaborador expirada. Introduza o PIN novamente.");
  };

  const enviar = async (texto) => {
    const mensagem = (texto || "").trim();

    if (estado.aEnviar) return;
    if (!mensagem) {
      mostrarToast("Escreva o produto, a marca ou o código antes de enviar.");
      el.entrada.focus();
      return;
    }

    estado.aEnviar = true;
    el.entrada.disabled = true;
    el.enviar.disabled = true;
    el.enviar.setAttribute("aria-busy", "true");

    esconderBoasVindas();
    fecharModal("modal-planta");
    adicionarMensagem("user", mensagem);
    el.entrada.value = "";
    const indicador = adicionarIndicador();

    try {
      const dados = await api("/api/chat", {
        metodo: "POST",
        corpo: { mensagem, perfil: estado.perfil, token: estado.token },
      });
      indicador.remove();
      renderizarResposta(dados);
      if (estado.perfil === "cliente") {
        adicionarPesquisaRecente(mensagem);
        renderizarPesquisasRecentes();
      }
    } catch (erro) {
      indicador.remove();
      if (erro.status === 403) {
        tratarSessaoExpirada();
        adicionarMensagem("bot", "A sessão de colaborador expirou. Introduza novamente o PIN para continuar.");
      } else {
        adicionarMensagem(
          "bot",
          "Não consegui contactar o servidor da loja. Verifique se a aplicação está a correr na rede local e tente novamente."
        );
      }
    } finally {
      estado.aEnviar = false;
      el.entrada.disabled = false;
      el.enviar.disabled = false;
      el.enviar.removeAttribute("aria-busy");
      el.entrada.focus();
      rolarParaFim();
    }
  };

  /* ------------------------------------------------------------------ */
  /* Perfis e autenticação                                               */
  /* ------------------------------------------------------------------ */
  const atualizarPerfilUI = () => {
    const colaborador = estado.perfil === "colaborador";
    el.perfil.classList.toggle("perfil-cliente", !colaborador);
    el.perfil.classList.toggle("perfil-colaborador", colaborador);
    el.perfil.querySelector("span").textContent = colaborador ? "Colaborador" : "Cliente";
    el.logs.classList.toggle("hidden", !colaborador);
    el.pesquisasRecentes.closest(".pesquisas-recentes").classList.toggle("hidden", colaborador);
    el.entrada.placeholder = colaborador
      ? "Artigo, marca, EAN ou código interno…"
      : "Escreva o produto, a marca ou o código…";
  };

  const abrirPin = () => {
    el.pin.value = "";
    el.pinErro.textContent = "";
    abrirModal("modal-pin");
    setTimeout(() => el.pin.focus(), 60);
  };

  const entrarColaborador = async () => {
    const pin = el.pin.value.trim();
    if (!pin) {
      el.pinErro.textContent = "Introduza o PIN de turno.";
      return;
    }

    el.entrar.disabled = true;
    el.pinErro.textContent = "";
    try {
      const dados = await api("/api/auth/colaborador", {
        metodo: "POST",
        corpo: { pin },
      });
      estado.token = dados.token;
      estado.perfil = "colaborador";
      localStorage.setItem("rui_token", dados.token);
      atualizarPerfilUI();
      reiniciarConversa();
      fecharModal("modal-pin");
      mostrarToast("Sessão de colaborador iniciada.");
    } catch (erro) {
      el.pinErro.textContent = erro.message || "PIN inválido.";
      el.pin.select();
    } finally {
      el.entrar.disabled = false;
    }
  };

  const alternarPerfil = () => {
    if (estado.perfil === "cliente") {
      abrirPin();
      return;
    }
    if (window.confirm("Terminar a sessão de colaborador?")) {
      estado.token = null;
      estado.perfil = "cliente";
      localStorage.removeItem("rui_token");
      atualizarPerfilUI();
      reiniciarConversa();
      mostrarToast("Sessão de colaborador terminada.");
    }
  };

  /* ------------------------------------------------------------------ */
  /* Modais                                                              */
  /* ------------------------------------------------------------------ */
  const abrirModal = (id) => {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.add("aberto");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
  };

  const fecharModal = (id) => {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.remove("aberto");
    modal.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
    if (id === "modal-scan") pararScanner();
  };

  const fecharModais = () => {
    document.querySelectorAll(".modal.aberto").forEach((modal) => {
      fecharModal(modal.id);
    });
  };

  /* ------------------------------------------------------------------ */
  /* Planta                                                              */
  /* ------------------------------------------------------------------ */
  const construirMapa = () => {
    if (!estado.planta) return;
    el.mapaImg.src = estado.planta.imagem_url;
    el.mapaImg.alt = "Planta da loja com " + estado.planta.zonas.length + " zonas";

    el.mapaOverlay.innerHTML = "";
    estado.planta.zonas.forEach((zona) => {
      const div = criar("div", "zona");
      div.style.left = `${zona.x}%`;
      div.style.top = `${zona.y}%`;
      div.style.width = `${zona.width}%`;
      div.style.height = `${zona.height}%`;
      div.style.setProperty("--cor", zona.cor);
      div.title = zona.nome;
      div.addEventListener("click", () => {
        destacarZonas([zona.codigo]);
        el.mapaInfo.textContent = `${zona.nome} — ${zona.referencia || ""}`;
      });
      el.mapaOverlay.appendChild(div);
    });

    el.legenda.innerHTML = "";
    Object.entries(estado.planta.legenda || {}).forEach(([grupo, cor]) => {
      const item = criar("span");
      const marca = criar("i");
      marca.style.background = cor;
      item.appendChild(marca);
      item.appendChild(criar("span", null, NOMES_GRUPO[grupo] || grupo));
      el.legenda.appendChild(item);
    });

    estado.mapaConstruido = true;
  };

  const destacarZonas = (codigos = []) => {
    el.mapaOverlay.querySelectorAll(".zona").forEach((div) => {
      div.classList.remove("ativa");
      div.style.background = "";
      div.querySelectorAll(".pulso").forEach((p) => p.remove());
    });

    const zonas = codigos
      .map((codigo) => estado.planta && estado.planta.zonas.find((z) => z.codigo === codigo))
      .filter(Boolean);

    zonas.forEach((zona) => {
      const div = Array.from(el.mapaOverlay.children).find((child) => child.title === zona.nome);
      if (!div) return;
      div.classList.add("ativa");
      div.style.background = `${zona.cor}26`;
      const pulso = criar("span", "pulso");
      pulso.style.setProperty("--cor", zona.cor);
      div.appendChild(pulso);
    });

    if (zonas.length === 1) {
      el.mapaInfo.textContent = `${zonas[0].nome} — ${zonas[0].referencia || ""}`;
    } else if (zonas.length > 1) {
      el.mapaInfo.textContent = "Zonas destacadas: " + zonas.map((z) => z.nome).join(" · ");
    }
  };

  const carregarPlanta = async () => {
    if (estado.planta && estado.mapaConstruido) return true;
    try {
      estado.planta = await api("/api/planta");
      construirMapa();
      return true;
    } catch {
      return false;
    }
  };

  const abrirPlanta = async (zonas = []) => {
    abrirModal("modal-planta");

    if (!estado.planta || !estado.mapaConstruido) {
      el.mapaInfo.textContent = "A carregar a planta…";
      const carregou = await carregarPlanta();
      if (!carregou) {
        el.mapaInfo.textContent = "Não foi possível carregar a planta da loja.";
        return;
      }
    }

    destacarZonas(zonas);
    if (!zonas.length) {
      el.mapaInfo.textContent =
        "Selecione uma zona ou pesquise um produto para ver o destaque na planta.";
    }
  };

  /* ------------------------------------------------------------------ */
  /* Logs                                                                */
  /* ------------------------------------------------------------------ */
  const painelLogs = (titulo, itens, criarTexto) => {
    const painel = criar("div", "logs-painel");
    painel.appendChild(criar("h3", null, titulo));
    const lista = criar("ul");
    if (!itens || !itens.length) {
      lista.appendChild(criar("li", "vazio", "Sem registos ainda."));
    } else {
      itens.forEach((item) => {
        const li = criar("li");
        const [texto, valor] = criarTexto(item);
        li.appendChild(criar("span", null, texto));
        li.appendChild(criar("strong", null, valor));
        lista.appendChild(li);
      });
    }
    painel.appendChild(lista);
    return painel;
  };

  const renderizarLogs = (dados) => {
    el.logsConteudo.innerHTML = "";

    const resumo = criar("div", "logs-resumo");
    resumo.appendChild(criar("span", null, `${dados.total} pesquisas`));
    resumo.appendChild(criar("span", null, `${dados.por_perfil.cliente || 0} clientes`));
    resumo.appendChild(criar("span", null, `${dados.por_perfil.colaborador || 0} colaboradores`));
    el.logsConteudo.appendChild(resumo);

    const grelha = criar("div", "logs-grelha");
    grelha.appendChild(
      painelLogs("Termos não encontrados", dados.nao_encontrados, (item) => [
        item.termo,
        `${item.total}×`,
      ])
    );
    grelha.appendChild(
      painelLogs("Setores mais procurados", dados.setores, (item) => [item.setor, `${item.total}×`])
    );
    grelha.appendChild(
      painelLogs("Atenção de reposição", dados.sem_stock, (item) => [item.setor, `${item.total}×`])
    );
    grelha.appendChild(
      painelLogs("Dúvidas de preço", dados.duvidas_preco, (item) => [
        item.nome || item.id_artigo || "—",
        `${item.total}×`,
      ])
    );
    el.logsConteudo.appendChild(grelha);

    const wrap = criar("div", "tabela-wrap");
    const tabela = criar("table", "logs-tabela");
    const cabecalho = criar("thead");
    const linhaCabecalho = criar("tr");
    ["Data", "Perfil", "Termo", "Resultado", "Setor"].forEach((titulo) => {
      linhaCabecalho.appendChild(criar("th", null, titulo));
    });
    cabecalho.appendChild(linhaCabecalho);
    tabela.appendChild(cabecalho);

    const corpo = criar("tbody");
    (dados.ultimos || []).forEach((registo) => {
      const linha = criar("tr");
      [
        fmtData(registo.data_hora),
        registo.perfil,
        registo.termo_pesquisado,
        registo.resultado,
        registo.setor_identificado || "—",
      ].forEach((valor) => {
        linha.appendChild(criar("td", null, valor));
      });
      corpo.appendChild(linha);
    });
    tabela.appendChild(corpo);
    wrap.appendChild(tabela);
    el.logsConteudo.appendChild(wrap);
  };

  const abrirLogs = async () => {
    if (estado.perfil !== "colaborador") return;
    abrirModal("modal-logs");
    el.logsConteudo.innerHTML = "";
    el.logsConteudo.appendChild(criar("p", "modal-sub", "A carregar logs…"));

    try {
      const dados = await api("/api/logs/resumo");
      renderizarLogs(dados);
    } catch (erro) {
      if (erro.status === 403) {
        tratarSessaoExpirada();
        fecharModal("modal-logs");
      } else {
        el.logsConteudo.innerHTML = "";
        el.logsConteudo.appendChild(
          criar("p", "modal-sub", "Não foi possível carregar os logs. Tente novamente.")
        );
      }
    }
  };

  const exportarLogs = async () => {
    if (estado.perfil !== "colaborador") return;
    try {
      const resposta = await api("/api/logs/exportar", { bruto: true });
      const blob = await resposta.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `logs_pesquisa_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      mostrarToast("Exportação de logs iniciada.");
    } catch (erro) {
      if (erro.status === 403) tratarSessaoExpirada();
      mostrarToast("Não foi possível exportar os logs.");
    }
  };

  /* ------------------------------------------------------------------ */
  /* Leitor de código de barras                                          */
  /* ------------------------------------------------------------------ */
  const pararScanner = () => {
    estado.scanFechado = true;
    estado.zxingScanning = false;
    clearTimeout(estado.scanTimer);
    estado.scanTimer = null;
    if (estado.zxingControls) {
      try {
        estado.zxingControls.stop();
      } catch (_) {
        /* ignora erros ao parar */
      }
      estado.zxingControls = null;
    }
    estado.zxingReader = null;
    estado.detector = null;
    if (estado.stream) {
      estado.stream.getTracks().forEach((track) => track.stop());
      estado.stream = null;
    }
    if (el.video) el.video.srcObject = null;
  };

  const detetarCodigo = async () => {
    if (estado.scanFechado || !estado.detector) return;
    try {
      const codigos = await estado.detector.detect(el.video);
      if (codigos && codigos.length && codigos[0].rawValue) {
        const codigo = codigos[0].rawValue;
        pararScanner();
        fecharModal("modal-scan");
        el.scanManual.value = "";
        enviar(codigo);
        return;
      }
    } catch (_) {
      /* ignora falhas de leitura e tenta novamente */
    }
    if (!estado.scanFechado && estado.detector) {
      estado.scanTimer = setTimeout(detetarCodigo, 350);
    }
  };

  const formatosSuportados = async () => {
    const pretendidos = ["ean_13", "ean_8", "code_128", "upc_a", "upc_e"];
    try {
      if (typeof window.BarcodeDetector.getSupportedFormats === "function") {
        const suportados = await window.BarcodeDetector.getSupportedFormats();
        return pretendidos.filter((formato) => suportados.includes(formato));
      }
    } catch (_) {
      /* sem lista de formatos: tenta os formatos por omissão */
    }
    return ["ean_13", "ean_8"];
  };

  const iniciarZXing = async (stream) => {
    estado.stream = stream;
    estado.scanFechado = false;
    estado.zxingScanning = true;

    const ZX = window.ZXingBrowser;
    // Preferir EAN/UPC para maior velocidade e precisão em códigos de barras.
    const formatos = [
      ZX.BarcodeFormat.EAN_13,
      ZX.BarcodeFormat.EAN_8,
      ZX.BarcodeFormat.UPC_A,
      ZX.BarcodeFormat.UPC_E,
      ZX.BarcodeFormat.CODE_128,
    ].filter((formato) => formato !== undefined);
    const reader = new ZX.BrowserMultiFormatReader(new Map(), {
      delayBetweenScanAttempts: 150,
      delayBetweenScanSuccess: 700,
      tryPlayVideoTimeout: 8000,
    });
    try {
      reader.possibleFormats = formatos;
    } catch (_) {
      /* se não suportar a restrição, usa todos os formatos */
    }
    estado.zxingReader = reader;

    const controls = await reader.decodeFromStream(stream, el.video, (resultado, _erro, ctrl) => {
      if (!estado.zxingScanning) return;
      if (resultado) {
        const codigo = resultado.getText();
        try {
          if (ctrl) ctrl.stop();
        } catch (_) {
          /* ignora */
        }
        pararScanner();
        fecharModal("modal-scan");
        el.scanManual.value = "";
        enviar(codigo);
      }
    });
    estado.zxingControls = controls;
    el.scanEstado.textContent = "Aponte a câmara ao código de barras.";
    console.log("[Rui Scanner] ZXing ativo. Câmara pronta.");
  };

  const abrirScanner = async () => {
    abrirModal("modal-scan");
    el.scanEstado.textContent = "A preparar a câmara…";
    el.scanManual.value = "";

    console.log("[Rui Scanner] A abrir scanner…");

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      el.scanEstado.textContent =
        "A câmara requer ligação segura (HTTPS ou localhost). Introduza o código abaixo.";
      console.log("[Rui Scanner] getUserMedia não disponível.");
      return;
    }

    const tentarCamara = async (facingMode) => {
      console.log(`[Rui Scanner] A pedir câmara: ${facingMode}`);
      return await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facingMode } },
        audio: false,
      });
    };

    try {
      let stream = null;
      let modoUsado = null;

      // Tenta primeiro a traseira; se não houver (ex.: portátil só com frontal),
      // tenta a frontal como fallback.
      try {
        stream = await tentarCamara("environment");
        modoUsado = "environment";
      } catch (erroTraseira) {
        console.log(
          "[Rui Scanner] Câmera traseira indisponível, a tentar frontal…",
          erroTraseira.name
        );
        try {
          stream = await tentarCamara("user");
          modoUsado = "user";
        } catch (erroFrontal) {
          console.log(
            "[Rui Scanner] Câmera frontal também indisponível.",
            erroFrontal.name
          );
          throw erroFrontal;
        }
      }

      // Usa BarcodeDetector se o navegador suportar formatos de código de
      // barras; caso contrário (ou se falhar), recorre ao ZXing local.
      let iniciado = false;
      if (typeof window.BarcodeDetector === "function") {
        try {
          const formatos = await formatosSuportados();
          if (formatos.length) {
            el.video.srcObject = stream;
            await el.video.play();
            estado.stream = stream;
            estado.detector = new window.BarcodeDetector({ formats: formatos });
            estado.scanFechado = false;
            el.scanEstado.textContent = "Aponte a câmara ao código de barras.";
            console.log(
              `[Rui Scanner] BarcodeDetector ativo (câmera ${modoUsado}).`
            );
            detetarCodigo();
            iniciado = true;
          }
        } catch (erroBD) {
          console.log("[Rui Scanner] BarcodeDetector falhou, a usar ZXing:", erroBD);
          estado.detector = null;
          estado.scanFechado = true;
        }
      }
      if (!iniciado && window.ZXingBrowser) {
        await iniciarZXing(stream);
        console.log(`[Rui Scanner] ZXing ativo (câmera ${modoUsado}).`);
        iniciado = true;
      }
      if (!iniciado) {
        pararScanner();
        el.scanEstado.textContent =
          "Leitura automática indisponível neste navegador. Introduza o código de barras abaixo.";
        console.log("[Rui Scanner] Nem BarcodeDetector nem ZXing disponíveis.");
      }
    } catch (erro) {
      pararScanner();
      let msg = "Não foi possível aceder à câmara. Introduza o código de barras abaixo.";
      if (erro.name === "NotAllowedError") {
        msg =
          "Permissão da câmara negada. Conceda acesso e tente novamente, ou introduza o código abaixo.";
      } else if (erro.name === "NotFoundError") {
        msg = "Nenhuma câmara encontrada. Introduza o código de barras abaixo.";
      } else if (erro.name === "NotSupportedError" || erro.name === "TypeError") {
        msg =
          "Este navegador não suporta leitura automática. Introduza o código abaixo.";
      }
      el.scanEstado.textContent = msg;
      console.log("[Rui Scanner] Erro ao aceder à câmara:", erro);
    }
  };

  const procurarCodigoManual = () => {
    const codigo = (el.scanManual.value || "").replace(/\s+/g, "").trim();
    if (!codigo) {
      mostrarToast("Introduza um código de barras.");
      return;
    }
    if (!/^\d{8,13}$/.test(codigo)) {
      mostrarToast("Código inválido: informe entre 8 e 13 dígitos.");
      el.scanManual.focus();
      return;
    }
    fecharModal("modal-scan");
    el.scanManual.value = "";
    enviar(codigo);
  };

  /* ------------------------------------------------------------------ */
  /* Arranque                                                            */
  /* ------------------------------------------------------------------ */
  const verificarSaude = async () => {
    try {
      const saude = await api("/api/health");
      el.status.classList.remove("off");
      el.status.classList.add("ok");
      const ollama = saude.ollama && saude.ollama.disponivel ? saude.ollama.modelo : "offline";
      el.status.title = `Servidor local ativo · ${saude.artigos} artigos · RAG ${saude.rag.backend} · Ollama ${ollama}`;
    } catch (_) {
      el.status.classList.remove("ok");
      el.status.classList.add("off");
      el.status.title = "Servidor local indisponível";
      mostrarToast("Servidor da loja indisponível. Verifique se a aplicação está a correr.");
    }
  };

  const verificarSessao = async () => {
    if (!estado.token) return;
    try {
      await api("/api/logs/resumo");
      estado.perfil = "colaborador";
    } catch (erro) {
      if (erro.status === 403) {
        estado.token = null;
        estado.perfil = "cliente";
        localStorage.removeItem("rui_token");
      }
    }
  };

  const ligarEventos = () => {
    el.enviar.addEventListener("click", () => enviar(el.entrada.value));
    el.entrada.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") {
        evento.preventDefault();
        enviar(el.entrada.value);
      }
    });

    el.chat.addEventListener("click", (evento) => {
      const botao = evento.target.closest("button[data-msg]");
      if (botao) enviar(botao.dataset.msg);
    });

    el.perfil.addEventListener("click", alternarPerfil);
    el.entrar.addEventListener("click", entrarColaborador);
    el.pin.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") entrarColaborador();
    });

    el.planta.addEventListener("click", () => abrirPlanta([]));
    el.logs.addEventListener("click", abrirLogs);
    el.exportar.addEventListener("click", exportarLogs);
    el.scan.addEventListener("click", abrirScanner);
    el.scanManualBtn.addEventListener("click", procurarCodigoManual);
    el.scanManual.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") procurarCodigoManual();
    });

    document.querySelectorAll("[data-fechar]").forEach((botao) => {
      botao.addEventListener("click", () => {
        const modal = botao.closest(".modal");
        if (modal) fecharModal(modal.id);
      });
    });

    document.querySelectorAll(".modal").forEach((modal) => {
      modal.addEventListener("click", (evento) => {
        if (evento.target === modal) fecharModal(modal.id);
      });
    });

    document.addEventListener("keydown", (evento) => {
      if (evento.key === "Escape") fecharModais();
      if (evento.key === "/" && !estado.aEnviar) {
        const alvo = evento.target;
        if (!(alvo instanceof HTMLInputElement || alvo instanceof HTMLTextAreaElement)) {
          evento.preventDefault();
          el.entrada.focus();
        }
      }
    });

    el.mapaImg.addEventListener("error", () => {
      el.mapaInfo.textContent = "Imagem da planta não encontrada em /static/planta_loja.svg.";
    });
  };

  const iniciar = async () => {
    estado.conteudoInicial = el.chat.innerHTML;
    ligarEventos();
    atualizarPerfilUI();
    await verificarSessao();
    atualizarPerfilUI();
    verificarSaude();
    carregarPlanta();
    if (estado.perfil === "cliente") {
      carregarPesquisasRecentes();
      renderizarPesquisasRecentes();
    }
  };

  document.addEventListener("DOMContentLoaded", iniciar);
})();
