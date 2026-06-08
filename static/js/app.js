/**
 * app.js — SyncManager e PWA utilities
 * Guarapuava - Sistema de Suspeição de Doenças
 */

// ─────────────────────────────────────────────
// Registro do Service Worker
// ─────────────────────────────────────────────
let _installPrompt = null;

if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js', { scope: '/' })
        .then(reg => {
            console.log('[SW] Registrado:', reg.scope);
            reg.update().catch(err => console.warn('[SW] Erro ao atualizar SW:', err));
        })
        .catch(err => console.warn('[SW] Erro ao registrar SW:', err));
}

// ─────────────────────────────────────────────
// PWA — Detecção de plataforma e instalação
// ─────────────────────────────────────────────
const _isIOS        = /iphone|ipad|ipod/i.test(navigator.userAgent);
const _isSafari     = /^((?!chrome|android).)*safari/i.test(navigator.userAgent);
const _isFirefox    = /firefox/i.test(navigator.userAgent);
const _isChrome     = /chrome|chromium|crios/i.test(navigator.userAgent) && !_isFirefox;
const _isEdge       = /edg\//i.test(navigator.userAgent);
const _isStandalone = window.matchMedia('(display-mode: standalone)').matches
                   || window.navigator.standalone === true;
// Navegadores que NÃO disparam beforeinstallprompt mas podem instalar pelo menu
const _semPromptNativo = _isFirefox || (!_isIOS && !_isChrome && !_isEdge);

// Flag: beforeinstallprompt já recebido
let _promptRecebido = false;

// Captura prompt nativo (Chrome / Edge / Samsung / Firefox Android)
window.addEventListener('beforeinstallprompt', e => {
    e.preventDefault();
    _installPrompt = e;
    _promptRecebido = true;
    _mostrarBtnInstalar(true);
    // Mostra modal automático se ainda não instalado e não foi dispensado recentemente
    if (!_isStandalone && !_pwaDispensado()) {
        setTimeout(_abrirModalPWA, 4000);
    }
});

window.addEventListener('appinstalled', () => {
    _installPrompt = null;
    _mostrarBtnInstalar(false);
    _fecharModalPWA();
    localStorage.setItem('pwa_instalado', '1');
});

function _mostrarBtnInstalar(mostrar) {
    const btn = document.getElementById('btn-instalar-pwa');
    if (btn) btn.hidden = !mostrar;
}

function _pwaDispensado() {
    const ts = localStorage.getItem('pwa_dispensado');
    if (!ts) return false;
    return (Date.now() - parseInt(ts)) < (3 * 24 * 60 * 60 * 1000); // 3 dias
}

function instalarPWA() {
    if (_installPrompt) {
        // Chrome/Edge/Android — prompt nativo
        _installPrompt.prompt();
        _installPrompt.userChoice.then(r => {
            if (r.outcome === 'accepted') {
                _installPrompt = null;
                _fecharModalPWA();
            }
        });
    } else {
        // Sem prompt nativo — abre modal com instruções
        _abrirModalPWA();
    }
}

function _abrirModalPWA() {
    if (localStorage.getItem('pwa_instalado')) return;
    let modal = document.getElementById('pwa-modal');
    if (!modal) {
        modal = _criarModalPWA();
        document.body.appendChild(modal);
    }
    modal.style.display = 'flex';
}

function _fecharModalPWA() {
    const modal = document.getElementById('pwa-modal');
    if (modal) modal.style.display = 'none';
}

function _dispensarPWA() {
    localStorage.setItem('pwa_dispensado', Date.now().toString());
    _fecharModalPWA();
}

