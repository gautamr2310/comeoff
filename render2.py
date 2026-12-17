"""ComeOff Instagram renderer, v2 (dark, real photos and real app screens, ComeOff yellow glow).

Usage: python3 render2.py posts.json out_dir --app <main checkout>
posts.json is a list of posts; each has "file" and "kind". Output: 2160x2700 PNG (4:5 at 2x).
Headlines: "title" is "first line|second line"; the second line is drawn grey (two-tone).

Kinds
  ride_place  DEFAULT for ride posts (approved by Gautam 17 Dec 2026). dest_id (or place), kicker, title, sub, hud, optional
              stops: [names] to override the strip. A photo of the actual place from photos/places.json fills the middle, with
              the photographer's credit printed on it, and the route is a plain labelled strip (start, towns, destination).
  ride_photo  photo (id in photos/photos.json), dest_id, route (index, default 0), kicker, title, sub,
              labels: [2 short place names for the near route, from start to destination], shield (e.g. "NH44" or ""),
              hud: {dest, big, tiles: [[LABEL, value] x3], corner}
  ride_map    dest_id, route, kicker, title, sub, hud (same as above). No photo: the real route
              (MG Road, meetup, the route's via towns, destination) drawn glowing on a tilted dark map.
  showcase    pill, title, sub, screens: [2 ids from screens/screens.json], tags: [{k, t, pos: tl|tr|bl|br}] (<=3, t may use | for a line break),
              strip: {title, steps: [{icon, name, val}] x2-4} (optional). Icons: gloves pants jacket helmet clock fuel coffee pin users sos route camera shield sun moon
  fact        kicker, title, text (<=230 chars), source, photo (optional, blurred dark background)
  checklist   kicker, title, sub, items (<=5, each <=42 chars), photo (optional)
  list        kicker, title, sub, rows: [{name, right}] (<=6)
  fact, checklist and list also take "place" (a ride id with a photo): use it whenever one fits.
Every fact must come from the app's data (see PLAYBOOK.md). The renderer prints OVERFLOW when text does not fit.
"""
import asyncio, html, json, math, pathlib, re, sys
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
F = ROOT / 'fonts'
START = ('MG ROAD', 12.9756, 77.6067)   # the app's default "from"

