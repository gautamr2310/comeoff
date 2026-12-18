"""Second pass for places with no photo: Wikidata P18, Commons geosearch near the coordinates,
relaxed Commons text search, then Openverse. Free licences only. Writes photos-more/."""
import json, os, re, time, urllib.parse, urllib.request, html, sys
UA = 'ComeOffPlacePhotos/1.1 (https://comeoff.in/support.html)'
CAPI = 'https://commons.wikimedia.org/w/api.php'
OK = re.compile(r'^(cc0|cc-by(-sa)?-[0-9.]+|cc by(-sa)? [0-9.]+|public domain|pd|cc-zero|attribution)', re.I)
BAD = ('map', 'logo', 'diagram', 'inscription', 'stamp', 'poster', 'screenshot', 'coin', 'sign', 'board', 'selfie', 'menu')
os.makedirs('photos-third', exist_ok=True)
places = {p['id']: p for p in json.load(open('www/rides/data.json'))['places']}
done = json.load(open('photos-out/candidates.json'))
Q = {'ooty': ['Ooty lake', 'Udhagamandalam', 'Doddabetta'], 'pearlvalley': ['Muthyala Maduvu', 'Muthyalamaduvu falls', 'Pearl Valley Anekal'], 'ambajidurga': ['Ambajidurga', 'Ambaji Durga hill', 'Kaivara hill Chintamani'], 'avathi': ['Avathi lake', 'Avati betta', 'Avathi Devanahalli'], 'huttaridurga': ['Huttaridurga', 'Huttari Durga', 'Uttari betta']}
todo = list(Q)
log = []
def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=40) as r: return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and i < tries - 1: time.sleep(8 * (i + 1)); continue
            raise
def strip(s): return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()
def info(titles):
    p = {'action': 'query', 'format': 'json', 'titles': '|'.join(titles), 'prop': 'imageinfo', 'iiprop': 'url|size|extmetadata|mime', 'iiurlwidth': 900}
    d = json.loads(get(CAPI + '?' + urllib.parse.urlencode(p)))
    out = []
    for pg in (d.get('query') or {}).get('pages', {}).values():
        ii = (pg.get('imageinfo') or [{}])[0]; m = ii.get('extmetadata') or {}
        lic = strip((m.get('LicenseShortName') or {}).get('value', ''))
        w, h = ii.get('width', 0), ii.get('height', 0)
        why = None
        if ii.get('mime') not in ('image/jpeg', 'image/png'): why = 'type'
        elif not OK.match(lic): why = 'licence ' + lic
        elif w < 800: why = 'small'
        elif any(b in pg['title'].lower() for b in BAD): why = 'title'
        if why: continue
        out.append({'src': 'commons', 'title': pg['title'], 'thumb': ii.get('thumburl'), 'page': ii.get('descriptionurl'), 'w': w, 'h': h,
                    'license': lic, 'artist': strip((m.get('Artist') or {}).get('value', ''))[:120] or 'Unknown'})
    return out
def wikidata(name):
    q = json.loads(get('https://www.wikidata.org/w/api.php?' + urllib.parse.urlencode({'action': 'wbsearchentities', 'search': name, 'language': 'en', 'format': 'json', 'limit': 3})))
    ids = [s['id'] for s in q.get('search', [])]
    if not ids: return []
    e = json.loads(get('https://www.wikidata.org/w/api.php?' + urllib.parse.urlencode({'action': 'wbgetentities', 'ids': '|'.join(ids), 'props': 'claims', 'format': 'json'})))
    files = []
    for ent in e.get('entities', {}).values():
        for c in ent.get('claims', {}).get('P18', []):
            v = c['mainsnak'].get('datavalue', {}).get('value')
            if v: files.append('File:' + v)
    return info(files[:5]) if files else []
def geo(lat, lon):
    p = {'action': 'query', 'format': 'json', 'list': 'geosearch', 'gscoord': f'{lat}|{lon}', 'gsradius': 3000, 'gsnamespace': 6, 'gslimit': 40}
    d = json.loads(get(CAPI + '?' + urllib.parse.urlencode(p)))
    t = [g['title'] for g in d.get('query', {}).get('geosearch', [])]
    out = []
    for i in range(0, len(t), 20): out += info(t[i:i+20])
    return out
def csearch(q):
    p = {'action': 'query', 'format': 'json', 'list': 'search', 'srnamespace': 6, 'srlimit': 30, 'srsearch': q + ' filetype:bitmap'}
    d = json.loads(get(CAPI + '?' + urllib.parse.urlencode(p)))
    t = [s['title'] for s in d.get('query', {}).get('search', [])]
    out = []
    for i in range(0, len(t), 20): out += info(t[i:i+20])
    return out
def openverse(q):
    d = json.loads(get('https://api.openverse.org/v1/images/?' + urllib.parse.urlencode({'q': q, 'license_type': 'all', 'page_size': 20, 'mature': 'false'})))
    out = []
    for r in d.get('results', []):
        if (r.get('width') or 0) < 800: continue
        if r.get('license') not in ('cc0', 'pdm', 'by', 'by-sa'): continue
        out.append({'src': 'openverse:' + (r.get('source') or ''), 'title': r.get('title') or '', 'thumb': r.get('url'), 'page': r.get('foreign_landing_url'),
                    'w': r.get('width'), 'h': r.get('height'), 'license': ('CC ' + r['license'].upper() + ' ' + (r.get('license_version') or '')).strip().replace('CC PDM', 'Public domain mark').replace('CC CC0', 'CC0'),
                    'artist': (r.get('creator') or 'Unknown')[:120]})
    return out
res = {}
for k in todo:
    p = places[k]; name = re.sub(r'\s*\(.*\)', '', p['name']).split(',')[0].split(' and ')[0].strip()
    seen, cands, why = set(), [], []
    steps = [('geo', lambda: geo(p['lat'], p['lon']))] + [(f'c:{q}', (lambda q=q: csearch(q))) for q in Q[k]] + [(f'o:{q}', (lambda q=q: openverse(q))) for q in Q[k]]
    for label, fn in steps:
        try:
            got = fn()
        except Exception as e:
            why.append(f'{label} error {e}'); got = []
        n = 0
        for c in got:
            if c['thumb'] and c['title'] not in seen: seen.add(c['title']); c['via'] = label; cands.append(c); n += 1
        why.append(f'{label}:{n}')
        time.sleep(1.5)
        if len(cands) >= 10: break
    keep = []
    for c in cands[:10]:
        f = f'{k}-{len(keep)+1}.jpg'
        try:
            open('photos-third/' + f, 'wb').write(get(c['thumb'])); c['file'] = f; keep.append(c)
        except Exception as e: why.append(f'dl {e}')
        time.sleep(2)
    res[k] = {'name': p['name'], 'candidates': keep, 'log': why}
    print(k, len(keep), ' '.join(why), flush=True)
json.dump(res, open('photos-third/candidates.json', 'w'), indent=1, ensure_ascii=False)