function _criarModalPWA() {
    const div = document.createElement('div');
    div.id = 'pwa-modal';
    div.className = 'pwa-modal-overlay';

    let conteudo = '';
    if (_installPrompt) {
        // Chrome/Edge/Android — botão direto
        conteudo = `
            <div class="pwa-modal-icon">📲</div>
            <h3>Instalar o SIVD</h3>
            <p>Instale o aplicativo para acessar rapidamente, mesmo sem internet.</p>
            <button class="pwa-btn-instalar" onclick="instalarPWA()">⬇️ Instalar agora</button>
            <button class="pwa-btn-depois" onclick="_dispensarPWA()">Agora não</button>
        `;
    } else if (_isIOS) {
        // Safari iOS — instrução manual
        conteudo = `
            <div class="pwa-modal-icon">📲</div>
            <h3>Instalar o SIVD no iPhone/iPad</h3>
            <ol class="pwa-steps">
                <li>Toque no botão <strong>compartilhar</strong> <span class="pwa-ios-share">⎋</span> na barra do Safari</li>
                <li>Role para baixo e toque em <strong>"Adicionar à Tela de Início"</strong></li>
                <li>Toque em <strong>"Adicionar"</strong> para confirmar</li>
            </ol>
            <img src="/static/icons/ios-share-hint.png" alt="" class="pwa-hint-img" onerror="this.style.display='none'">
            <button class="pwa-btn-depois" onclick="_dispensarPWA()">Entendido</button>
        `;
    } else if (_isFirefox) {
        // Firefox — menu hambúrguer
        conteudo = `
            <div class="pwa-modal-icon">📲</div>
            <h3>Instalar o SIVD no Firefox</h3>
            <ol class="pwa-steps">
                <li>Clique no menu <strong>☰</strong> (canto superior direito)</li>
                <li>Clique em <strong>"Instalar site como aplicativo..."</strong></li>
                <li>Clique em <strong>"Instalar"</strong> para confirmar</li>
            </ol>
            <p style="font-size:.78rem;color:#888;margin-top:.5rem">💡 No Firefox Android: menu ⋮ → "Instalar"</p>
            <button class="pwa-btn-depois" onclick="_dispensarPWA()">Entendido</button>
        `;
    } else {
        // Outros navegadores
        conteudo = `
            <div class="pwa-modal-icon">📲</div>
            <h3>Instalar o SIVD</h3>
            <p>Abra o menu do navegador e procure por <strong>"Instalar aplicativo"</strong> ou <strong>"Adicionar à tela inicial"</strong>.</p>
            <button class="pwa-btn-depois" onclick="_dispensarPWA()">Entendido</button>
        `;
    }

    div.innerHTML = `
        <div class="pwa-modal-card">
            <button class="pwa-modal-close" onclick="_dispensarPWA()">✕</button>
            ${conteudo}
        </div>
    `;

    // Fecha ao clicar fora
    div.addEventListener('click', e => { if (e.target === div) _dispensarPWA(); });
    return div;
}

// Mostra botão instalar + modal para navegadores sem beforeinstallprompt
document.addEventListener('DOMContentLoaded', () => {
    if (localStorage.getItem('pwa_instalado')) return;
    if (_isStandalone) return; // já está instalado
    if (_pwaDispensado()) return;

    // iOS Safari
    if (_isIOS && _isSafari) {
        _mostrarBtnInstalar(true);
        setTimeout(_abrirModalPWA, 4000);
        return;
    }

    // Firefox e outros sem beforeinstallprompt:
    // aguarda 3s para ver se o evento chega; se não chegou, mostra o modal manual
    if (_semPromptNativo) {
        _mostrarBtnInstalar(true);
        setTimeout(() => {
            if (!_promptRecebido) _abrirModalPWA();
        }, 3000);
    }
});



// ─────────────────────────────────────────────
// IndexedDB — armazenamento offline
// ─────────────────────────────────────────────
const DB_NAME = 'saude_grp_offline';
const DB_VERSION = 1;
const STORE_FORMS = 'formularios_pendentes';

function abrirDB() {
    return new Promise((resolve, reject) => {
        const req = indexedDB.open(DB_NAME, DB_VERSION);
        req.onupgradeneeded = e => {
            const db = e.target.result;
            if (!db.objectStoreNames.contains(STORE_FORMS)) {
                const store = db.createObjectStore(STORE_FORMS, { keyPath: 'uuid_offline' });
                store.createIndex('doenca', 'doenca', { unique: false });
                store.createIndex('data_preenchimento', 'data_preenchimento', { unique: false });
            }
        };
        req.onsuccess = e => resolve(e.target.result);
        req.onerror = e => reject(e.target.error);
    });
}