CSS = f"""
@font-face{{font-family:IT;font-weight:500;src:url({F}/inter-tight-latin-500-normal.woff2)}}
@font-face{{font-family:IT;font-weight:600;src:url({F}/inter-tight-latin-600-normal.woff2)}}
@font-face{{font-family:IT;font-weight:700;src:url({F}/inter-tight-latin-700-normal.woff2)}}
@font-face{{font-family:IT;font-weight:800;src:url({F}/inter-tight-latin-800-normal.woff2)}}
@font-face{{font-family:Mono;font-weight:500;src:url({F}/jetbrains-mono-latin-500-normal.woff2)}}
@font-face{{font-family:Mono;font-weight:700;src:url({F}/jetbrains-mono-latin-700-normal.woff2)}}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:1080px;height:1350px;overflow:hidden;background:#09090b;font-family:IT,sans-serif;color:#fff;position:relative}}
.bgdark{{position:absolute;inset:0;background:radial-gradient(ellipse 640px 540px at 560px 760px,rgba(255,184,28,.22),rgba(255,184,28,0) 70%),radial-gradient(ellipse at 50% 0%,#17171b,#09090b 60%)}}
.grid{{position:absolute;inset:0;background-image:linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px);background-size:54px 54px;-webkit-mask-image:radial-gradient(ellipse at 50% 55%,#000 30%,transparent 75%)}}
.logo{{position:absolute;top:46px;right:54px;height:60px}}
.kick{{position:absolute;top:58px;left:60px;font:700 22px Mono;letter-spacing:.14em;color:#ffb81c;max-width:760px;white-space:nowrap;overflow:hidden}}
.pill{{position:absolute;top:56px;left:60px;font:700 19px Mono;letter-spacing:.12em;color:#111;background:#ffb81c;border-radius:40px;padding:9px 18px;box-shadow:0 0 24px rgba(255,184,28,.45);white-space:nowrap}}
.h1{{position:absolute;top:100px;left:56px;width:960px;font:800 96px/0.98 IT;letter-spacing:-.035em}}
.h1 .g{{color:#9a9aa2}}
.sub{{position:absolute;left:60px;width:620px;font:500 29px/1.3 IT;color:#d0d0d6}}
.fit{{overflow:hidden}}
.ph{{position:absolute;left:0;width:1080px;height:1440px;background-position:center;background-size:cover}}
.shade{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(6,7,10,.92) 0%,rgba(6,7,10,.72) 22%,rgba(6,7,10,.05) 38%,rgba(6,7,10,0) 62%,rgba(6,7,10,.55) 82%,rgba(6,7,10,.9) 100%),radial-gradient(ellipse at 55% 55%,rgba(0,0,0,0) 40%,rgba(0,0,0,.55) 100%)}}
svg.fx{{position:absolute;inset:0}}
.lab{{position:absolute;font:700 19px Mono;letter-spacing:.08em;color:#ffe7a8;text-shadow:0 0 12px rgba(255,170,20,.9),0 0 2px #000;white-space:nowrap}}
.shield{{position:absolute;font:700 17px Mono;color:#ffb81c;border:2px solid #ffb81c;border-radius:6px;padding:2px 7px;box-shadow:0 0 12px rgba(255,184,28,.6);background:rgba(0,0,0,.35)}}
.pinlab{{position:absolute;transform:translate(-50%,-100%);font:800 30px IT;letter-spacing:.02em;color:#fff3cf;text-shadow:0 0 18px rgba(255,170,20,1),0 0 4px rgba(255,170,20,1);white-space:nowrap}}
.hud{{position:absolute;left:52px;right:52px;bottom:40px;padding:20px 28px;border-radius:28px;background:rgba(8,8,10,.66);backdrop-filter:blur(12px);border:1.5px solid rgba(255,184,28,.6);box-shadow:0 0 0 1px rgba(255,184,28,.12) inset,0 0 38px rgba(255,170,20,.28)}}
.hud .top{{display:flex;justify-content:space-between;align-items:baseline;gap:20px}}
.hud .t{{font:600 18px Mono;letter-spacing:.12em;color:#ffb81c;white-space:nowrap}}
.hud .dest{{font:800 40px IT;letter-spacing:-.02em;margin-top:2px;white-space:nowrap}}
.hud .big{{font:800 40px IT;color:#ffb81c;letter-spacing:-.02em;text-shadow:0 0 20px rgba(255,170,20,.55);white-space:nowrap}}
.hud .row{{display:grid;grid-template-columns:1fr 1.25fr 1fr;gap:12px;margin-top:14px}}
.hud .c{{border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:9px 14px;background:rgba(255,255,255,.04);overflow:hidden}}
.hud .c b{{display:block;font:600 15px Mono;letter-spacing:.12em;color:#9a9aa2}}
.hud .c span{{display:block;font:700 23px IT;margin-top:2px;white-space:nowrap}}
.phone{{position:absolute;width:350px;height:748px;border-radius:58px;background:#050506;padding:13px;box-shadow:0 0 0 2px #2c2c31,0 0 0 5px #0d0d0f,0 40px 80px rgba(0,0,0,.7),0 0 60px rgba(255,184,28,.18)}}
.phone img{{width:100%;height:100%;border-radius:46px;object-fit:cover;object-position:top;display:block}}
.phone:after{{content:'';position:absolute;top:24px;left:50%;transform:translateX(-50%);width:104px;height:30px;border-radius:20px;background:#000}}
.tag{{position:absolute;font:700 20px/1.25 IT;padding:12px 18px;border-radius:16px;background:rgba(14,14,17,.84);backdrop-filter:blur(8px);border:1.5px solid rgba(255,184,28,.55);box-shadow:0 0 22px rgba(255,184,28,.22);white-space:nowrap}}
.tag small{{display:block;font:600 14px Mono;letter-spacing:.1em;color:#ffb81c;margin-bottom:3px}}
.strip{{position:absolute;left:52px;right:52px;bottom:44px;height:150px;border-radius:26px;background:rgba(12,12,14,.9);border:1.5px solid rgba(255,255,255,.1);padding:20px 34px}}
.strip .t{{font:700 16px Mono;letter-spacing:.14em;color:#8d8d95;white-space:nowrap}}
.steps{{position:relative;display:flex;justify-content:space-between;margin-top:16px}}
.steps:before{{content:'';position:absolute;left:26px;right:26px;top:25px;border-top:3px dotted rgba(255,184,28,.75);filter:drop-shadow(0 0 6px rgba(255,170,20,.9))}}
.st{{position:relative;display:flex;align-items:center;gap:14px;background:#0c0c0e;padding-right:12px}}
.dot{{width:52px;height:52px;border-radius:50%;border:2.5px solid #ffb81c;display:flex;align-items:center;justify-content:center;background:#141416;box-shadow:0 0 16px rgba(255,184,28,.5)}}
.dot svg{{width:28px;height:28px}}
.st b{{display:block;font:800 26px IT;white-space:nowrap}}
.st span{{display:block;font:600 17px Mono;color:#ffb81c;letter-spacing:.04em;white-space:nowrap}}
.mid{{position:absolute;left:60px;right:60px;top:430px;bottom:170px;display:flex;align-items:center}}
.card{{position:relative;width:100%;border-radius:28px;background:rgba(14,14,17,.82);backdrop-filter:blur(10px);border:1.5px solid rgba(255,184,28,.55);box-shadow:0 0 40px rgba(255,170,20,.22);padding:40px 44px}}
.ftext{{font:600 46px/1.3 IT;color:#f2f2f4}}
.src{{margin-top:22px;font:600 18px Mono;letter-spacing:.06em;color:#9a9aa2}}
.item{{display:flex;gap:26px;align-items:center;padding:28px 0;border-bottom:1px solid rgba(255,255,255,.08)}}
.item:last-child{{border-bottom:0}}
.chk{{flex:none;width:52px;height:52px;border-radius:14px;border:2.5px solid #ffb81c;display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px rgba(255,184,28,.5)}}
.item span{{font:700 40px/1.25 IT}}
.rowl{{display:flex;align-items:center;gap:24px;padding:26px 0;border-bottom:1px solid rgba(255,255,255,.08)}}
.rowl:last-child{{border-bottom:0}}
.rowl .n{{flex:1;font:700 42px IT;white-space:nowrap;overflow:hidden}}
.rowl .r{{font:700 30px Mono;color:#ffb81c;white-space:nowrap}}
.pdot{{flex:none;width:18px;height:18px;border-radius:50%;background:#ffb81c;box-shadow:0 0 14px rgba(255,184,28,.9)}}
.foot{{position:absolute;left:0;right:0;bottom:36px;text-align:center;font:600 20px Mono;letter-spacing:.14em;color:#8d8d95}}
"""

