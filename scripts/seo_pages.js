// Builds ComeOff's search pages from the ride data inside www/index.html:
//   www/rides/index.html            "Bike rides from Bangalore" (every place, grouped by how long the ride takes)
//   www/rides/<place>/index.html    one ride guide per place: routes riders use, when to start, breakfast, fuel, photo stops, warnings, sources
//   www/sitemap.xml, www/robots.txt
// Run: node scripts/seo_pages.js   (the web deploy runs it too, so the pages follow the app's data)
const fs = require('fs'), path = require('path'), vm = require('vm');
const WWW = path.join(__dirname, '..', 'www'), SITE = 'https://comeoff.in';
const src = fs.readFileSync(path.join(WWW, 'index.html'), 'utf8');
// the text from the opening bracket of `start` to the closing bracket just before `end`
const grab = (start, end, close) => { const i = src.indexOf(start); const j = src.indexOf(end, i); if (i < 0 || j < 0) throw new Error('missing ' + start); return src.slice(i + start.length - 1, src.indexOf(close, j) + 1); };
const DEST = vm.runInNewContext(grab('const DEST=[', '].map(a=>', ']')).map(a => ({ id: a[0], name: a[1], lat: a[2], lon: a[3], tags: a[4], arrive: a[5], stay: a[6], sc: a[7], rd: a[8], blurb: a[9], note: a[10] }));
const RES = JSON.parse(src.slice(src.indexOf('const RES=') + 10, src.indexOf('\n', src.indexOf('const RES='))).replace(/;\s*$/, ''));
const TIMES = vm.runInNewContext('(' + grab('const TIMES={', '\n};', '}') + ')');
const CENTRE = { lat: 12.9756, lon: 77.6067 };
const PHOTOS = fs.existsSync(path.join(WWW, 'img', 'rides', 'credits.json')) ? JSON.parse(fs.readFileSync(path.join(WWW, 'img', 'rides', 'credits.json'), 'utf8')) : {};