// ─────────────────────────────────────────────
// SyncManager — gerencia dados offline/online
// ─────────────────────────────────────────────
const SyncManager = {

    async salvarOffline(dados) {
        const db = await abrirDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_FORMS, 'readwrite');
            tx.objectStore(STORE_FORMS).put(dados);
            tx.oncomplete = resolve;
            tx.onerror = e => reject(e.target.error);
        });
    },

    async listarOffline() {
        const db = await abrirDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_FORMS, 'readonly');
            const req = tx.objectStore(STORE_FORMS).getAll();
            req.onsuccess = e => resolve(e.target.result);
            req.onerror = e => reject(e.target.error);
        });
    },

    async contarOffline() {
        const db = await abrirDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_FORMS, 'readonly');
            const req = tx.objectStore(STORE_FORMS).count();
            req.onsuccess = e => resolve(e.target.result);
            req.onerror = () => resolve(0);
        });
    },

    async removerOffline(uuid) {
        const db = await abrirDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_FORMS, 'readwrite');
            tx.objectStore(STORE_FORMS).delete(uuid);
            tx.oncomplete = resolve;
            tx.onerror = e => reject(e.target.error);
        });
    },

    async sincronizar() {
        const pendentes = await this.listarOffline();
        if (pendentes.length === 0) return { enviados: 0, erros: [] };

        let enviados = 0;
        const erros = [];

        for (const item of pendentes) {
            try {
                const resp = await fetch('/api/sync/upload', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ formularios: [item] }),
                });
                if (resp.status === 401) {
                    // Sessão expirada — não remove do IndexedDB, avisa usuario
                    erros.push('sessao_expirada');
                    break;
                }
                if (resp.ok) {
                    const json = await resp.json().catch(() => ({}));
                    if (json.erros && json.erros.length > 0) {
                        erros.push(`${item.paciente_nome}: ${json.erros[0]}`);
                    } else {
                        await this.removerOffline(item.uuid_offline);
                        enviados++;
                    }
                } else {
                    erros.push(`${item.paciente_nome}: HTTP ${resp.status}`);
                }
            } catch (e) {
                erros.push(`${item.paciente_nome}: ${e.message}`);
                break; // Sem rede — para de tentar
            }
        }

        return { enviados, erros };
    },

    async forcarSync() {
        const btn = document.querySelector('[onclick="SyncManager.forcarSync()"]');
        if (btn) { btn.disabled = true; btn.textContent = '⏳ Sincronizando...'; }

        await _sincronizarComFeedback();

        if (btn) { btn.disabled = false; btn.textContent = 'Sincronizar agora'; }
    },

    async prepararOffline() {
        const btn = document.getElementById('btn-preparar-offline');
        if (btn) { btn.disabled = true; btn.textContent = '⏳ Preparando...'; }
        _definirStatusOfflineCache('loading');

        const n = await _precachePaginasOffline();

        if (btn) {
            btn.disabled = false;
            btn.textContent = '🔄 Atualizar cache offline';
        }
        return n;
    },
};

// ─────────────────────────────────────────────
// Detecção online/offline
// ─────────────────────────────────────────────

// Estado para evitar sync duplo simultâneo
let _sincronizando = false;
let _eraOffline = false;

function atualizarStatusRede(online) {
    const bar       = document.getElementById('offline-bar');
    const indicator = document.getElementById('form-offline-indicator');
    const statusEl  = document.getElementById('sync-status');

    if (bar) bar.classList.toggle('hidden', online);

    if (indicator) {
        indicator.textContent = online ? '🟢 Online' : '🔴 Offline — salvando localmente';
        indicator.className   = online ? 'online-badge' : 'offline-badge';
    }

    if (statusEl) {
        statusEl.textContent = online ? '' : '● Offline';
        statusEl.className   = online ? '' : 'sync-status-offline';
    }

    // Atualiza botão principal do formulário automaticamente
    const btnSalvar = document.getElementById('btn-salvar');
    if (btnSalvar) {
        if (online) {
            btnSalvar.innerHTML = '💾 Salvar online';
            btnSalvar.classList.remove('btn-warning');
            btnSalvar.classList.add('btn-primary');
            btnSalvar.title = '';
        } else {
            btnSalvar.innerHTML = '📴 Sem rede — salvar offline';
            btnSalvar.classList.remove('btn-primary');
            btnSalvar.classList.add('btn-warning');
            btnSalvar.title = 'Sem conexão. O formulário será salvo localmente e enviado quando houver rede.';
        }
    }

    // Quando fica offline fora de um formulário: mostra modal de ação rápida
    if (!online && !btnSalvar) {
        _mostrarModalOfflineCampo();
    }

    // Quando volta online fora de um formulário: remove modal se aberto
    if (online && !btnSalvar) {
        _fecharModalOfflineCampo();
    }

    // Ao voltar online (estava offline antes) OU se há pendentes, sincroniza
    if (online && !_sincronizando) {
        if (_eraOffline) {
            _sincronizarComFeedback();
        }
    }
    _eraOffline = !online;
}

