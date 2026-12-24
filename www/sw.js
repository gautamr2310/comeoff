// ComeOff service worker: keeps the app shell available offline. Live data (routes, maps, weather, ride relay) always goes to the network.
const CACHE='comeoff-shell-v80';
const SHELL=['./','./index.html','./manifest.json','./config.js','./install.html','./vendor/leaflet.js','./vendor/leaflet.css','./vendor/mqtt.min.js','./vendor/pmtiles.js','./vendor/protomaps-leaflet.js','./vendor/supabase.js','./icons/icon-192.png','./icons/icon-512.png','./icons/apple-touch-icon.png','./icons/splash.webp','./icons/splash-640.webp'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting()));});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE&&k!=='comeoff-offline'&&k!=='comeoff-pois'&&k!=='comeoff-photos').map(k=>caches.delete(k)))).then(()=>self.clients.claim()));});
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.origin!==location.origin)return;
  if(u.pathname.includes('/offline/'))return; // offline maps are saved and read by the app itself
  // stops data: fresh from the site when online, the last copy when there's no signal
  if(u.pathname.includes('/pois/')){e.respondWith(fetch(e.request).then(r=>{if(r.ok){const c=r.clone();caches.open('comeoff-pois').then(ca=>ca.put(e.request,c));}return r;}).catch(()=>caches.match(e.request,{cacheName:'comeoff-pois'}).then(m=>m||Response.error())));return;}
  // ride photos: kept once seen, so tiles and ride pages still show them with no signal
  if(u.pathname.includes('/img/rides/')){e.respondWith(caches.open('comeoff-photos').then(ca=>ca.match(e.request).then(m=>m||fetch(e.request).then(r=>{if(r.ok)ca.put(e.request,r.clone());return r;}))).catch(()=>fetch(e.request)));return;}
  // app page: network first so friends always get the latest version, cache as fallback
  if(e.request.mode==='navigate'||u.pathname.endsWith('/index.html')){
    // only the app itself is kept as the offline copy; other pages (privacy, admin) never replace it
    const isApp=u.pathname==='/'||u.pathname==='/index.html';
    if(u.pathname.endsWith('/admin.html')||u.pathname.startsWith('/rides/')||u.pathname.startsWith('/oauth/'))return; // admin page, ride guides and the connect page: always live, never cached
    e.respondWith(fetch(u.href,{cache:'no-cache',credentials:'same-origin'}).then(r=>{if(isApp&&r.ok){const c=r.clone();caches.open(CACHE).then(ca=>ca.put('./index.html',c));}return r;}).catch(()=>(isApp?caches.match('./index.html'):caches.match(e.request).then(m=>m||caches.match('./index.html')))));
    return;
  }
  e.respondWith(caches.match(e.request).then(m=>m||fetch(e.request)));
});

// group ride alerts: quick messages, SOS, status, voice, meetup and ride-out, shown even when the phone is locked
self.addEventListener('push',e=>{
  let d={};try{d=e.data?e.data.json():{};}catch(err){d={t:'ComeOff',b:e.data?e.data.text():''};}
  // let an open ComeOff page know too (also how the automated push self-test confirms delivery)
  self.clients.matchAll({type:'window',includeUncontrolled:true}).then(cs=>cs.forEach(c=>c.postMessage({push:d}))).catch(()=>{});
  e.waitUntil(self.registration.showNotification(d.t||'ComeOff',{body:d.b||'',tag:d.tag||'comeoff',renotify:true,icon:'icons/icon-192.png',badge:'icons/icon-192.png',
    requireInteraction:!!(d.sos||d.alarm),vibrate:d.sos?[400,150,400,150,400]:d.alarm?[700,300,700,300,700,300,700]:[200,100,200],data:{url:d.url||'./'}}));
});
self.addEventListener('notificationclick',e=>{
  e.notification.close();const url=new URL((e.notification.data&&e.notification.data.url)||'./',self.registration.scope).href;
  e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(cs=>{for(const c of cs){if(c.url.startsWith(self.registration.scope)&&'focus' in c)return c.focus();}return self.clients.openWindow(url);}));
});
