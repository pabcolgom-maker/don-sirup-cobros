const CACHE='syrup-cobros-v2.0.1';
const ASSETS=['./','./index.html','./pedidos.html','./shop.js?v=2','./styles.css','./core.js?v=2','./app.js?v=2','./pdf.js','./manifest.webmanifest','./icons/icon-192.png','./icons/icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('syrup-cobros-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==self.location.origin||u.pathname.includes('/api/'))return;if(e.request.mode==='navigate'){e.respondWith(fetch(e.request).catch(()=>caches.match(e.request).then(c=>c||caches.match('./index.html'))));return;}e.respondWith(caches.match(e.request).then(c=>c||fetch(e.request)))});
