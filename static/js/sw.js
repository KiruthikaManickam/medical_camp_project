/**
 * sw.js — Service Worker for Medical Camp App PWA
 * Cache-first for static assets, network-first for pages
 */

const CACHE_NAME = 'medical-camp-v1';
const OFFLINE_URL = '/offline';

const STATIC_ASSETS = [
  '/static/css/app.css',
  '/static/js/app.js',
  '/static/js/lang.js',
  '/static/manifest.json',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js',
  'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css',
  'https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js',
];

// ── Install ───────────────────────────────────────────────────────────
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      console.log('[SW] Caching static assets');
      return cache.addAll(STATIC_ASSETS).catch((err) => {
        console.warn('[SW] Some assets failed to cache:', err);
      });
    })
  );
  self.skipWaiting();
});

// ── Activate ──────────────────────────────────────────────────────────
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

// ── Fetch strategy ────────────────────────────────────────────────────
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Skip non-GET and cross-origin (except CDN assets we cached)
  if (request.method !== 'GET') return;

  // Static assets — cache-first
  if (
    url.pathname.startsWith('/static/') ||
    url.hostname.includes('jsdelivr.net') ||
    url.hostname.includes('fonts.googleapis.com') ||
    url.hostname.includes('fonts.gstatic.com')
  ) {
    event.respondWith(cacheFirst(request));
    return;
  }

  // HTML pages — network-first with offline fallback
  if (request.headers.get('accept')?.includes('text/html')) {
    event.respondWith(networkFirstWithOffline(request));
    return;
  }

  // API calls — network only
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/doctor/search')) {
    event.respondWith(fetch(request).catch(() => new Response('{"error":"offline"}', {
      headers: { 'Content-Type': 'application/json' }
    })));
    return;
  }
});

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(CACHE_NAME);
      cache.put(request, response.clone());
    }
    return response;
  } catch {
    return new Response('Resource not available offline.', { status: 503 });
  }
}

async function networkFirstWithOffline(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(CACHE_NAME);
      cache.put(request, response.clone());
    }
    return response;
  } catch {
    const cached = await caches.match(request);
    if (cached) return cached;
    // Return offline page
    return caches.match(OFFLINE_URL) || new Response(
      `<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Offline</title>
       <meta name="viewport" content="width=device-width,initial-scale=1">
       <style>body{font-family:Inter,sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;background:#f8fafc;padding:1rem;text-align:center}
       .icon{font-size:4rem;color:#0F766E;margin-bottom:1rem}h1{color:#134e4a;font-size:1.5rem}p{color:#64748b}
       a{display:inline-block;margin-top:1rem;padding:.75rem 1.5rem;background:#0F766E;color:white;border-radius:12px;text-decoration:none}</style></head>
       <body><div class="icon">🏥</div><h1>You're offline</h1>
       <p>No internet connection. Please check your network and try again.</p>
       <p>நீங்கள் ஆஃப்லைனில் உள்ளீர்கள். உங்கள் நெட்வொர்க்கை சரிபார்க்கவும்.</p>
       <a href="/">Try Again</a></body></html>`,
      { headers: { 'Content-Type': 'text/html' } }
    );
  }
}