// Modal que aparece automaticamente quando o agente fica sem rede fora de um formulário
function _mostrarModalOfflineCampo() {
    if (document.getElementById('modal-offline-campo')) return; // já visível

    const div = document.createElement('div');
    div.id = 'modal-offline-campo';
    div.className = 'pwa-modal-overlay';
    div.innerHTML = `
        <div class="pwa-modal-card offline-campo-card">
            <div class="pwa-modal-icon">📴</div>
            <h3>Sem conexão com a internet</h3>
            <p>Você está offline. Ainda é possível preencher formulários — eles serão enviados automaticamente quando a conexão voltar.</p>
            <a href="/agente/hanseniase/novo" class="btn btn-primary btn-xl" style="display:block;margin:.5rem 0;">
                📋 Novo Formulário — Hanseníase
            </a>
            <div id="offline-campo-planos"></div>
            <button class="pwa-btn-depois" onclick="_fecharModalOfflineCampo()">Fechar</button>
        </div>
    `;
    div.addEventListener('click', e => { if (e.target === div) _fecharModalOfflineCampo(); });
    document.body.appendChild(div);

    // Tenta carregar planos do cache para mostrar links dos outros formulários
    caches.open('sivd-v7').then(cache => {
        const container = document.getElementById('offline-campo-planos');
        if (!container) return;
        cache.keys().then(keys => {
            const avaliacoes = keys.filter(k => k.url && k.url.includes('/agente/avaliacao/'));
            avaliacoes.forEach(req => {
                const url = new URL(req.url).pathname;
                const a = document.createElement('a');
                a.href = url;
                a.className = 'btn btn-secondary btn-xl';
                a.style.cssText = 'display:block;margin:.5rem 0;';
                a.textContent = '📋 Novo Formulário de Avaliação';
                container.appendChild(a);
            });
        });
    }).catch(() => {});
}

function _fecharModalOfflineCampo() {
    const m = document.getElementById('modal-offline-campo');
    if (m) m.remove();
}

async function _sincronizarComFeedback() {
    if (_sincronizando) return;

    // Verifica se há dados pendentes antes de tentar
    const total = await SyncManager.contarOffline();
    if (total === 0) return;

    _sincronizando = true;

    // Mostra barra "sincronizando" ao usuário
    const bar = document.getElementById('offline-bar');
    const barSpan = bar ? bar.querySelector('span') : null;
    if (bar) {
        bar.classList.remove('hidden');
        bar.style.background = '#2980b9';
        if (barSpan) barSpan.textContent = `⏳ Sincronizando ${total} formulário(s)... aguarde.`;
    }

    try {
        const r = await SyncManager.sincronizar();

        if (r.enviados > 0) {
            // Mensagem de sucesso na barra
            if (bar && barSpan) {
                bar.style.background = '#27ae60';
                barSpan.textContent = `✅ ${r.enviados} formulário(s) enviado(s) com sucesso!`;
            }

            // Toast visível em qualquer página
            mostrarToast(`✅ ${r.enviados} formulário(s) sincronizado(s)!`, 'success');

            // Notificação nativa do browser (se permitida)
            _notificarBrowser(`✅ ${r.enviados} formulário(s) enviado(s)`,
                'Os dados offline foram sincronizados com o servidor.');

            // Esconde a barra após 4s e recarrega para mostrar dados atualizados
            setTimeout(() => {
                if (bar) bar.classList.add('hidden');
                bar && (bar.style.background = '');
                if (barSpan) barSpan.textContent = '⚠ Modo offline — dados serão sincronizados quando houver conexão';
                // Recarrega só se não estiver num formulário preenchido
                const form = document.getElementById('form-hanseniase');
                const temDados = form && [...form.querySelectorAll('input[type=text],input[type=number],textarea')]
                    .some(el => el.value.trim() !== '');
                if (!temDados) location.reload();
            }, 4000);

        } else if (r.erros.includes('sessao_expirada')) {
            mostrarToast('Sessão expirada. Faça login para enviar os dados offline.', 'warning');
            if (bar) bar.classList.add('hidden');
        } else if (r.erros.length > 0) {
            if (bar && barSpan) {
                bar.style.background = '#c0392b';
                barSpan.textContent = '❌ Falha ao sincronizar. Tentará novamente quando houver rede.';
            }
            setTimeout(() => {
                if (bar) bar.classList.add('hidden');
                bar && (bar.style.background = '');
            }, 5000);
        } else {
            if (bar) bar.classList.add('hidden');
        }
    } catch (e) {
        if (bar) bar.classList.add('hidden');
    } finally {
        _sincronizando = false;
    }
}

