# One-off: look up map coordinates for food stops on OpenStreetMap (Nominatim), 1 request a second.
import json, time, urllib.parse, urllib.request
Q = ["Malgudi Mylari Mane, Nelamangala","Yentaganahalli, Nelamangala","Hotel Mayura, Bellur Cross","Bellur Cross, Nagamangala",
"Hotel Guru, Bidadi","Kenchanakuppe, Bidadi","Bidadi","Janardhana Hotel, Ramanagara","Ramanagara","Kadambam, Channapatna","Channapatna",
"Vinayaka Mylari, Mysuru","Gayathri Tiffin Room, Mysuru","Shri Krishna Inn, Shoolagiri","Shoolagiri","Murugan Idli Shop, Krishnagiri",
"Krishnagiri Toll Plaza","Bimmapalli, Krishnagiri","A2B, Thoppur","Adyar Ananda Bhavan, Thoppur","Thoppur, Dharmapuri","Saravana Bhavan, Salem",
"Kondalampatti, Salem","Anand Dum Biryani, Hoskote","Hoskote Toll Plaza","Hoskote","Meenakshi Bhavan, Shivamogga","Shivamogga",
"Coorg Cuisine, Madikeri","Taste of Coorg, Madikeri","Madikeri Fort","Town Canteen, Chikkamagaluru","Chikkamagaluru",
"Jubilee Restaurant, Sulthan Bathery","Sulthan Bathery","1980's A Nostalgic Restaurant, Kalpetta","Kalpetta","Mango Tree, Hampi","Hampi",
"Pai Hotel, Gokarna","Gokarna","Saravana Bhavan, Munnar","Rapsy Restaurant, Munnar","Munnar","Hyderabad Biryani House, Ooty","Ooty",
"Hogenakkal Falls","Sri Satyanarayana Hotel, Someshwara","Someshwara, Hebri","Preethi Canteen, Birur","Pavithra Idli Hotel, Kyathsandra",
"Shivalli Restaurant, Channapatna","Maddur Tiffanys, Maddur"]
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ComeOff ride planner (comeoff.in)", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)
for q in Q:
    out = []
    try:
        for h in get("https://nominatim.openstreetmap.org/search?format=jsonv2&limit=3&countrycodes=in&q=" + urllib.parse.quote(q)):
            out.append("N %s [%s] %.5f,%.5f" % (h.get("display_name", "")[:70], h.get("type", ""), float(h["lat"]), float(h["lon"])))
    except Exception as e:
        out.append("N error %s" % e)
    time.sleep(1.2)
    try:
        for f in get("https://photon.komoot.io/api/?limit=2&lang=en&lat=12.97&lon=77.59&q=" + urllib.parse.quote(q)).get("features", []):
            p, c = f["properties"], f["geometry"]["coordinates"]
            out.append("P %s [%s; %s] %.5f,%.5f" % (p.get("name", "?")[:40], p.get("osm_value", ""), (p.get("city") or p.get("county") or "")[:20], c[1], c[0]))
    except Exception as e:
        out.append("P error %s" % e)
    time.sleep(1.2)
    print("GEO| " + q + " => " + " | ".join(out), flush=True)