const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const slug = n => n.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const rad = d => d * Math.PI / 180;
const hav = (a, b) => { const h = Math.sin(rad(b.lat - a.lat) / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
const roadKm = d => Math.round(hav(CENTRE, d) * 1.3 / 5) * 5;
const hrs = km => { const m = Math.round(km / 45 * 60 / 15) * 15; const h = Math.floor(m / 60), r = m % 60; return h ? `${h} h${r ? ' ' + r + ' min' : ''}` : `${r} min`; };
const band = km => km <= 60 ? ['quick', 'Quick spins and sunrise runs (under 60 km)'] : km <= 120 ? ['breakfast', 'Breakfast rides (60 to 120 km)'] : km <= 250 ? ['day', 'Day rides (120 to 250 km)'] : ['weekend', 'Weekend rides (over 250 km)'];
const when = { sunrise: 'Best at sunrise', morning: 'Best in the morning', any: 'Any time of day', evening: 'Best in the evening' };

const CSS = `:root{--bg:#fef5da;--card:#fffaee;--ink:#0d0d12;--mute:#6b6150;--line:#ecd9ae;--acc:#00e4e6;--blu:#1764c0}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 Inter,system-ui,sans-serif}
h1,h2,h3{font-family:'Baloo 2',system-ui,sans-serif;font-weight:800;line-height:1.1;margin:0}h1{font-size:clamp(32px,6vw,46px)}h2{font-size:24px;margin:0 0 8px}
a{color:var(--blu);font-weight:600}.wrap{max-width:780px;margin:0 auto;padding:16px}
header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 16px;border-bottom:2px solid var(--ink);background:var(--bg)}
header img{height:46px;width:auto;display:block}.cta{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:0 20px;border:2px solid var(--ink);border-radius:14px;background:var(--acc);box-shadow:0 3px 0 var(--ink);color:var(--ink);text-decoration:none;font-weight:800}
.card{background:var(--card);border:2px solid var(--ink);border-radius:18px;box-shadow:0 4px 0 var(--ink);padding:16px 18px;margin:16px 0}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0 0}.facts div{border:2px solid var(--line);border-radius:12px;padding:8px 12px;background:var(--bg)}
.facts b{display:block;font-family:'Baloo 2',system-ui,sans-serif;font-size:20px}.facts span,.mute{color:var(--mute);font-size:14px}
ul{padding-left:20px;margin:6px 0}li{margin:4px 0}.crumb{font-size:14px;color:var(--mute);margin:4px 0 10px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px}.grid a{display:block;text-decoration:none;color:var(--ink);background:var(--card);border:2px solid var(--line);border-radius:14px;padding:10px 12px}
.grid a b{font-family:'Baloo 2',system-ui,sans-serif;font-size:18px}.grid a span{display:block;color:var(--mute);font-size:13px;font-weight:500}
figure.ph{margin:14px 0 6px;border:2px solid var(--ink);border-radius:18px;overflow:hidden;box-shadow:0 4px 0 var(--ink);background:var(--ink)}figure.ph img{display:block;width:100%;height:auto;aspect-ratio:3/2;object-fit:cover}figure.ph figcaption{background:var(--card);padding:6px 12px;font-size:12px;color:var(--mute)}
footer{border-top:2px solid var(--ink);margin-top:24px;padding:18px 16px;font-size:14px;color:var(--mute);text-align:center}`;

function page({ title, desc, url, body, ld, ogImage }) {
  return `<!DOCTYPE html>
<html lang="en-IN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(title)}</title>
<meta name="description" content="${esc(desc)}">
<link rel="canonical" href="${url}">
<meta property="og:type" content="article"><meta property="og:site_name" content="ComeOff"><meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(desc)}"><meta property="og:url" content="${url}"><meta property="og:image" content="${ogImage || SITE + '/og.png'}">
<meta property="og:locale" content="en_IN"><meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#fef5da"><link rel="icon" href="/icons/icon-192.png"><link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Baloo+2:wght@700;800&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>${CSS}</style>
${ld.map(x => `<script type="application/ld+json">${JSON.stringify(x).replace(/</g, '\\u003c')}</script>`).join('\n')}
</head>
<body>
<header><a href="/" aria-label="ComeOff home"><img src="/icons/logo-wide.png" alt="ComeOff" width="70" height="46"></a><a class="cta" href="/">Open ComeOff</a></header>
<main class="wrap">
${body}
</main>
<footer>ComeOff plans motorcycle rides from Bangalore: routes, fuel, breakfast and photo stops, then group rides with live location.<br><a href="/">comeoff.in</a> · <a href="/rides/">All rides from Bangalore</a> · <a href="/support.html">Support</a> · <a href="/privacy.html">Privacy</a> · <a href="/terms.html">Terms</a></footer>
</body>
</html>
`;
}

const places = DEST.map(d => ({ ...d, slug: slug(d.name), km: roadKm(d), res: RES[d.id] || {}, times: TIMES[d.id] || null }));
const seen = new Set(); for (const p of places) { if (seen.has(p.slug)) p.slug += '-' + p.id; seen.add(p.slug); }
const out = path.join(WWW, 'rides');
fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(out, { recursive: true });

for (const p of places) {
  const R = p.res, url = `${SITE}/rides/${p.slug}/`, plan = `${SITE}/?go=${encodeURIComponent(p.id)}`;
  const short = p.name.replace(/\s*\(.*\)\s*/, '').trim();
  const title = `${short} bike ride from Bangalore: route, timings, breakfast stops | ComeOff`;
  const desc = `${short} is about ${p.km} km from Bangalore. ${p.blurb}`.slice(0, 158).replace(/\s+\S*$/, '') + '…';
  const routes = (R.routes || []).map(r => `<li><b>${esc(r.label)}</b>${r.kind ? ` <span class="mute">(${esc(r.kind)})</span>` : ''}${r.note ? ': ' + esc(r.note) : ''}</li>`).join('');
  const list = (arr, f) => (arr && arr.length) ? `<ul>${arr.map(f).join('')}</ul>` : '';
  const near = places.filter(x => x !== p).map(x => ({ x, k: hav(p, x) })).sort((a, b) => a.k - b.k).slice(0, 6).map(({ x }) => `<a href="/rides/${x.slug}/"><b>${esc(x.name)}</b><span>${esc(x.tags)} · about ${x.km} km</span></a>`).join('');
  const PH = PHOTOS[p.id];
  const sec = (h, inner) => inner ? `<section class="card"><h2>${h}</h2>${inner}</section>` : '';
  const body = `<p class="crumb"><a href="/rides/">Rides from Bangalore</a> › ${esc(p.name)}</p>
<h1>${esc(short)} ride from Bangalore</h1>
${PH ? `<figure class="ph"><img src="/img/rides/${p.id}-l.webp" alt="${esc(p.name)}${PH.kind === 'illustration' ? ' (illustration)' : ''}" width="960" height="640"><figcaption>${PH.kind === 'illustration' ? 'Illustration by ComeOff, not a photo of the place. Have a photo from here? Send it from the <a href="/support.html">support page</a>.' : `Photo: <a href="${esc(PH.src)}" rel="nofollow noopener" target="_blank">${esc(PH.by)}</a>, ${esc(PH.lic)}, via Wikimedia Commons`}</figcaption></figure>` : ''}
<p>${esc(p.blurb)}</p>
<div class="facts"><div><b>About ${p.km} km</b><span>one way from MG Road</span></div><div><b>${hrs(p.km)}</b><span>riding time, one way</span></div>
<div><b>${esc(when[p.arrive] || 'Any time of day')}</b><span>${esc(R.start ? 'Start ' + R.start : p.tags)}</span></div><div><b>${p.stay >= 8 ? 'Overnight' : p.stay + ' h'}</b><span>${p.stay >= 8 ? 'plan to stay the night' : 'time to spend there'}</span></div></div>
<p style="margin:18px 0"><a class="cta" href="${plan}">Plan this ride in ComeOff</a></p>
<p class="mute">ComeOff works out when to leave, where to meet, and fuel, breakfast and photo stops along the way for your start point and day.</p>
${sec('Routes riders take', routes ? `<ul>${routes}</ul>` : '')}
${sec('When to go', [R.start && `<p><b>Start:</b> ${esc(R.start)}</p>`, R.season && `<p><b>Season:</b> ${esc(R.season)}</p>`, p.times && p.times.tip && `<p>${esc(p.times.tip)}</p>`, p.note && `<p>${esc(p.note)}</p>`].filter(Boolean).join(''))}
${sec('Where groups meet', list(R.meet, m => `<li>${esc(m[0])}</li>`))}
${sec('Breakfast and food', list(R.bk, b => `<li><b>${esc(b[0])}</b>${b[1] ? ', ' + esc(b[1]) : ''}${b[4] ? ': ' + esc(b[4]) : (b[3] && typeof b[3] === 'string' ? ': ' + esc(b[3]) : '')}</li>`))}
${sec('Fuel', list(R.fuel, f => `<li>${esc(f)}</li>`))}
${sec('Photo stops', list(R.photo, f => `<li><b>${esc(f[0])}</b>${f[1] ? ': ' + esc(f[1]) : ''}</li>`))}
${sec('Before you go', list(R.warn, w => `<li>${esc(w)}</li>`))}
<section class="card"><h2>More rides near ${esc(short)}</h2><div class="grid">${near}</div></section>
${(R.src && R.src.length) || (p.times && p.times.src) ? `<section><h2 style="font-size:18px">Sources</h2><ul class="mute">${[...(R.src || []), ...((p.times && p.times.src) || [])].map(s => `<li><a href="${esc(s[1])}" rel="nofollow noopener" target="_blank">${esc(s[0])}</a></li>`).join('')}</ul></section>` : ''}
<p class="mute">Distances are road estimates from MG Road; ComeOff gives the exact route and times for your start point. Check opening hours and road conditions before you ride.</p>`;
  const ld = [
    { '@context': 'https://schema.org', '@type': 'TouristTrip', name: `${short} ride from Bangalore`, description: p.blurb, url, touristType: 'Motorcycle riders', ...(PH ? { image: `${SITE}/img/rides/${p.id}-l.webp` } : {}),
      itinerary: { '@type': 'ItemList', itemListElement: [{ '@type': 'ListItem', position: 1, item: { '@type': 'Place', name: 'Bangalore (MG Road)' } }, { '@type': 'ListItem', position: 2, item: { '@type': 'TouristAttraction', name: p.name, geo: { '@type': 'GeoCoordinates', latitude: p.lat, longitude: p.lon } } }] },
      provider: { '@type': 'Organization', name: 'ComeOff', url: SITE } },
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [{ '@type': 'ListItem', position: 1, name: 'ComeOff', item: SITE + '/' }, { '@type': 'ListItem', position: 2, name: 'Rides from Bangalore', item: SITE + '/rides/' }, { '@type': 'ListItem', position: 3, name: p.name, item: url }] },
  ];
  fs.mkdirSync(path.join(out, p.slug), { recursive: true });
  fs.writeFileSync(path.join(out, p.slug, 'index.html'), page({ title, desc, url, body, ld, ogImage: PH ? `${SITE}/img/rides/${p.id}-og.jpg` : undefined }));
}

// the index of all rides
const groups = {};
for (const p of [...places].sort((a, b) => a.km - b.km)) { const [k, h] = band(p.km); (groups[k] = groups[k] || { h, items: [] }).items.push(p); }
const ib = `<h1>Bike rides from Bangalore</h1>
<p>${places.length} places Bangalore riders go to: sunrise hills, forts, waterfalls, backwaters and long weekend runs. Each guide has the routes riders take, when to start, where groups meet, breakfast, fuel and photo stops.</p>
<p style="margin:18px 0"><a class="cta" href="/">Plan a ride in ComeOff</a></p>
${Object.values(groups).map(g => `<section class="card"><h2>${esc(g.h)}</h2><div class="grid">${g.items.map(p => `<a href="/rides/${p.slug}/"><b>${esc(p.name)}</b><span>${esc(p.tags)} · about ${p.km} km</span></a>`).join('')}</div></section>`).join('\n')}`;
fs.writeFileSync(path.join(out, 'index.html'), page({ title: `${places.length} bike rides from Bangalore: routes, timings and breakfast stops | ComeOff`,
  desc: `Weekend and sunrise bike rides from Bangalore: Nandi Hills, Skandagiri, Savandurga, Kabini, Coorg and ${places.length - 5} more, with routes, start times, meetups, breakfast and fuel stops.`,
  url: SITE + '/rides/', body: ib,
  ld: [{ '@context': 'https://schema.org', '@type': 'ItemList', name: 'Bike rides from Bangalore', itemListElement: places.map((p, i) => ({ '@type': 'ListItem', position: i + 1, url: `${SITE}/rides/${p.slug}/`, name: p.name })) }] }));

// public ride data for the ComeOff connector (Muse, Claude, ChatGPT): the same places and research as the guides
fs.writeFileSync(path.join(out, 'data.json'), JSON.stringify({ updated: new Date().toISOString(), places: places.map(p => ({ id: p.id, slug: p.slug, name: p.name, lat: p.lat, lon: p.lon, tags: p.tags, arrive: p.arrive, stay: p.stay, km: p.km, blurb: p.blurb, note: p.note, guide: `${SITE}/rides/${p.slug}/`,
  start: p.res.start || null, season: p.res.season || null, routes: (p.res.routes || []).map(r => ({ label: r.label, kind: r.kind || null, note: r.note || null })),
  meet: (p.res.meet || []).map(m => ({ name: m[0], lat: m[1], lon: m[2] })), breakfast: (p.res.bk || []).map(b => ({ name: b[0], area: b[1] || null, note: typeof b[4] === 'string' ? b[4] : null })),
  fuel: p.res.fuel || [], photo: (p.res.photo || []).map(f => ({ name: f[0], note: f[1] || null })), warn: p.res.warn || [], timing_tip: (p.times && p.times.tip) || null })) }));

const today = new Date().toISOString().slice(0, 10);
const urls = [[SITE + '/', '1.0'], [SITE + '/rides/', '0.9'], ...places.map(p => [`${SITE}/rides/${p.slug}/`, '0.8']), [SITE + '/install.html', '0.4'], [SITE + '/privacy.html', '0.2'], [SITE + '/terms.html', '0.2'], [SITE + '/support.html', '0.3'], [SITE + '/connector.html', '0.5'], [SITE + '/photo-credits.html', '0.2']];
// photo credits page (every photo the app and guides use)
{
  const rows = places.filter(p => PHOTOS[p.id] && PHOTOS[p.id].kind !== 'illustration').map(p => { const c = PHOTOS[p.id]; return `<li><b>${esc(p.name)}</b>: <a href="${esc(c.src)}" rel="nofollow noopener" target="_blank">${esc(c.title)}</a> by ${esc(c.by)}, ${esc(c.lic)}</li>`; })
    .concat(Object.keys(PHOTOS).filter(id => PHOTOS[id].kind !== 'illustration' && !places.some(p => p.id === id)).map(id => { const c = PHOTOS[id]; return `<li><b>${esc(c.name || id)}</b>: <a href="${esc(c.src)}" rel="nofollow noopener" target="_blank">${esc(c.title)}</a> by ${esc(c.by)}, ${esc(c.lic)}</li>`; })).join('\n');
  const missing = places.filter(p => !PHOTOS[p.id] || PHOTOS[p.id].kind === 'illustration').map(p => esc(p.name)).join(', ');
  const body = `<p class="crumb"><a href="/">ComeOff</a> › Photo credits</p><h1>Photo credits</h1>
<p>The ride photos in ComeOff come from Wikimedia Commons, shared by their photographers under free licences (Creative Commons and public domain). Thank you to each of them. Licences: <a href="https://creativecommons.org/licenses/" rel="nofollow noopener" target="_blank">creativecommons.org/licenses</a>. Photos are resized and cropped to fit the app.</p>
<section class="card"><ul>${rows}</ul></section>${missing ? `<p class="mute">No photo yet, so these show an illustration drawn by ComeOff: ${missing}. Rode there and have a photo you're happy to share? Write to us from the <a href="/support.html">support page</a>.</p>` : ''}`;
  fs.writeFileSync(path.join(WWW, 'photo-credits.html'), page({ title: 'Photo credits | ComeOff', desc: 'Who took the ride photos used in ComeOff, and their licences.', url: SITE + '/photo-credits.html', body, ld: [] }));
}
fs.writeFileSync(path.join(WWW, 'sitemap.xml'), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.map(([u, p]) => `  <url><loc>${u}</loc><lastmod>${today}</lastmod><priority>${p}</priority></url>`).join('\n')}\n</urlset>\n`);
fs.writeFileSync(path.join(WWW, 'robots.txt'), `User-agent: *\nAllow: /\nDisallow: /admin.html\nDisallow: /admin.js\nDisallow: /offline/\nDisallow: /pois/\nDisallow: /oauth/\n\nSitemap: ${SITE}/sitemap.xml\n`);
console.log(`${places.length} ride pages, rides index, sitemap (${urls.length} urls), robots.txt`);
