"""Route every new ride from MG Road through its via points with the public OSRM server and report distance,
time and how far the destination point is from the nearest road. Also looks up a few names in Nominatim."""
import json, time, urllib.parse, urllib.request
UA = {'User-Agent': 'ComeOff ride planner (https://comeoff.in, gautamr2310 on GitHub)'}
def get(u):
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read())
d = json.load(open('tools/rides/additions-2026-12.json'))
START = (12.9756, 77.6067)
for r in d['rides']:
    for i, rt in enumerate(r['routes']):
        pts = [START] + [(v[1], v[2]) for v in rt['via']] + [(r['lat'], r['lon'])]
        u = 'https://router.project-osrm.org/route/v1/driving/' + ';'.join(f'{lo},{la}' for la, lo in pts) + '?overview=false'
        try:
            j = get(u); ro = j['routes'][0]; snap = j['waypoints'][-1]
            print('ROUTE', json.dumps({'id': r['id'], 'route': i, 'km': round(ro['distance'] / 1000), 'h': round(ro['duration'] / 3600, 1), 'dest_snap_m': round(snap['distance']), 'snap_road': snap.get('name', '')}))
        except Exception as e:
            print('ROUTE', json.dumps({'id': r['id'], 'route': i, 'error': str(e)}))
        time.sleep(1.5)
for q in ['Male Mahadeshwara Betta', 'Mahadeshwara Hills temple', 'MM Hills Hanur', 'Malai Mahadeswara', 'Shivagange Gangadhareshwara', 'Muthyala Maduvu falls']:
    p = urllib.parse.urlencode({'q': q, 'format': 'jsonv2', 'limit': 2, 'countrycodes': 'in'})
    try: print('GEO', json.dumps({'q': q, 'hits': [(x['lat'], x['lon'], x['display_name'][:90]) for x in get('https://nominatim.openstreetmap.org/search?' + p)]}))
    except Exception as e: print('GEO', q, e)
    time.sleep(1.2)