ICONS = {
    'gloves': '<path d="M7 21v-7l-2-3V7.5a1.5 1.5 0 0 1 3 0V11M8 6V4.5a1.5 1.5 0 0 1 3 0V11M11 5.5a1.5 1.5 0 0 1 3 0V11M14 6.5a1.5 1.5 0 0 1 3 0V14l-2 3v4"/>',
    'pants': '<path d="M7 3h10l1 18h-4.5L12 10l-1.5 11H6z"/>',
    'jacket': '<path d="M9 3l3 2 3-2 5 3-2 5-2-1v11H8V10l-2 1-2-5z"/><path d="M12 5v15"/>',
    'helmet': '<path d="M4 15a8 8 0 0 1 16-2v4H9l-1 3H5z"/><path d="M12 11h8"/>',
    'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    'fuel': '<path d="M5 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M4 21h12M5 10h10M15 8l3 2v7a1.5 1.5 0 0 0 3 0V9l-3-3"/>',
    'coffee': '<path d="M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM16 10h2a2 2 0 0 1 0 4h-2M8 3v3M12 3v3"/>',
    'pin': '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    'users': '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14a5 5 0 0 1 3.5 6"/>',
    'sos': '<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5v.5"/>',
    'route': '<circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="6" r="2.5"/><path d="M8.5 18H15a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h6.5"/>',
    'camera': '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    'shield': '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4 12H2M22 12h-2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5"/>',
    'moon': '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
}
CHECK = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#ffb81c" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5 9-10"/></svg>'

