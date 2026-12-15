const NOME_CACHE = "rui-v3";
const ARQUIVOS_ESTATICOS = [
  "/",
  "/static/index.html",
  "/static/style.css",
  "/static/app.js",
  "/static/zxing-browser.min.js",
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

// Estratégia: network-first para páginas/código (evita UI desatualizada),
// cache-first para os restantes assets, network-first para a API.
self.addEventListener("fetch", (evento) => {
  if (evento.request.method !== "GET") return;
  const url = new URL(evento.request.url);
  if (url.origin !== self.location.origin) return;

  // API do backend: tenta rede primeiro, cai no cache se falhar.
  if (url.pathname.startsWith("/api/")) {
    evento.respondWith(
      fetch(evento.request).catch(() => caches.match(evento.request))
    );
    return;
  }

  // Página HTML e código principal: rede primeiro, cache como fallback.
  const redePrimeiro =
    evento.request.mode === "navigate" ||
    url.pathname === "/" ||
    url.pathname === "/static/app.js" ||
    url.pathname === "/static/style.css" ||
    url.pathname === "/static/zxing-browser.min.js";

  if (redePrimeiro) {
    evento.respondWith(
      fetch(evento.request)
        .then((resposta) => {
          if (resposta && resposta.status === 200) {
            const copia = resposta.clone();
            caches.open(NOME_CACHE).then((cache) => cache.put(evento.request, copia));
          }
          return resposta;
        })
        .catch(() => caches.match(evento.request))
    );
    return;
  }

  // Restantes assets estáticos: cache-first.
  evento.respondWith(
    caches.match(evento.request).then((respostaCache) => {
      if (respostaCache) return respostaCache;
      return fetch(evento.request).then((resposta) => {
        if (resposta && resposta.status === 200) {
          const copia = resposta.clone();
          caches.open(NOME_CACHE).then((cache) => cache.put(evento.request, copia));
        }
        return resposta;
      });
    })
  );
});
