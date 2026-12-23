# One-off: route shapes for a map reel (same routing service and via points as the app).
import json, time, urllib.request
C = (12.9756, 77.6067)
R = {"nandi": [(13.2468,77.7116),(13.3702,77.6835)], "avalabetta": [(13.24835,77.71344),(13.58601,77.79205),(13.5775,77.6727)],
     "devarayanadurga": [(13.097,77.393),(13.238,77.237),(13.293,77.226),(13.3753,77.2108)], "shivagange": [(13.0953,77.39636),(13.22743,77.24254),(13.1718,77.2231)],
     "antargange": [(13.0707,77.7982),(13.1453,78.1486)], "skandagiri": [(13.24835,77.71344),(13.39338,77.74052),(13.42455,77.69917),(13.4241,77.6911)]}
for rid, pts in R.items():
    u = "https://router.project-osrm.org/route/v1/driving/" + ";".join("%f,%f" % (p[1], p[0]) for p in [C] + pts) + "?overview=simplified&geometries=geojson"
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "ComeOff ride planner (comeoff.in)"}), timeout=60))["routes"][0]
        co = [[round(x, 4), round(y, 4)] for x, y in r["geometry"]["coordinates"]]
        print("RTE| " + json.dumps({"id": rid, "km": round(r["distance"] / 1000, 1), "min": round(r["duration"] / 60), "co": co}, separators=(",", ":")), flush=True)
    except Exception as e:
        print("RTE| " + json.dumps({"id": rid, "err": str(e)}), flush=True)
    time.sleep(2)