ROUTE_JS = r"""
let s=7;const R=()=>(s=(s*16807)%2147483647)/2147483647;
const NS='http://www.w3.org/2000/svg';
function el(G,n,a){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);G.appendChild(e);return e}
function route(G,d,w0,w1,y0,y1,fadeEnd,crack){
  const probe=el(G,'path',{d,fill:'none',stroke:'none'});const L=probe.getTotalLength();
  const wAt=y=>y0==y1?w0:w1+(w0-w1)*Math.max(0,Math.min(1,(y-y1)/(y0-y1)));
  const layers=[[3.2,'rgba(255,150,10,.30)','glow'],[1,'#ffb81c','soft'],[1,'#ffc94a',null],[.32,'#fff6d6',null]];
  for(const [m,c,f] of layers){let p0=probe.getPointAtLength(0);
    for(let l=4;l<=L;l+=4){const p=probe.getPointAtLength(l);const t=l/L;const op=fadeEnd?Math.max(0,Math.min(1,(1-t)/0.25)):1;
      el(G,'line',{x1:p0.x,y1:p0.y,x2:p.x,y2:p.y,stroke:c,'stroke-width':wAt(p.y)*m,'stroke-linecap':'round',opacity:op,...(f?{filter:`url(#${f})`}:{})});p0=p;}}
  if(crack===false)return;
  for(let l=10;l<L*(fadeEnd?.8:1);l+=9){if(R()>.56)continue;
    const p=probe.getPointAtLength(l),q=probe.getPointAtLength(Math.min(L,l+2));
    let ang=Math.atan2(q.y-p.y,q.x-p.x)+(R()>.5?1:-1)*(Math.PI/2+(R()-.5)*1.1);
    const w=wAt(p.y);let x=p.x,y=p.y;let pts=`${x},${y}`;const n=2+Math.floor(R()*4);
    for(let i=0;i<n;i++){const len=w*(.5+R()*1.3);ang+=(R()-.5)*1.2;x+=Math.cos(ang)*len;y+=Math.sin(ang)*len*.55;pts+=` ${x.toFixed(1)},${y.toFixed(1)}`}
    const sw=Math.max(.7,w*.08);
    el(G,'polyline',{points:pts,fill:'none',stroke:'rgba(255,160,20,.55)','stroke-width':sw*3,filter:'url(#soft)'});
    el(G,'polyline',{points:pts,fill:'none',stroke:'#ffd36a','stroke-width':sw,'stroke-linejoin':'round'});}
}
function marker(G,x,y,r){el(G,'circle',{cx:x,cy:y,r:r*2.3,fill:'rgba(255,170,20,.45)',filter:'url(#glow)'});el(G,'circle',{cx:x,cy:y,r:r,fill:'#fff6d6',stroke:'#ffb81c','stroke-width':3});}
"""
DEFS = '<defs><filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="10"/></filter><filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.2"/></filter></defs>'


def e(x):
    return html.escape(str(x or ''))


def title(t, top=100, size=96):
    a, _, b = str(t).partition('|')
    return f'<div class="h1" style="top:{top}px;font-size:{size}px">{e(a)}' + (f'<br><span class="g">{e(b)}</span>' if b else '') + '</div>'


def need(p, *keys):
    for k in keys:
        if p.get(k) in (None, '', []):
            raise ValueError(f"{p.get('file')}: missing {k}")


def page(body, extra_js=''):
    logo = f'<img class="logo" src="file://{ROOT}/logo.png">'
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>{body}{logo}<script>{ROUTE_JS}{extra_js}</script></body></html>'


def hud(h):
    tiles = ''.join(f'<div class="c"><b>{e(a)}</b><span class="fitx">{e(b)}</span></div>' for a, b in h['tiles'][:3])
    return (f'<div class="hud"><div class="top"><div class="t">COMEOFF · RIDE PLAN</div><div class="t" style="color:#9a9aa2">{e(h.get("corner", "FROM BANGALORE"))}</div></div>'
            f'<div class="top"><div class="dest fitx">{e(h["dest"])}</div><div class="big fitx">{e(h.get("big", ""))}</div></div><div class="row">{tiles}</div></div>')


def photo_bg(pid, blur=False):
    meta = json.loads((ROOT / 'photos' / 'photos.json').read_text())[pid]
    f = meta['grade'] + (' blur(14px) brightness(.55)' if blur else '')
    img = ROOT / 'photos' / f'{pid}.jpg'
    return meta, f'<div class="ph" style="top:{meta["offset_y"]}px;background-image:url(\'file://{img}\');filter:{f}"></div><div class="shade"></div>'


def ride_points(app, dest_id, ri):
    from pick import app_data
    dests, res = app_data(app)
    d = next(x for x in dests if x['id'] == dest_id)
    r = res.get(dest_id, {})
    pts = [START]
    if r.get('meet'):
        m = r['meet'][0]; pts.append((m[0].split(' (')[0].upper(), m[1], m[2]))
    routes = r.get('routes') or [{}]
    for v in routes[min(ri, len(routes) - 1)].get('via', []):
        pts.append((v[0].split(' (')[0].upper(), v[1], v[2]))
    pts.append((d['name'].upper(), d['lat'], d['lon']))
    # drop points that double back badly (a meetup off to the side) by keeping order by distance from the start
    return pts, dests