function _redirecionarLoginOffline() {
    const p = window.location.pathname;
    if (p === '/login' || p === '/' || p === '') {
        window.location.replace('/offline');
    }
}

async function checarStatusRede() {
    if (!navigator.onLine) {
        atualizarStatusRede(false);
        _redirecionarLoginOffline();
        return;
    }
    try {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 3000);
        const r = await fetch('/api/status', { signal: controller.signal, cache: 'no-store' });
        clearTimeout(timer);
        const data = await r.json();
        atualizarStatusRede(data.status === 'online');
        if (data.status !== 'online') _redirecionarLoginOffline();
    } catch {
        atualizarStatusRede(false);
        _redirecionarLoginOffline();
    }
}

window.addEventListener('online',  () => checarStatusRede());
window.addEventListener('offline', () => atualizarStatusRede(false));

// Verifica status inicial
checarStatusRede();

// Ao carregar a página: se online e há pendentes, sincroniza imediatamente
// E pré-cacheia as páginas de formulário para uso offline
document.addEventListener('DOMContentLoaded', async () => {
    _atualizarIndicadorOfflineCache(); // mostra status atual antes de qualquer fetch
    if (navigator.onLine) {
        const total = await SyncManager.contarOffline();
        if (total > 0) {
            // Pequeno delay para o SW e sessão estabilizarem
            setTimeout(_sincronizarComFeedback, 1500);
        }
        // Pré-cacheia imediatamente as páginas de formulários (sem delay)
        _precachePaginasOffline();
    }
});

// Pré-cacheia as páginas de formulário visitando-as em background (o SW guarda automaticamente)
async function _precachePaginasOffline() {
    const paginas = [
        '/agente/',
        '/agente/hanseniase/novo',
    ];
    // Descobre planos ativos via API para cachear os formulários de avaliação também
    try {
        const r = await fetch('/api/planos-ativos', { cache: 'no-store' });
        if (r.ok) {
            const data = await r.json();
            (Array.isArray(data) ? data : []).forEach(p => paginas.push(`/agente/avaliacao/${p.id}/novo`));
        }
    } catch { /* sem rede ou endpoint ausente — usa apenas os fixos */ }

    let cached = 0;
    for (const url of paginas) {
        try {
            const resp = await fetch(url, { credentials: 'include', cache: 'no-store' });
            if (resp.ok && resp.headers.get('content-type')?.includes('text/html')) {
                const cache = await caches.open('sivd-v9');
                await cache.put(url, resp);
                cached++;
            }
        } catch { /* ignora erros individuais */ }
    }

    // Salva status no localStorage para mostrar ao usuário
    if (cached > 0) {
        localStorage.setItem('sivd_offline_ready', JSON.stringify({ ts: Date.now(), n: cached }));
        _atualizarIndicadorOfflineCache(true);
    } else {
        _atualizarIndicadorOfflineCache(false);
    }
    return cached;
}

// Atualiza o indicador visual de status de cache offline no dashboard
function _definirStatusOfflineCache(estado) {
    const el = document.getElementById('offline-cache-status');
    const card = document.getElementById('offline-status-card');
    if (!el) return;
    if (estado === 'loading') {
        el.innerHTML = '⏳ Preparando formulários para uso offline...';
        el.className = 'offline-status-badge offline-status-loading';
        if (card) card.className = card.className.replace(/offline-card-\w+/g, '') + ' offline-card-loading';
    }
}

