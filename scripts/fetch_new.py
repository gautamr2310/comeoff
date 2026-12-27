import json, os, re, time, urllib.parse, urllib.request, html
UA = 'ComeOffPlacePhotos/1.3 (https://comeoff.in/support.html)'
API = 'https://commons.wikimedia.org/w/api.php'
OK = re.compile(r'^(cc0|cc-by(-sa)?-[0-9.]+|cc by(-sa)? [0-9.]+|public domain|pd)', re.I)
os.makedirs('photos-new', exist_ok=True)
def get(u):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=40) as r: return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 503): time.sleep(8*(i+1)); continue
            raise
def strip(s): return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()
out = []
RIDES = {'chamundi': ['Chamundi Hills Mysore', 'Chamundeshwari Temple Mysore', 'Chamundi Hill Nandi statue', 'Mysore city view from Chamundi Hill'],
 'gingee': ['Gingee Fort', 'Gingee Fort Rajagiri', 'Senji fort Krishnagiri'],
 'javadhu': ['Javadhu Hills', 'Jawadhu Hills', 'Jamunamarathur', 'Beemanmadavu falls', 'Kavalur observatory'],
 'kalasa': ['Kalasa Karnataka', 'Horanadu Annapoorneshwari temple', 'Kalasa Kudremukh road tea estate', 'Horanadu'],
 'kemmangundi': ['Kemmangundi', 'Kemmangundi Z point', 'Hebbe Falls', 'Kemmannugundi hills'],
 'kokkarebellur': ['Kokkarebellur', 'Kokkare Bellur pelican', 'Kokrebellur painted stork'],
 'mahabalipuram': ['Shore Temple Mahabalipuram', 'Mahabalipuram Pancha Rathas', 'Mamallapuram Arjuna Penance', 'Krishna butter ball'],
 'murudeshwar': ['Murudeshwar', 'Murudeshwara Shiva statue', 'Murdeshwar temple beach'],
 'somanathapura': ['Chennakesava Temple Somanathapura', 'Somanathapura Keshava temple', 'Somnathpur Hoysala temple'],
 'vanivilas': ['Vani Vilasa Sagara', 'Vani Vilas Sagar dam', 'Marikanive dam', 'Vanivilasa Sagara reservoir']}
for rid, q in [(r, q) for r, qs in RIDES.items() for q in qs]:
    p = {'action': 'query', 'format': 'json', 'generator': 'search', 'gsrnamespace': 6, 'gsrlimit': 15, 'gsrsearch': q + ' filetype:bitmap',
         'prop': 'imageinfo', 'iiprop': 'url|size|extmetadata|mime', 'iiurlwidth': 1280}
    d = json.loads(get(API + '?' + urllib.parse.urlencode(p)))
    for pg in sorted((d.get('query') or {}).get('pages', {}).values(), key=lambda x: x.get('index', 99)):
        ii = (pg.get('imageinfo') or [{}])[0]; m = ii.get('extmetadata') or {}
        lic = strip((m.get('LicenseShortName') or {}).get('value', ''))
        if ii.get('mime') != 'image/jpeg' or not OK.match(lic) or ii.get('width', 0) < 1000 or ii['width'] < ii['height'] * 1.15: continue
        if any(c['title'] == pg['title'] for c in out) or sum(c['ride'] == rid for c in out) >= 8: continue
        out.append({'ride': rid, 'q': q, 'title': pg['title'], 'thumb': ii['thumburl'], 'page': ii['descriptionurl'], 'license': lic, 'artist': strip((m.get('Artist') or {}).get('value', ''))[:120]})
    time.sleep(1.5)
keep = []
for c in out[:80]:
    f = f'n{len(keep)+1}.jpg'
    try: open('photos-new/' + f, 'wb').write(get(c['thumb'])); c['file'] = f; keep.append(c)
    except Exception as e: print('dl', e)
    time.sleep(2)
json.dump(keep, open('photos-new/candidates.json', 'w'), indent=1, ensure_ascii=False); print(len(keep))
