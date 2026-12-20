# One-off check: which new food stops sit within 3 km of the routes the app draws (same routing service as the app).
import json, math, time, urllib.request
C = (12.9756, 77.6067)
RIDES = {'agumbe': (13.503, 75.095), 'badami': (15.918, 75.684), 'chikmagalur': (13.391, 75.721), 'jog': (14.227, 74.792), 'kodaikanal': (10.238, 77.489), 'kollihills': (11.279, 78.332), 'pondicherry': (11.942, 79.808), 'sakleshpur': (12.944, 75.785), 'shravanabelagola': (12.857, 76.487), 'valparai': (10.327, 76.955), 'yelagiri': (12.578, 78.641), 'yercaud': (11.775, 78.209)}
VIA = {'agumbe': [(13.3379, 77.1173), (13.256, 76.477), (13.553, 76.011), (13.9299, 75.5681), (13.688, 75.244)], 'badami': [(13.3379, 77.1173), (14.2505, 76.423), (14.8959, 76.3901), (15.2505, 76.3615), (15.7572, 76.1907), (15.733, 75.9641)], 'chikmagalur': [(13.097, 77.393), (13.023, 77.0284), (12.905, 76.388), (13.0072, 76.0962), (13.165, 75.865)], 'jog': [(13.3379, 77.1173), (13.256, 76.477), (13.553, 76.011), (13.9299, 75.5681), (14.1667, 75.0333)], 'kodaikanal': [(12.5266, 78.215), (12.1277, 78.158), (11.6643, 78.146), (10.9601, 78.0766), (10.3624, 77.9695), (10.164, 77.759)], 'kollihills': [(12.7409, 77.8253), (12.3745, 78.0548), (11.6719, 78.1274), (11.4339, 78.1973), (11.3273, 78.3178)], 'pondicherry': [(12.7409, 77.8253), (12.5266, 78.215), (12.9165, 79.1325), (12.905, 79.319), (12.504, 79.62), (12.234, 79.655)], 'sakleshpur': [(13.097, 77.393), (13.023, 77.0284), (12.905, 76.388), (13.0072, 76.0962)], 'shravanabelagola': [(13.097, 77.393), (13.023, 77.0284), (12.9533, 76.5807)], 'valparai': [(12.5266, 78.215), (11.6643, 78.146), (11.341, 77.7172), (10.6589, 77.0089)], 'yelagiri': [(12.7409, 77.8253), (12.5266, 78.215), (12.682, 78.62)], 'yercaud': [(12.7409, 77.8253), (12.5266, 78.215), (12.1277, 78.158), (11.6643, 78.146)]}
G = {"Pavithra":(13.31469,77.14638),"Preethi":(13.60121,75.97004),"Anand":(13.0624,77.7730),"Malgudi":(13.05819,77.34965),"Mayura":(12.96329,76.76204),
"Guru":(12.8050,77.3950),"Janardhan":(12.72528,77.28048),"Shivalli":(12.63917,77.14061),"Kadambam":(12.6530,77.2042),"Mylari":(12.30856,76.66554),
"GTR":(12.28835,76.64951),"KrishnaInn":(12.66608,78.00360),"Murugan":(12.55565,78.18821),"A2BThoppur":(11.94195,78.04966),"Meenakshi":(13.93352,75.58250),
"SSBSalem?":(11.6328,78.1273),"SSBOmalur?":(11.71902,78.07404)}
OWN = {"coorg":{"CoorgCuisine":(12.42216,75.74073),"TasteOfCoorg":(12.4240,75.7370)},"chikmagalur":{"TownCanteen":(13.33372,75.77347)},
"wayanad":{"Jubilee":(11.66252,76.25437),"1980s":(11.61028,76.08281)},"hampi":{"MangoTree":(15.30840,76.47440)},"gokarna":{"Pai":(14.54346,74.31997)},
"munnar":{"SB":(10.08721,77.05968),"Rapsy":(10.08804,77.06033)},"ooty":{"HBH":(11.4105,76.7010)},"hogenakkal":{"Fish":(12.11842,77.77586)},"agumbe":{"Satyanarayana?":(13.49077,75.06753)}}
def km(a, b):
    kx = math.cos(math.radians(a[0])) * 111.32
    return math.hypot((a[1]-b[1])*kx, (a[0]-b[0])*110.57)
def off(coords, p):
    best, bi = 1e9, 0
    for i, c in enumerate(coords):
        d = km(p, (c[1], c[0]))
        if d < best: best, bi = d, i
    return best, bi
for rid, d in RIDES.items():
    u = "https://router.project-osrm.org/route/v1/driving/" + ";".join("%f,%f" % (p[1], p[0]) for p in [C] + VIA.get(rid, []) + [d]) + "?overview=full&geometries=geojson"
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "ComeOff ride planner (comeoff.in)"})
        r = json.load(urllib.request.urlopen(req, timeout=60))["routes"][0]
    except Exception as e:
        print("RT| %s error %s" % (rid, e), flush=True); time.sleep(3); continue
    co = r["geometry"]["coordinates"]; n = len(co)
    on = []
    for name, p in G.items():
        o, i = off(co, p)
        if o < 6: on.append("%s %.1fkm@%d%%%s" % (name, o, 100*i//n, "" if o < 3 else " MISS"))
    own = ["%s off %.1f dest %.1f" % (nm, off(co, p)[0], km(p, d)) for nm, p in OWN.get(rid, {}).items()]
    print("RT| %s %dkm | %s || own: %s" % (rid, r["distance"]//1000, ", ".join(on), ", ".join(own)), flush=True)
    time.sleep(2)