def place_bg(p, pid, dim=0, cred_top=958):
    """Photo of the place, faded into black top and bottom, plus its credit line (the licence requires it)."""
    places = json.loads((ROOT / 'photos' / 'places.json').read_text())
    if pid not in places:
        raise ValueError(f"{p['file']}: no place photo for {pid}; pick a ride that has one (see PLAYBOOK.md)")
    m = places[pid]
    if not m.get('own'):
        need({**m, 'file': p['file']}, 'credit', 'licence', 'source')
    bg = (f'<div style="position:absolute;left:0;top:170px;width:1080px;height:960px;background:url(\'file://{ROOT}/photos/places/{pid}.jpg\') {m.get("pos", "50% 50%")}/cover;filter:{m.get("grade", "brightness(.86) contrast(1.1) saturate(.85) sepia(.1)")}"></div>'
          '<div style="position:absolute;inset:0;background:linear-gradient(180deg,#09090b 0,#09090b 170px,rgba(9,9,11,.62) 350px,rgba(9,9,11,0) 520px,rgba(9,9,11,0) 800px,rgba(9,9,11,.78) 1000px,#09090b 1110px)"></div>'
          + (f'<div style="position:absolute;inset:0;background:rgba(9,9,11,{dim})"></div>' if dim else ''))
    cred = '' if m.get('own') else f'<div style="position:absolute;right:60px;top:{cred_top}px;font:500 15px Mono;color:rgba(255,255,255,.8);text-shadow:0 0 5px #000">Photo: {e(m["credit"])}, {e(m["licence"])}, edited</div>'
    return bg, cred


def strip_stops(app, dest_id, ri):
    """MG Road, up to two towns on the way, the destination (names from the app's data)."""
    pts, dests = ride_points(app, dest_id, ri)
    d = next(x for x in dests if x['id'] == dest_id)
    words = lambda t: {w for w in re.findall(r'[a-z]{5,}', t.lower())}
    mid = []
    for nm, la, lo in pts[1:-1]:
        close = math.hypot(la - d['lat'], (lo - d['lon']) * .97) < .035   # right next to the destination: skip
        if not close and not words(nm) & words(d['name']) and nm not in mid:
            mid.append(nm)
    if len(mid) > 2:
        mid = [mid[0], mid[-1]]
    return ['MG Road'] + [x.title() if x.isupper() else x for x in mid] + [d['name'].split(' (')[0]]


def strip_line(stops):
    n = len(stops) - 1
    s = ('<div style="position:absolute;left:80px;right:80px;top:1000px;height:70px"><div style="position:absolute;left:8px;right:8px;top:9px;height:7px;'
         'border-radius:9px;background:#ffc94a;box-shadow:0 0 18px rgba(255,170,20,.95)"></div>')
    for i, t in enumerate(stops):
        x = i / n * 100; last = i == n
        dot = 'left:0' if i == 0 else 'right:0' if last else f'left:calc({x}% - 12px)'
        lab = 'left:0' if i == 0 else 'right:0' if last else f'left:{x}%;transform:translateX(-50%)'
        s += (f'<div style="position:absolute;{dot};top:0;width:25px;height:25px;border-radius:50%;background:{"#ffb81c" if last else "#fff6d6"};border:4px solid {"#fff" if last else "#ffb81c"};box-shadow:0 0 14px rgba(255,170,20,.9)"></div>'
              f'<div class="stop" style="position:absolute;{lab};top:34px;font:700 24px IT;white-space:nowrap;color:{"#ffb81c" if last else "#fff"};text-shadow:0 0 8px #000,0 0 3px #000">{e(t)}</div>')
    return s + '</div>'


