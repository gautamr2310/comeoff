// ComeOff service worker: keeps the app shell available offline. Live data (routes, maps, weather, ride relay) always goes to the network.
const CACHE='comeoff-shell-v4';
const SHELL=['./','./index.html','./manifest.json','./config.js','./install.html','./vendor/leaflet.js','./vendor/leaflet.css','./vendor/mqtt.min.js','./vendor/pmtiles.js','./vendor/protomaps-leaflet.js','./icons/icon-192.png','./icons/icon-512.png','./icons/apple-touch-icon.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting()));});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE&&k!=='comeoff-offline').map(k=>caches.delete(k)))).then(()=>self.clients.claim()));});
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.origin!==location.origin)return;
  if(u.pathname.includes('/offline/'))return; // offline maps are saved and read by the app itself
  // app page: network first so friends always get the latest version, cache as fallback
  if(e.request.mode==='navigate'||u.pathname.endsWith('/index.html')){
    e.respondWith(fetch(u.href,{cache:'no-cache',credentials:'same-origin'}).then(r=>{const c=r.clone();caches.open(CACHE).then(ca=>ca.put('./index.html',c));return r;}).catch(()=>caches.match('./index.html')));
    return;
  }
  e.respondWith(caches.match(e.request).then(m=>m||fetch(e.request)));
});
