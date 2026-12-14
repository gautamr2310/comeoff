"""Look up places in OpenStreetMap (Nominatim) for ComeOff ride data. Reads tools/geocode/queries.json
(a list of search strings), prints one JSON line per query with the top matches inside south India.
Follows the Nominatim usage policy: one request a second, an identifying User-Agent."""
import json, time, urllib.parse, urllib.request
Q = json.load(open('tools/geocode/queries.json'))
UA = {'User-Agent': 'ComeOff ride planner (https://comeoff.in, gautamr2310 on GitHub)'}
for q in Q:
    p = urllib.parse.urlencode({'q': q, 'format': 'jsonv2', 'limit': 3, 'countrycodes': 'in', 'viewbox': '75.0,15.0,80.0,10.8', 'bounded': 1})
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request('https://nominatim.openstreetmap.org/search?' + p, headers=UA), timeout=30).read())
        out = [{'lat': round(float(x['lat']), 5), 'lon': round(float(x['lon']), 5), 'type': x.get('category', '') + '/' + x.get('type', ''), 'name': x.get('display_name', '')[:110]} for x in r]
    except Exception as e:
        out = [{'error': str(e)}]
    print('GEO', json.dumps({'q': q, 'hits': out}, ensure_ascii=False))
    time.sleep(1.2)
