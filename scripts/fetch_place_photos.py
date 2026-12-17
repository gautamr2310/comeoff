"""Fetch up to 3 freely licensed Wikimedia Commons photos per ComeOff place (landscape, CC0/PD/CC BY/CC BY-SA),
with photographer, licence and source page, into photos-out/<id>-<n>.jpg and photos-out/candidates.json."""
import json, os, re, time, urllib.parse, urllib.request, html
os.makedirs("photos-out", exist_ok=True)
UA = 'ComeOffPlacePhotos/1.0 (https://comeoff.in/support.html)'
API = 'https://commons.wikimedia.org/w/api.php'
places = json.load(open('www/rides/data.json'))['places']
OK = re.compile(r'^(cc0|cc-by(-sa)?-[0-9.]+|cc by(-sa)? [0-9.]+|public domain|pd|cc-zero)', re.I)
def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=40) as r: return r.read()
def strip(s): return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()
def search(q):
    p = {'action': 'query', 'format': 'json', 'generator': 'search', 'gsrnamespace': 6, 'gsrlimit': 25, 'gsrsearch': f'{q} filetype:bitmap',
         'prop': 'imageinfo', 'iiprop': 'url|size|extmetadata|mime', 'iiurlwidth': 900}
    d = json.loads(get(API + '?' + urllib.parse.urlencode(p)))
    out = []
    for pg in sorted((d.get('query') or {}).get('pages', {}).values(), key=lambda x: x.get('index', 99)):
        ii = (pg.get('imageinfo') or [{}])[0]; m = ii.get('extmetadata') or {}
        lic = strip((m.get('LicenseShortName') or {}).get('value', ''))
        w, h = ii.get('width', 0), ii.get('height', 0)
        if ii.get('mime') not in ('image/jpeg', 'image/png') or not OK.match(lic) or w < 1000 or w < h * 1.15: continue
        t = pg['title'].lower()
        if any(b in t for b in ('map', 'logo', 'diagram', 'plan', 'inscription', 'stamp', 'poster', 'screenshot', 'coin')): continue
        out.append({'title': pg['title'], 'thumb': ii.get('thumburl'), 'page': ii.get('descriptionurl'), 'w': w, 'h': h, 'license': lic,
                    'artist': strip((m.get('Artist') or {}).get('value', ''))[:120] or 'Unknown', 'licence_url': (m.get('LicenseUrl') or {}).get('value', '')})
    return out
res = {}
for p in places:
    name = re.sub(r'\s*\(.*\)', '', p['name']).strip()
    alt = re.search(r'\(([^)]+)\)', p['name'])
    cands = []
    for q in [f'"{name}"', name] + ([alt.group(1)] if alt else []):
        try: cands += [c for c in search(q) if c['title'] not in {x['title'] for x in cands}]
        except Exception as e: print('search fail', p['id'], q, e)
        if len(cands) >= 3: break
        time.sleep(1)
    keep = []
    for i, c in enumerate(cands[:3], 1):
        try:
            open(f'photos-out/{p["id"]}-{i}.jpg', 'wb').write(get(c['thumb'])); c['file'] = f'{p["id"]}-{i}.jpg'; keep.append(c)
        except Exception as e: print('download fail', p['id'], e)
        time.sleep(0.5)
    res[p['id']] = {'name': p['name'], 'candidates': keep}
    print(p['id'], len(keep))
json.dump(res, open('photos-out/candidates.json', 'w'), indent=1, ensure_ascii=False)
print('places with photos:', sum(1 for v in res.values() if v['candidates']), '/', len(res))
