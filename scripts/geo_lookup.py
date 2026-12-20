# One-off check: which new food stops sit within 3 km of the routes the app draws (same routing service as the app).
import json, math, time, urllib.request
C = (12.9756, 77.6067)
RIDES = {"agumbe":(13.503,75.095),"antargange":(13.145,78.149),"chikmagalur":(13.391,75.721),"coorg":(12.424,75.738),"devarayanadurga":(13.375,77.211),
"gokarna":(14.548,74.319),"hampi":(15.335,76.460),"hogenakkal":(12.119,77.775),"horsley":(13.660,78.398),"jog":(14.227,74.792),"kodaikanal":(10.238,77.489),
"munnar":(10.089,77.060),"ooty":(11.410,76.695),"ramanagara":(12.740,77.296),"sakleshpur":(12.944,75.785),"srirangapatna":(12.422,76.681),"wayanad":(11.609,76.083),"yercaud":(11.775,78.209)}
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
    u = "https://router.project-osrm.org/route/v1/driving/%f,%f;%f,%f?overview=full&geometries=geojson" % (C[1], C[0], d[1], d[0])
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
