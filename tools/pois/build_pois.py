"""Builds ComeOff's own stops data: fuel, food, viewpoints, waterfalls, bike shops and stays for South India,
from OpenStreetMap (Geofabrik's southern-zone extract), cut into 0.25 degree tiles the app loads along a route.

Input:  a GeoJSON-sequence file from `osmium export` (points and areas)
Output: out/pois/<iy>_<ix>.json  where iy=floor(lat*4), ix=floor(lon*4)
        each row: [lat, lon, kind, name, opening_hours, cuisine, brand]
        kind: f=fuel  c=cafe  r=restaurant  q=fast food  v=viewpoint  w=waterfall  m=bike shop  s=stay
"""
import json, sys, os, math, collections

KIND = {('amenity', 'fuel'): 'f', ('amenity', 'cafe'): 'c', ('amenity', 'restaurant'): 'r', ('amenity', 'fast_food'): 'q',
        ('tourism', 'viewpoint'): 'v', ('waterway', 'waterfall'): 'w', ('shop', 'motorcycle'): 'm',
        ('tourism', 'hotel'): 's', ('tourism', 'guest_house'): 's', ('tourism', 'hostel'): 's', ('tourism', 'motel'): 's', ('tourism', 'camp_site'): 's'}

def centre(g):
    t = g['type']; c = g['coordinates']
    if t == 'Point': return c[1], c[0]
    ring = c[0] if t == 'Polygon' else c[0][0] if t == 'MultiPolygon' else c
    if t == 'LineString': ring = c
    xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
    return sum(ys) / len(ys), sum(xs) / len(xs)

def main(src, outdir):
    tiles = collections.defaultdict(list); seen = set(); counts = collections.Counter()
    with open(src, encoding='utf-8') as f:
        for line in f:
            line = line.strip().lstrip('\x1e')
            if not line: continue
            try: ft = json.loads(line)
            except Exception: continue
            p = ft.get('properties') or {}
            k = next((v for (key, val), v in KIND.items() if p.get(key) == val), None)
            if not k: continue
            name = (p.get('name:en') or p.get('name') or '').strip()
            if k in 'crqs' and not name: continue          # unnamed eateries and stays aren't useful as stops
            try: lat, lon = centre(ft['geometry'])
            except Exception: continue
            key = (k, name, round(lat, 4), round(lon, 4))
            if key in seen: continue
            seen.add(key); counts[k] += 1
            row = [round(lat, 5), round(lon, 5), k, name[:60], (p.get('opening_hours') or '')[:60], (p.get('cuisine') or '')[:30], (p.get('brand') or '')[:30]]
            while row and row[-1] == '': row.pop()
            tiles[f'{math.floor(lat * 4)}_{math.floor(lon * 4)}'].append(row)
    os.makedirs(outdir, exist_ok=True)
    for t, rows in tiles.items():
        json.dump(rows, open(os.path.join(outdir, t + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump({'tiles': len(tiles), 'counts': counts, 'build': os.environ.get('BUILD', '')}, open(os.path.join(outdir, 'index.json'), 'w'))
    print(len(tiles), 'tiles', dict(counts))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