def build(p, app):
    k = p['kind']
    if k == 'ride_photo':
        need(p, 'photo', 'title', 'hud')
        meta, bg = photo_bg(p['photo'])
        labs = ''.join(f'<div class="lab" style="left:{x}px;top:{y}px">{e(t)}</div>' for (x, y), t in zip(meta['labels'], p.get('labels', [])))
        sh = f'<div class="shield" style="left:{meta["shield"][0]}px;top:{meta["shield"][1]}px">{e(p["shield"])}</div>' if p.get('shield') else ''
        pin = f'<div class="pinlab" style="left:{meta["pin"][0]}px;top:{meta["pin"][1] - 14}px">{e(p.get("pin") or "")}</div>'
        n, f_ = meta['near'], meta['far']
        js = (f"const G=document.getElementById('routes');route(G,{json.dumps(n['d'])},{n['w0']},{n['w1']},{n['y0']},{n['y1']},true);"
              f"route(G,{json.dumps(f_['d'])},{f_['w0']},{f_['w1']},{f_['y0']},{f_['y1']},false);marker(G,{meta['pin'][0]},{meta['pin'][1]},7);marker(G,{meta['start'][0]},{meta['start'][1]},8);")
        body = (bg + f'<svg class="fx" viewBox="0 0 1080 1350">{DEFS}<g id="routes"></g></svg>'
                + f'<div class="kick">{e(p.get("kicker"))}</div>' + title(p['title']) + f'<div class="sub fit" style="top:318px;width:760px;white-space:nowrap">{e(p.get("sub"))}</div>'
                + pin + labs + sh + hud(p['hud']))
        return page(body, js)
    if k == 'ride_place':
        need(p, 'title', 'hud')
        stops = p.get('stops') or strip_stops(app, p['dest_id'], int(p.get('route', 0)))
        bg, cred = place_bg(p, p.get('place') or p['dest_id'])
        return page(bg + f'<div class="kick">{e(p.get("kicker"))}</div>' + title(p['title']).replace('class="g"', 'class="g" style="color:#c9c9d0"')
                    + f'<div class="sub fit" style="top:318px;width:900px;white-space:nowrap">{e(p.get("sub"))}</div>' + strip_line(stops) + cred + hud(p['hud']))
    if k == 'ride_map':
        need(p, 'dest_id', 'title', 'hud')
        pts, dests = ride_points(app, p['dest_id'], int(p.get('route', 0)))
        lat0 = sum(x[1] for x in pts) / len(pts)
        xy = [((lo - pts[0][2]) * math.cos(math.radians(lat0)), (la - pts[0][1])) for _, la, lo in pts]
        dx, dy = xy[-1]
        ang = math.atan2(dx, dy)   # rotate so the destination is straight "up" (into the distance)
        rot = lambda x, y: (x * math.cos(ang) - y * math.sin(ang), x * math.sin(ang) + y * math.cos(ang))
        rp = [rot(x, y) for x, y in xy]
        others = []
        for d in dests:
            x, y = rot((d['lon'] - pts[0][2]) * math.cos(math.radians(lat0)), d['lat'] - pts[0][1])
            others.append((x, y, d['name']))
        ys = [y for _, y in rp]; xs = [x for x, _ in rp]
        span_y = max(ys) - min(ys) or 1e-6; span_x = max(max(xs) - min(xs), span_y * .35)
        sc = min(700 / span_y, 820 / span_x)
        cx = (max(xs) + min(xs)) / 2
        tox = lambda x: 540 + (x - cx) * sc
        toy = lambda y: 770 - (y - min(ys)) * sc
        P = [(tox(x), toy(y)) for x, y in rp]
        # smooth path through the points
        d = f'M{P[0][0]:.1f} {P[0][1]:.1f}'
        for i in range(1, len(P)):
            p0 = P[i - 2] if i > 1 else P[i - 1]; p1 = P[i - 1]; p2 = P[i]; p3 = P[i + 1] if i + 1 < len(P) else P[i]
            c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6); c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
            d += f' C {c1[0]:.1f} {c1[1]:.1f}, {c2[0]:.1f} {c2[1]:.1f}, {p2[0]:.1f} {p2[1]:.1f}'
        dots = ''
        for x, y, nm in others:
            X, Y = tox(x), toy(y)
            if 40 < X < 1040 and 60 < Y < 800 and not any(nm.upper()[:8] == q[0][:8] or q[0][:8] in nm.upper() for q in pts):
                dots += f'<circle cx="{X:.0f}" cy="{Y:.0f}" r="7" fill="rgba(255,255,255,.3)"/><text x="{X + 16:.0f}" y="{Y + 8:.0f}" font-family="Mono" font-size="24" fill="rgba(255,255,255,.32)">{e(nm)}</text>'
        labels = ''
        for i, ((X, Y), (nm, _, _)) in enumerate(zip(P, pts)):
            if i == len(P) - 1:
                labels += f'<text x="{X:.0f}" y="{Y - 46:.0f}" text-anchor="middle" font-family="IT" font-weight="800" font-size="60" fill="#fff3cf" filter="url(#tglow)">{e(nm)}</text>'
            else:
                side = 1 if (i % 2 == 0) else -1
                labels += (f'<circle cx="{X:.0f}" cy="{Y:.0f}" r="10" fill="#fff6d6" stroke="#ffb81c" stroke-width="4"/>'
                           f'<text x="{X + 30 * side:.0f}" y="{Y + 10:.0f}" text-anchor="{"start" if side > 0 else "end"}" font-family="Mono" font-weight="700" font-size="32" fill="#ffe7a8" filter="url(#tglow)">{e(nm)}</text>')
        defs = DEFS.replace('</defs>', '<filter id="tglow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="5" result="b"/><feFlood flood-color="#ffaa14" flood-opacity=".9"/><feComposite in2="b" operator="in" result="g"/><feMerge><feMergeNode in="g"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>')
        grid = ''.join(f'<line x1="{x}" y1="0" x2="{x}" y2="1000" stroke="rgba(255,255,255,.06)"/>' for x in range(-540, 1700, 90)) + ''.join(f'<line x1="-600" y1="{y}" x2="1700" y2="{y}" stroke="rgba(255,255,255,.06)"/>' for y in range(0, 1000, 90))
        plane = (f'<div style="position:absolute;left:0;top:330px;width:1080px;height:1000px;perspective:1300px;perspective-origin:50% 0%">'
                 f'<svg style="position:absolute;inset:0;transform:rotateX(46deg);transform-origin:50% 100%;overflow:visible" viewBox="0 0 1080 1000" width="1080" height="1000">{defs}{grid}'
                 f'<circle cx="{P[0][0]:.0f}" cy="{P[0][1]:.0f}" r="120" fill="none" stroke="rgba(255,184,28,.18)" stroke-width="2"/><circle cx="{P[0][0]:.0f}" cy="{P[0][1]:.0f}" r="220" fill="none" stroke="rgba(255,184,28,.1)" stroke-width="2"/>'
                 f'{dots}<g id="routes"></g>{labels}</svg></div>')
        js = f"const G=document.getElementById('routes');route(G,{json.dumps(d)},26,26,0,0,false,false);marker(G,{P[-1][0]:.0f},{P[-1][1]:.0f},14);"
        body = ('<div class="bgdark" style="background:radial-gradient(ellipse 700px 420px at 540px 760px,rgba(255,184,28,.16),rgba(255,184,28,0) 70%),radial-gradient(ellipse at 50% 0%,#17171b,#08080a 60%)"></div>'
                + plane + '<div style="position:absolute;inset:0;background:linear-gradient(180deg,#09090b 0%,rgba(9,9,11,.85) 24%,rgba(9,9,11,0) 40%,rgba(9,9,11,0) 76%,rgba(9,9,11,.75) 92%)"></div>'
                + f'<div class="kick">{e(p.get("kicker"))}</div>' + title(p['title']) + f'<div class="sub fit" style="top:318px;width:760px;white-space:nowrap">{e(p.get("sub"))}</div>' + hud(p['hud']))
        return page(body, js)
    if k == 'showcase':
        need(p, 'title', 'screens')
        sc = [ROOT / 'screens' / f'{s}.jpg' for s in p['screens'][:2]]
        for s in sc:
            if not s.exists():
                raise ValueError(f'{p["file"]}: no screen {s.name}')
        pos = {'tl': (44, 520), 'tr': (806, 520), 'bl': (44, 930), 'br': (842, 900)}
        tags = ''.join(f'<div class="tag" style="left:{pos[t.get("pos", "tr")][0]}px;top:{pos[t.get("pos", "tr")][1]}px"><small>{e(t["k"])}</small>{"<br>".join(e(x) for x in str(t["t"]).split("|"))}</div>' for t in p.get('tags', [])[:3])
        strip = ''
        if p.get('strip'):
            steps = ''.join(f'<div class="st"><div class="dot"><svg viewBox="0 0 24 24" fill="none" stroke="#ffb81c" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICONS.get(s.get("icon"), ICONS["pin"])}</svg></div><div><b>{e(s["name"])}</b><span>{e(s.get("val"))}</span></div></div>' for s in p['strip']['steps'][:4])
            strip = f'<div class="strip"><div class="t">{e(p["strip"].get("title"))}</div><div class="steps">{steps}</div></div>'
        phones = f'<div class="phone" style="left:178px;top:470px;transform:rotate(-7deg)"><img src="file://{sc[0]}"></div>'
        if len(sc) > 1:
            phones += f'<div class="phone" style="left:520px;top:430px;transform:rotate(6deg)"><img src="file://{sc[1]}"></div>'
        body = ('<div class="bgdark"></div><div class="grid"></div>' + (f'<div class="pill">{e(p["pill"])}</div>' if p.get('pill') else '')
                + title(p['title'], 122, 92) + f'<div class="sub fit" style="top:330px;width:560px;max-height:120px">{e(p.get("sub"))}</div>' + phones + tags + strip)
        return page(body)
    if k in ('fact', 'checklist', 'list'):
        need(p, 'title')
        bg = '<div class="bgdark"></div><div class="grid"></div>'
        if p.get('photo'):
            _, bg = photo_bg(p['photo'], blur=True)
        cred = ''
        if p.get('place'):   # a place photo behind the post, same treatment as ride_place
            bg, cred = place_bg(p, p['place'], 0 if k == 'fact' else .35, 890 if k == 'fact' else 1282)
        head = f'<div class="kick">{e(p.get("kicker"))}</div>' + title(p['title']) + cred
        if k == 'fact' and p.get('place'):
            need(p, 'text')
            return page(bg + head + f'<div class="card fit" style="position:absolute;left:52px;width:976px;bottom:84px;max-height:350px;padding:28px 36px"><div class="ftext" style="font-size:33px">{e(p["text"])}</div>'
                        + (f'<div class="src" style="margin-top:14px;font-size:16px">SOURCE: {e(p["source"])}</div>' if p.get('source') else '') + '</div><div class="foot">COMEOFF.IN</div>')
        if k == 'fact':
            need(p, 'text')
            src = f'<div class="src">SOURCE: {e(p["source"])}</div>' if p.get('source') else ''
            inner = f'<div class="mid"><div class="card fit" style="max-height:820px"><div class="ftext">{e(p["text"])}</div>{src}</div></div>'
        elif k == 'checklist':
            need(p, 'items')
            items = ''.join(f'<div class="item"><div class="chk">{CHECK}</div><span>{e(i)}</span></div>' for i in p['items'][:5])
            inner = (f'<div class="sub fit" style="top:318px;width:900px">{e(p.get("sub"))}</div>' if p.get('sub') else '') + f'<div class="mid" style="top:400px"><div class="card fit" style="max-height:840px;padding:20px 44px">{items}</div></div>'
        else:
            need(p, 'rows')
            rows = ''.join(f'<div class="rowl"><div class="pdot"></div><div class="n">{e(r["name"])}</div><div class="r">{e(r.get("right"))}</div></div>' for r in p['rows'][:6])
            inner = (f'<div class="sub fit" style="top:318px;width:900px">{e(p.get("sub"))}</div>' if p.get('sub') else '') + f'<div class="mid" style="top:400px"><div class="card fit" style="max-height:840px;padding:16px 44px">{rows}</div></div>'
        return page(bg + head + inner + '<div class="foot">COMEOFF.IN</div>')
    raise ValueError(f'unknown kind {k}')


