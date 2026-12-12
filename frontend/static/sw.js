const NOME_CACHE = "rui-v1";
const ARQUIVOS_ESTATICOS = [
  "/",
  "/static/index.html",
  "/static/style.css",
  "/static/app.js",
  "/static/planta_loja.svg",
  "/icon-192.png",
  "/icon-512.png",
  "/static/rui-favicon.png",
  "/static/rui-avatar.png",
  "/static/rui-hero.png",
];

// Instalação: coloca os recursos essenciais em cache.
self.addEventListener("install", (evento) => {
  evento.waitUntil(
    caches.open(NOME_CACHE).then((cache) => cache.addAll(ARQUIVOS_ESTATICOS))
  );
  self.skipWaiting();
});

// Ativação: remove caches antigos.
self.addEventListener("activate", (evento) => {
  evento.waitUntil(
    caches.keys().then((nomes) => {
      return Promise.all(
        nomes.filter((nome) => nome !== NOME_CACHE).map((nome) => caches.delete(nome))
      );
    })
  );
  self.clients.claim();
});

// Estratégia: cache-first para assets estáticos, network-first para a API.
self.addEventListener("fetch", (evento) => {
  const url = new URL(evento.request.url);

  // API do backend: tenta rede primeiro, cai no cache se falhar.
  if (url.pathname.startsWith("/api/")) {
    evento.respondWith(
      fetch(evento.request).catch(() => caches.match(evento.request))
    );
    return;
  }

  // Assets estáticos: cache-first.
  evento.respondWith(
    caches.match(evento.request).then((respostaCache) => {
      if (respostaCache) return respostaCache;
      return fetch(evento.request).then((resposta) => {
        // Guarda na cache apenas respostas bem-sucedidas de mesma origem.
        if (resposta && resposta.status === 200 && url.origin === self.location.origin) {
          const copia = resposta.clone();
          caches.open(NOME_CACHE).then((cache) => cache.put(evento.request, copia));
        }
        return resposta;
      });
    })
  );
});
