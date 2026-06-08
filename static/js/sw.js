/**
 * Service Worker — SIVD Guarapuava v3
 *
 * Estratégias:
 * - Assets estáticos: Cache-first (poucas mudanças)
 * - Páginas: Network-first + cache dinâmico (cache ao visitar)
 * - API: Network-only (nunca cachear dados)
 * - Offline fallback: /offline quando página não está em cache
 */

const CACHE_NAME     = 'sivd-v10';
const OFFLINE_URL    = '/offline';

// Só assets que funcionam SEM autenticação
const CACHE_INSTALL = [
    '/static/css/style.css',
    '/static/js/app.js',
    '/static/manifest.json',
    '/static/icons/icon-192.png',
    '/static/icons/icon-512.png',
    '/static/icons/logo-sivd-main.png',
    OFFLINE_URL,
];

// ── INSTALL: pré-cache apenas assets estáticos ──────────────────
self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME).then(cache =>
            Promise.allSettled(CACHE_INSTALL.map(url =>
                cache.add(new Request(url, { cache: 'reload' }))
                    .catch(e => console.warn('[SW] não cacheou:', url, e))
            ))
        )
    );
    self.skipWaiting();
});

// ── ACTIVATE: limpa caches velhas ─────────────────────────────
self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(keys =>
            Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
        )
    );
    self.clients.claim();
});

// ── FETCH ─────────────────────────────────────────────────────
self.addEventListener('fetch', event => {
    const req = event.request;
    const url = new URL(req.url);

    // Ignorar: não-GET, outros domínios, chrome-extension etc.
    if (req.method !== 'GET') return;
    if (url.origin !== self.location.origin) return;

    // API: network-only, nunca cachear
    if (url.pathname.startsWith('/api/')) {
        event.respondWith(
            fetch(req).catch(() =>
                new Response(JSON.stringify({ status: 'offline' }), {
                    status: 200,
                    headers: { 'Content-Type': 'application/json' }
                })
            )
        );
        return;
    }

    // Assets estáticos: cache-first (ignoreSearch para URLs com ?v=xxxx)
    if (url.pathname.startsWith('/static/') || url.pathname === '/sw.js') {
        event.respondWith(
            caches.match(req, { ignoreSearch: true }).then(cached => {
                if (cached) return cached;
                return fetch(req).then(resp => {
                    if (resp.ok) {
                        const clone = resp.clone();
                        // Salva SEM query string para reutilizar em versões futuras
                        const keyUrl = url.origin + url.pathname;
                        caches.open(CACHE_NAME).then(c => c.put(keyUrl, clone));
                    }
                    return resp;
                }).catch(() => new Response('', { status: 503 }));
            })
        );
        return;
    }

    // Páginas HTML: network-first, guarda no cache ao visitar, fallback offline
    event.respondWith(
        fetch(req)
            .then(resp => {
                // Só cacheia respostas OK (não redireciona para /login)
                if (resp.ok && resp.headers.get('content-type')?.includes('text/html')) {
                    const clone = resp.clone();
                    caches.open(CACHE_NAME).then(c => c.put(req, clone));
                }
                return resp;
            })
            .catch(async () => {
                // Sem rede: tenta o cache (exato primeiro, depois ignoreSearch)
                const cached = await caches.match(req) || await caches.match(req, { ignoreSearch: true });
                if (cached) return cached;
                // Para páginas do agente, tenta servir o formulário cacheado como fallback
                if (url.pathname.startsWith('/agente/')) {
                    const formFallback = await caches.match('/agente/hanseniase/novo');
                    if (formFallback) return formFallback;
                    const dashFallback = await caches.match('/agente/');
                    if (dashFallback) return dashFallback;
                }
                // Nenhum cache: página offline
                return caches.match(OFFLINE_URL);
            })
    );
});