OVER = """() => { const bad=[];
  for (const n of document.querySelectorAll('.fit,.fitx,.tag,.hud,.card,.strip,.st b,.st span')) {
    const r=n.getBoundingClientRect();
    if (n.scrollWidth>n.clientWidth+2 || n.scrollHeight>n.clientHeight+2 || r.right>1082 || r.bottom>1352 || r.left<-2) bad.push((n.className||n.tagName)+': '+(n.textContent||'').trim().slice(0,40)); }
  for (const n of document.querySelectorAll('.h1')) { const fs=parseFloat(getComputedStyle(n).fontSize); if (n.getBoundingClientRect().height>fs*2.15) bad.push('headline wraps past 2 lines: '+n.textContent.trim().slice(0,40)); }
  const st=[...document.querySelectorAll('.stop')].map(n=>[n.getBoundingClientRect(),n.textContent]);
  for (let i=1;i<st.length;i++) if (st[i][0].left<st[i-1][0].right+14) bad.push('route strip names collide: '+st[i-1][1]+' / '+st[i][1]+' (set shorter "stops")');
  return bad; }"""


async def main(spec, out, app):
    posts = json.loads(pathlib.Path(spec).read_text())
    out = pathlib.Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    docs = [(p['file'], build(p, app)) for p in posts]
    async with async_playwright() as pw:
        exe = next((x for x in ['/usr/bin/google-chrome', '/usr/bin/chromium'] if pathlib.Path(x).exists()), None)
        kw = {'executable_path': exe} if exe else {}
        b = await pw.chromium.launch(args=['--allow-file-access-from-files'], **kw)
        pg = await b.new_page(viewport={'width': 1080, 'height': 1350}, device_scale_factor=2)
        for name, doc in docs:
            f = out / f'_{name}.html'; f.write_text(doc)
            await pg.goto(f'file://{f}'); await pg.evaluate('document.fonts.ready'); await pg.wait_for_timeout(500)
            bad = await pg.evaluate(OVER)
            await pg.screenshot(path=str(out / f'{name}.png')); f.unlink()
            print(('OVERFLOW ' + name + ' ' + json.dumps(bad)) if bad else ('ok ' + name))
        await b.close()

if __name__ == '__main__':
    a = sys.argv[1:]
    app = a[a.index('--app') + 1] if '--app' in a else str(ROOT.parent / 'app')
    asyncio.run(main(a[0], a[1], app))
