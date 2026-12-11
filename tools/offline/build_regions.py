"""Builds one offline-map region (GeoJSON) per ride: a corridor along every route option riders use,
plus a wider circle around the destination for exploring. Runs in GitHub Actions, where the public
OSRM server is reachable; falls back to straight lines between the via towns if a route can't be fetched.

Output: tools/offline/regions/<ride id>.geojson and tools/offline/regions/zooms.json
"""
import json, math, os, sys, time, urllib.request
from shapely.geometry import LineString, Point, mapping
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'regions')
CENTRE = (12.9756, 77.6067)          # MG Road, where every route starts
ROUTE_BUF_KM = 4                     # map either side of the road
DEST_BUF_KM = 10                     # exploring around the destination
STAY_BUF_KM = 18                     # overnight trips: roam further

def km_to_deg(km, lat):
    # buffer in degrees; use the larger of the lat/lon scale so the corridor is never too thin
    return km / (111.32 * math.cos(math.radians(lat)))

def osrm(points):
    coords = ';'.join(f'{lon:.5f},{lat:.5f}' for lat, lon in points)
    url = f'https://router.project-osrm.org/route/v1/driving/{coords}?overview=simplified&geometries=geojson'
    req = urllib.request.Request(url, headers={'User-Agent': 'ComeOff offline map builder (github.com/gautamr2310/comeoff)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    return [(c[1], c[0]) for c in data['routes'][0]['geometry']['coordinates']], data['routes'][0]['distance'] / 1000

def main():
    rides = json.load(open(os.path.join(HERE, 'rides.json')))
    os.makedirs(OUT, exist_ok=True)
    zooms = {}
    for ride in rides:
        dest = (ride['lat'], ride['lon'])
        shapes, longest = [], 0
        for via in ride['routes']:
            pts = [CENTRE] + [tuple(v) for v in via] + [dest]
            try:
                line, km = osrm(pts)
                time.sleep(1.1)              # be polite to the public demo server
            except Exception as e:
                print(f'  {ride["id"]}: OSRM failed ({e}); using straight lines', file=sys.stderr)
                line, km = pts, 0
                for a, b in zip(pts, pts[1:]):
                    km += math.dist(a, b) * 111
            longest = max(longest, km)
            shapes.append(LineString([(lon, lat) for lat, lon in line]).buffer(km_to_deg(ROUTE_BUF_KM, dest[0]), resolution=4))
        r_dest = STAY_BUF_KM if ride.get('stay', 0) >= 8 else DEST_BUF_KM
        shapes.append(Point(dest[1], dest[0]).buffer(km_to_deg(r_dest, dest[0]), resolution=16))
        region = unary_union(shapes).simplify(0.003)
        json.dump({'type': 'Feature', 'properties': {'id': ride['id']}, 'geometry': mapping(region)},
                  open(os.path.join(OUT, ride['id'] + '.geojson'), 'w'))
        # full street detail (z15) for day rides; long trips stop at z14 to keep the download small
        zooms[ride['id']] = 15 if longest < 230 else 14
        print(f'{ride["id"]}: {len(ride["routes"])} route(s), longest {longest:.0f} km, z{zooms[ride["id"]]}')
    json.dump(zooms, open(os.path.join(OUT, 'zooms.json'), 'w'), indent=1)

if __name__ == '__main__':
    main()
