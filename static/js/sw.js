/**
 * Service Worker — SIVD Guarapuava v3
 *
 * Estratégias:
 * - Assets estáticos: Cache-first (poucas mudanças)
 * - Páginas: Network-first + cache dinâmico (cache ao visitar)
 * - API: Network-only (nunca cachear dados)
 * - Offline fallback: /offline quando página não está em cache
 */

const CACHE_NAME     = 'sivd-v7';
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

    // Assets estáticos: cache-first
    if (url.pathname.startsWith('/static/') || url.pathname === '/sw.js') {
        event.respondWith(
            caches.match(req).then(cached => {
                if (cached) return cached;
                return fetch(req).then(resp => {
                    if (resp.ok) {
                        const clone = resp.clone();
                        caches.open(CACHE_NAME).then(c => c.put(req, clone));
                    }
                    return resp;
                });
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
                // Sem rede: tenta o cache
                const cached = await caches.match(req);
                if (cached) return cached;
                // Nenhum cache: página offline
                return caches.match(OFFLINE_URL);
            })
    );
});