function _atualizarIndicadorOfflineCache(forcar) {
    const el = document.getElementById('offline-cache-status');
    const card = document.getElementById('offline-status-card');
    if (!el) return;

    const raw = localStorage.getItem('sivd_offline_ready');
    const ok = forcar === true || (forcar === undefined && !!raw);

    if (ok && raw) {
        try {
            const data = JSON.parse(raw);
            const dt = new Date(data.ts);
            const hm = dt.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
            const dmy = dt.toLocaleDateString('pt-BR');
            el.innerHTML = `✅ Formulários disponíveis offline — última atualização: ${dmy} ${hm}`;
            el.className = 'offline-status-badge offline-status-ok';
            if (card) { card.classList.remove('offline-card-no', 'offline-card-loading'); card.classList.add('offline-card-ok'); }
        } catch {
            el.innerHTML = '❌ Cache offline não disponível — clique em "Atualizar"';
            el.className = 'offline-status-badge offline-status-no';
            if (card) { card.classList.remove('offline-card-ok', 'offline-card-loading'); card.classList.add('offline-card-no'); }
        }
    } else if (forcar === false) {
        el.innerHTML = '❌ Não foi possível preparar o cache offline — tente novamente com conexão';
        el.className = 'offline-status-badge offline-status-no';
        if (card) { card.classList.remove('offline-card-ok', 'offline-card-loading'); card.classList.add('offline-card-no'); }
    } else {
        el.innerHTML = '⚠️ Formulários não preparados para uso offline';
        el.className = 'offline-status-badge offline-status-warn';
        if (card) { card.classList.remove('offline-card-ok', 'offline-card-loading'); card.classList.add('offline-card-no'); }
    }
}

// Verifica pendentes periodicamente (a cada 30s) para caso o 'online' event não dispare
setInterval(async () => {
    if (navigator.onLine && !_sincronizando) {
        const total = await SyncManager.contarOffline();
        if (total > 0) _sincronizarComFeedback();
    }
}, 30000);

// ─────────────────────────────────────────────
// Helpers UI
// ─────────────────────────────────────────────

// Toast flutuante — funciona em QUALQUER página sem depender de .flash-container
function mostrarToast(msg, tipo = 'info') {
    const cores = { success: '#27ae60', warning: '#f39c12', error: '#c0392b', info: '#2980b9' };
    const toast = document.createElement('div');
    toast.style.cssText = `
        position: fixed; bottom: 1.5rem; left: 50%; transform: translateX(-50%);
        background: ${cores[tipo] || cores.info}; color: #fff;
        padding: .85rem 1.5rem; border-radius: 10px;
        font-weight: 600; font-size: 1rem;
        box-shadow: 0 4px 20px rgba(0,0,0,.3);
        z-index: 9999; max-width: 90vw; text-align: center;
        animation: sivdToastIn .25s ease;
    `;
    toast.textContent = msg;
    document.body.appendChild(toast);
    setTimeout(() => {
        toast.style.animation = 'sivdToastOut .3s ease forwards';
        setTimeout(() => toast.remove(), 300);
    }, 5000);
}

// Injeta animações do toast uma única vez
if (!document.getElementById('sivd-toast-style')) {
    const s = document.createElement('style');
    s.id = 'sivd-toast-style';
    s.textContent = `
        @keyframes sivdToastIn  { from { opacity:0; transform:translateX(-50%) translateY(20px); } to { opacity:1; transform:translateX(-50%) translateY(0); } }
        @keyframes sivdToastOut { from { opacity:1; } to { opacity:0; transform:translateX(-50%) translateY(10px); } }
    `;
    document.head.appendChild(s);
}

// Notificação nativa do browser (badge/push)
function _notificarBrowser(titulo, corpo) {
    if (!('Notification' in window)) return;
    if (Notification.permission === 'granted') {
        new Notification(titulo, { body: corpo, icon: '/static/icons/icon-192.png' });
    } else if (Notification.permission !== 'denied') {
        Notification.requestPermission().then(p => {
            if (p === 'granted') new Notification(titulo, { body: corpo, icon: '/static/icons/icon-192.png' });
        });
    }
}

function mostrarAlerta(msg, tipo = 'info') {
    const mainEl = document.querySelector('.main-content');
    const container = document.querySelector('.flash-container') || (() => {
        const c = document.createElement('div');
        c.className = 'flash-container';
        if (mainEl) mainEl.prepend(c);
        else document.body.prepend(c);
        return c;
    })();

    const div = document.createElement('div');
    div.className = `alert alert-${tipo}`;
    div.innerHTML = `<span>${msg}</span><button onclick="this.parentElement.remove()" class="alert-close">&times;</button>`;
    container.prepend(div);
    setTimeout(() => div.remove(), 6000);
}

function toggleMenu() {
    document.querySelector('.navbar-menu')?.classList.toggle('open');
}

// Fecha menu ao clicar fora
document.addEventListener('click', e => {
    if (!e.target.closest('.navbar')) {
        document.querySelector('.navbar-menu')?.classList.remove('open');
    }
});
