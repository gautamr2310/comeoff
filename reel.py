"""ComeOff daily reel: one ride per reel. 1080x1920, 30 fps.

  python3 reel.py next                      -> id of the next ride in queue.json that is not in posted.json
  python3 reel.py plan <id>                 -> JSON: the ride's facts, the scenes, and a draft voice-over line per scene
  python3 reel.py still <id> <scene> <t> out.png
  python3 reel.py audio <workdir> scene=generation_id ... results.json ...  -> downloads each scene's voice-over as <workdir>/<scene>.mp3
  python3 reel.py render <id> <workdir>     -> needs <workdir>/<scene>.mp3 for every scene in the plan;
                                               writes <workdir>/comeoff-<id>.mp4, caption.txt and frames.jpg
  python3 reel.py posted <id> <buffer_post_id>  -> appends to posted.json

Every fact on screen comes from rides.json (exported from the app's database) and routes.jsonl (the app's routing).
"""
import json, math, os, re, subprocess, sys, datetime
import cairocffi as cairo
import numpy as np
from PIL import Image

W, H, FPS = 1080, 1920, 30
BG, LAND, LINE = (0.039, 0.039, 0.059), (0.082, 0.082, 0.114), (0.23, 0.23, 0.29)
CYAN, CREAM, MUTE, YEL, RED, CARD = (0, 0.894, 0.902), (0.996, 0.961, 0.855), (0.62, 0.61, 0.57), (1, 0.824, 0.29), (1, 0.42, 0.34), (0.09, 0.09, 0.125)
HERE = os.path.dirname(os.path.abspath(__file__))
STATES = json.load(open(HERE + '/states.json'))
RIDES = json.load(open(HERE + '/rides.json'))
ROUTES = {}
for _l in open(HERE + '/routes.jsonl'):
    _d = json.loads(_l); ROUTES[_d['id']] = _d
CITY = (12.9756, 77.6067)
BASE_TOWNS = [('Tumakuru', 13.34, 77.10), ('Kolar', 13.136, 78.13), ('Chikkaballapur', 13.435, 77.73), ('Mysuru', 12.30, 76.65), ('Hosur', 12.74, 77.83), ('Hassan', 13.005, 76.10),
              ('Ramanagara', 12.72, 77.28), ('Krishnagiri', 12.52, 78.21), ('Salem', 11.66, 78.15), ('Chitradurga', 14.23, 76.40), ('Anantapur', 14.68, 77.60), ('Vellore', 12.92, 79.13)]
SLAB = [('KARNATAKA', 13.62, 77.0), ('ANDHRA PRADESH', 13.86, 78.0), ('TAMIL NADU', 12.62, 78.02), ('KERALA', 10.6, 76.5), ('GOA', 15.35, 74.1), ('TELANGANA', 17.3, 78.6), ('MAHARASHTRA', 17.6, 75.3)]
MAPC = (540, 800)
COS = math.cos(math.radians(13.1))
OVER = (13.2, 77.62, 800.0)
T_HOLD, T_DOCK, T_ROUTE = 1.95, 2.45, 2.5
PW, PH = 800, 600

def ease(t): t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
def lerp(a, b, t): return a + (b - a) * t
def cam_for(rid):
    co = ROUTES[rid]['co']; xs = [c[0] for c in co]; ys = [c[1] for c in co]
    dlon, dlat = max(xs) - min(xs), max(ys) - min(ys)
    s = min(760 / max(dlon * COS, 1e-6), 520 / max(dlat, 1e-6), 2300)
    return ((max(ys) + min(ys)) / 2, (max(xs) + min(xs)) / 2, s)
def proj(cam, lat, lon): return (MAPC[0] + (lon - cam[1]) * cam[2] * COS, MAPC[1] - (lat - cam[0]) * cam[2])
def cam_mix(a, b, t):
    t = ease(t); return (lerp(a[0], b[0], t), lerp(a[1], b[1], t), math.exp(lerp(math.log(a[2]), math.log(b[2]), t)))

LOGO = cairo.ImageSurface.create_from_png(HERE + '/logo.png')
_PH = {}
def photo_for(rid):
    if rid not in _PH:
        im = Image.open(HERE + '/photos/%s-l.webp' % rid).convert('RGB').resize((PW, PH), Image.LANCZOS); a = np.asarray(im, dtype=np.uint8)
        buf = np.empty((PH, PW, 4), np.uint8); buf[..., 0] = a[..., 2]; buf[..., 1] = a[..., 1]; buf[..., 2] = a[..., 0]; buf[..., 3] = 255
        data = bytearray(buf.tobytes()); _PH[rid] = (cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, PW, PH, PW * 4), data)
    return _PH[rid][0]

def font(c, fam, size, bold=False):
    c.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); c.set_font_size(size)
def text(c, s, x, y, fam='Inter', size=30, col=CREAM, bold=False, a=1.0, align='l', track=0):
    font(c, fam, size, bold); c.set_source_rgba(*col, a)
    if track:
        w = sum(c.text_extents(ch)[4] + track for ch in s) - track
        x0 = x - (w if align == 'r' else w / 2 if align == 'c' else 0)
        for ch in s:
            c.move_to(x0, y); c.show_text(ch); x0 += c.text_extents(ch)[4] + track
        return w
    w = c.text_extents(s)[4]
    c.move_to(x - (w if align == 'r' else w / 2 if align == 'c' else 0), y); c.show_text(s); return w
def tw(c, s, fam, size, bold=False): font(c, fam, size, bold); return c.text_extents(s)[4]
def fit(c, s, fam, size, maxw, bold=False, lo=20):
    while tw(c, s, fam, size, bold) > maxw and size > lo: size -= 1
    return size
def wrap(c, s, fam, size, maxw, bold=False, max_lines=3):
    words, lines, cur = s.split(), [], ''
    for w_ in words:
        t = (cur + ' ' + w_).strip()
        if tw(c, t, fam, size, bold) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w_
    if cur: lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while tw(c, lines[-1] + '…', fam, size, bold) > maxw and ' ' in lines[-1]: lines[-1] = lines[-1].rsplit(' ', 1)[0]
        lines[-1] = lines[-1].rstrip(' ,;:') + '…'
    return lines
def one_line(c, s, x, y, fam, size, maxw, col, bold=False, a=1.0, lo=22):
    size = fit(c, s, fam, size, maxw, bold, lo); text(c, wrap(c, s, fam, size, maxw, bold, 1)[0], x, y, fam, size, col, bold, a)
def rrect(c, x, y, w, h, r):
    c.new_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()
def pill(c, s, x, y, fg, bg, size=24, a=1.0, padx=18, h=44, track=2):
    font(c, 'Inter', size, True); w = sum(c.text_extents(ch)[4] + track for ch in s) - track
    c.set_source_rgba(*bg, a); rrect(c, x, y, w + 2 * padx, h, h / 2); c.fill()
    text(c, s, x + padx, y + h / 2 + size * 0.36, 'Inter', size, fg, True, a, track=track); return w + 2 * padx
def hm(m): m = int(round(m)); return '%dh %02dm' % (m // 60, m % 60)

def draw_map(c, cam, towns):
    c.set_source_rgb(*BG); c.paint()
    for st in STATES:
        c.new_path(); g = st['geom']; polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
        for pg in polys:
            for ring in pg:
                for k, (lon, lat) in enumerate(ring):
                    x, y = proj(cam, lat, lon); (c.move_to if k == 0 else c.line_to)(x, y)
                c.close_path()
        c.set_source_rgb(*LAND); c.fill_preserve(); c.set_source_rgb(*LINE); c.set_line_width(2.5); c.set_dash([10, 9]); c.stroke(); c.set_dash([])
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    for r in ROUTES.values():  # faint road network: every route in the app
        c.new_path()
        for k, (lon, lat) in enumerate(r['co']):
            x, y = proj(cam, lat, lon); (c.move_to if k == 0 else c.line_to)(x, y)
        c.set_source_rgba(0.17, 0.17, 0.22, 1); c.set_line_width(3); c.stroke()
    for nm, lat, lon in SLAB:
        x, y = proj(cam, lat, lon); text(c, nm, x, y, 'Inter', 24, (0.36, 0.36, 0.44), True, 1, 'c', track=6)
    for nm, lat, lon in towns:
        x, y = proj(cam, lat, lon)
        if not (40 < x < W - 160 and 470 < y < 1050): continue
        c.new_path(); c.set_source_rgba(0.45, 0.45, 0.53, 1); c.arc(x, y, 5, 0, 7); c.fill()
        text(c, nm, x + 12, y + 8, 'Inter', 22, (0.52, 0.52, 0.6), False, 1)
def draw_city(c, cam, t):
    x, y = proj(cam, *CITY); pr = 26 + 10 * (0.5 + 0.5 * math.sin(t * 5))
    c.new_path(); c.set_source_rgba(*CREAM, 0.18); c.arc(x, y, pr, 0, 7); c.fill()
    c.set_source_rgb(*BG); c.arc(x, y, 15, 0, 7); c.fill(); c.set_source_rgb(*CREAM); c.set_line_width(4); c.arc(x, y, 15, 0, 7); c.stroke()
    c.arc(x, y, 5, 0, 7); c.fill()
    if x > 230: text(c, 'BENGALURU', x - 24, y + 9, 'Inter', 22, CREAM, True, 0.95, 'r', track=3)
    else: text(c, 'BENGALURU', x + 26, y + 9, 'Inter', 22, CREAM, True, 0.95, 'l', track=3)
def route_pts(cam, rid): return [proj(cam, lat, lon) for lon, lat in ROUTES[rid]['co']]
def draw_route(c, pts, frac, col=CYAN, a=1.0, wd=8, glow=True):
    if frac <= 0: return pts[0]
    seg = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]; tot = sum(seg) * frac
    c.new_path(); c.move_to(*pts[0]); head = pts[0]; run = 0
    for i, L in enumerate(seg):
        if run + L <= tot: c.line_to(*pts[i + 1]); head = pts[i + 1]; run += L
        else:
            f = (tot - run) / L if L else 0; head = (lerp(pts[i][0], pts[i + 1][0], f), lerp(pts[i][1], pts[i + 1][1], f)); c.line_to(*head); break
    path = c.copy_path()
    if glow: c.set_source_rgba(*col, 0.22 * a); c.set_line_width(wd * 2.6); c.stroke()
    c.new_path(); c.append_path(path); c.set_source_rgba(*col, a); c.set_line_width(wd); c.stroke(); return head
def label_box(c, s, x, y, la=1.0, col=CREAM, above=True, r=24):
    font(c, 'Inter', 24, True); w = sum(c.text_extents(ch)[4] + 3 for ch in s) - 3
    bx = min(max(x - w / 2 - 16, 24), W - w - 56); by = (y - r - 62) if above else (y + r + 18)
    c.set_source_rgba(*BG, 0.92 * la); rrect(c, bx, by, w + 32, 42, 12); c.fill()
    text(c, s, bx + 16, by + 29, 'Inter', 24, col, True, la, track=3)
def draw_pin(c, x, y, s=1.0, col=RED, glyph=None):
    r = 24 * s
    if r < 1: return
    c.new_path(); c.set_source_rgb(*BG); c.arc(x, y, r + 5, 0, 7); c.fill(); c.set_source_rgb(*col); c.arc(x, y, r, 0, 7); c.fill()
    if glyph: text(c, glyph, x, y + 11 * s, 'Baloo2XB', 34 * s, BG, False, 1, 'c')
    else: c.set_source_rgb(*BG); c.arc(x, y, r * 0.36, 0, 7); c.fill()

def header(c, R, a=1.0):
    g = cairo.LinearGradient(0, 0, 0, 520); g.add_color_stop_rgba(0, *BG, 0.96); g.add_color_stop_rgba(0.75, *BG, 0.78); g.add_color_stop_rgba(1, *BG, 0)
    c.set_source(g); c.rectangle(0, 0, W, 520); c.fill()
    sc = 150 / LOGO.get_width()
    c.save(); c.translate(56, 232); c.scale(sc, sc); c.set_source_surface(LOGO, 0, 0); c.paint_with_alpha(a); c.restore()
    x = 230
    text(c, 'BENGALURU ON TWO WHEELS', x, 262, 'Inter', 23, MUTE, True, a, track=4)
    w = text(c, 'Ride of the ', x, 330, 'Baloo2XB', 66, CREAM, False, a); text(c, 'day', x + w, 330, 'Baloo2XB', 66, CYAN, False, a)
    pill(c, '%d KM · %s FROM MG ROAD' % (R['km'], hm(R['mins']).upper()), x, 350, BG, YEL, 21, a, 16, 40)
def footer(c, a=1.0):
    text(c, 'Ride times from the ComeOff app, MG Road start, normal traffic.', 64, 1536, 'Inter', 21, (0.45, 0.45, 0.52), False, a)
    text(c, 'Map: Natural Earth · Routes © OpenStreetMap contributors', 64, 1566, 'Inter', 21, (0.45, 0.45, 0.52), False, a)
def card_box(c, y=1100, h=400, a=1.0, dy=0):
    c.save(); c.translate(0, dy)
    c.set_source_rgba(0, 0, 0, 0.35 * a); rrect(c, 52, y + 10, W - 104, h, 34); c.fill()
    c.set_source_rgba(*CARD, 0.97 * a); rrect(c, 52, y, W - 104, h, 34); c.fill_preserve(); c.set_source_rgba(*CYAN, a); c.set_line_width(4); c.stroke()

def credit(R, long=True):
    p = R['photo']; return 'Photo: %s · %s%s' % (p['by'], p['lic'], ' · Wikimedia Commons' if long else '')
def photo_frame(c, R, cx, cy, wd, bd, strip, rad, col, shadow=1.0, cred_a=1.0):
    if wd < 4: return
    ps = photo_for(R['id']); sc = wd / PW; hh = PH * sc
    c.save(); c.translate(cx, cy)
    c.set_source_rgba(0, 0, 0, 0.45 * shadow); rrect(c, -wd / 2 - bd + 6, -hh / 2 - bd + 14, wd + 2 * bd, hh + 2 * bd + strip, rad + 6); c.fill()
    c.set_source_rgb(*col); rrect(c, -wd / 2 - bd, -hh / 2 - bd, wd + 2 * bd, hh + 2 * bd + strip, rad + bd * 0.6); c.fill()
    c.save(); rrect(c, -wd / 2, -hh / 2, wd, hh, rad); c.clip(); c.translate(-wd / 2, -hh / 2); c.scale(sc, sc); c.set_source_surface(ps, 0, 0); c.paint(); c.restore()
    if strip > 30 and cred_a > 0:
        s = credit(R); text(c, s, -wd / 2 + 6, hh / 2 + 36, 'Inter', fit(c, s, 'Inter', 22, wd - 12, lo=14), (0.25, 0.23, 0.2), False, cred_a)
    c.restore()
def popup_then_dock(c, R, t):
    """photo pops up large and straight over the map, then shrinks into the top-right of the info card"""
    if t < 0.22: return
    p = min(1.0, (t - 0.22) / 0.34); pop = 1 - (1 - p) ** 3 + 0.10 * math.sin(p * math.pi)
    d = ease((t - T_HOLD) / (T_DOCK - T_HOLD))
    col = tuple(lerp(CREAM[i], CYAN[i], d) for i in range(3))
    photo_frame(c, R, lerp(540, 884, d), lerp(812, 1217, d), lerp(PW, 264, d) * (pop if d == 0 else 1), lerp(14, 4, d), lerp(54, 0, d), lerp(26, 20, d), col, min(1, p * 2), (1 - d) if p >= 1 else 0)
    if d >= 1:
        s = credit(R, False); text(c, s, 1016, 1350, 'Inter', fit(c, s, 'Inter', 19, 420, lo=13), MUTE, False, ease((t - T_DOCK) / 0.3), 'r')

def leave_text(R):
    m = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(?:to\s*[\d:]+\s*)?(AM|PM)', R['usual_start'] or '', re.I)
    return ('Leave %s:%s %s' % (m.group(1), m.group(2) or '00', m.group(3).upper())) if m else None
def towns_for(R): return [(v['name'], v['lat'], v['lon']) for v in R['via']] + [t for t in BASE_TOWNS if all(abs(t[1] - v['lat']) + abs(t[2] - v['lon']) > 0.08 for v in R['via'])]
def food_pick(R):
    f = sorted(R['food'], key=lambda x: (not x['own'], x['off_km']))[:2]; return sorted(f, key=lambda x: x['km_in'])
def know_rows(R):
    rows = []
    if R['usual_start']: rows.append(('START', R['usual_start']))
    if R['season']: rows.append(('BEST TIME', R['season']))
    if R['destination_note']: rows.append(('NOTE', R['destination_note']))
    if R['stay_hours']: rows.append(('TIME THERE', 'About %s hours' % ('%g' % float(R['stay_hours']))))
    return rows[:4]
def scenes_for(R):
    s = ['ride', 'what']
    if food_pick(R): s.append('food')
    if know_rows(R): s.append('know')
    return s + ['outro']
MIN_DUR = {'ride': 6.6, 'what': 3.0, 'food': 3.6, 'know': 3.2, 'outro': 3.6}

def base_map(c, R, cam, t, frac=1.0, pin=1.0):
    draw_map(c, cam, towns_for(R)); pts = route_pts(cam, R['id']); head = draw_route(c, pts, frac); draw_city(c, cam, t)
    if 0 < frac < 1:
        c.new_path(); c.set_source_rgb(*CREAM); c.arc(head[0], head[1], 11, 0, 7); c.fill()
    return pts
def frame_ride(c, R, t):
    has = bool(R['photo']); cam = cam_mix(OVER, cam_for(R['id']), t / 0.75)
    tr = T_ROUTE if has else 0.6; f = ease((t - tr) / 1.75); pts = base_map(c, R, cam, t, f)
    if f >= 1:
        pop = min(1.0, (t - tr - 1.75) / 0.22); s = 1 + 0.25 * math.sin(pop * math.pi) if pop < 1 else 1
        draw_pin(c, pts[-1][0], pts[-1][1], s * min(1, pop * 2)); label_box(c, short(R), pts[-1][0], pts[-1][1], ease((t - tr - 1.85) / 0.3))
    header(c, R); a = ease(t / 0.35)
    e = ease((t - T_HOLD) / (T_DOCK - T_HOLD)) if has else 1.0; top = lerp(1290, 1100, e)
    card_box(c, top, lerp(210, 400, e), a, (1 - a) * 40); c.translate(0, top - 1100)
    pill(c, 'FROM MG ROAD, BENGALURU', 88, 1128, BG, CYAN, 22, a, 16, 42)
    nm = R['name']; text(c, nm, 88, 1262, 'Baloo2XB', fit(c, nm, 'Baloo2XB', 86, 640 if has else 900, lo=34), CREAM, False, a)
    ta = a * (ease((t - T_DOCK + 0.05) / 0.25) if has else 1)
    w = text(c, hm(R['mins'] * f), 88, 1340, 'Baloo2XB', 62, CYAN, False, ta); text(c, '·  %d km one way' % round(R['km'] * f), 88 + w + 22, 1336, 'Inter', 32, MUTE, False, ta)
    d = ease((t - tr - 1.8) / 0.4)
    if d > 0:
        lt = leave_text(R) or ''; w = text(c, lt, 88, 1396, 'Inter', 31, CREAM, True, a * d) if lt else 0
        tg = ('  ·  ' if lt else '') + (R['tags'] or ''); text(c, tg, 88 + w, 1396, 'Inter', fit(c, tg, 'Inter', 31, 900 - w), CREAM, False, a * d)
        via = (R['route_label'] if R['route_label'].lower().startswith('via ') else 'via ' + R['route_label']) if R['route_label'] else ''; text(c, via, 88, 1438, 'Inter', fit(c, via, 'Inter', 27, 900), MUTE, False, a * d)
        kn = R['destination_note'] or ('Best time: ' + R['season'] if R['season'] else '')
        if kn: one_line(c, kn, 88, 1478, 'Inter', 27, 900, YEL, True, a * d, 21)
    c.restore(); footer(c)
    if has: popup_then_dock(c, R, t)
def frame_what(c, R, t):
    cam = cam_for(R['id']); pts = base_map(c, R, cam, t); draw_pin(c, pts[-1][0], pts[-1][1])
    header(c, R); a = ease(t / 0.3); card_box(c, 1100, 400, 1.0)
    pill(c, "WHAT'S THERE", 88, 1128, BG, CYAN, 22, 1, 16, 42)
    if R['tags']: text(c, R['tags'], 1016, 1158, 'Inter', 26, YEL, True, a, 'r')
    y = 1226
    for ln in wrap(c, R['description'] or '', 'Inter', 36, 900, False, 5):
        text(c, ln, 88, y, 'Inter', 36, CREAM, False, a); y += 52
    c.restore(); footer(c)
    if R['photo']:
        p = min(1.0, t / 0.34); pop = 1 - (1 - p) ** 3 + 0.08 * math.sin(p * math.pi)
        photo_frame(c, R, 540, 730, PW * pop, 14, 54, 26, CREAM, min(1, p * 2), 1 if p >= 1 else 0)
    else: label_box(c, short(R), pts[-1][0], pts[-1][1])
def frame_food(c, R, t):
    cam = cam_for(R['id']); pts = base_map(c, R, cam, t); draw_pin(c, pts[-1][0], pts[-1][1], 0.7)
    fs = food_pick(R); pos = [proj(cam, f['lat'], f['lon']) for f in fs]
    for k, f in enumerate(fs):
        tt = t - 0.35 - 0.7 * k; pop = min(1.0, tt / 0.25)
        if pop <= 0: continue
        s = 1 + 0.25 * math.sin(pop * math.pi) if pop < 1 else 1; x, y = pos[k]
        above = not (k == 1 and abs(pos[1][0] - pos[0][0]) < 330 and abs(pos[1][1] - pos[0][1]) < 80)
        draw_pin(c, x, y, s * min(1, pop * 2), YEL, str(k + 1)); label_box(c, f['name'].split('(')[0].strip().upper()[:28], x, y, ease((tt - 0.15) / 0.3), YEL, above)
    header(c, R); a = ease(t / 0.3); card_box(c, 1100, 400, 1.0)
    pill(c, 'FOOD ON THE WAY', 88, 1128, BG, YEL, 22, 1, 16, 42)
    y = 1232
    for k, f in enumerate(fs):
        aa = a * ease((t - 0.3 - 0.7 * k) / 0.35)
        c.new_path(); c.set_source_rgba(*YEL, aa); c.arc(110, y - 12, 22, 0, 7); c.fill(); text(c, str(k + 1), 110, y - 1, 'Baloo2XB', 30, BG, False, aa, 'c')
        nm = f['name']; text(c, nm, 148, y, 'Inter', fit(c, nm, 'Inter', 36, 860, True, 24), CREAM, True, aa)
        sub = '%s  ·  km %d from MG Road' % (f['area'], f['km_in']); text(c, sub, 148, y + 40, 'Inter', fit(c, sub, 'Inter', 26, 860), MUTE, False, aa)
        if f['notes']: one_line(c, f['notes'], 148, y + 78, 'Inter', 27, 860, CREAM, False, aa, 21)
        y += 142
    c.restore(); footer(c)
def frame_know(c, R, t):
    cam = cam_for(R['id']); pts = base_map(c, R, cam, t); draw_pin(c, pts[-1][0], pts[-1][1]); label_box(c, short(R), pts[-1][0], pts[-1][1])
    header(c, R); a = ease(t / 0.3); card_box(c, 1100, 400, 1.0)
    pill(c, 'BEFORE YOU GO', 88, 1128, BG, CYAN, 22, 1, 16, 42)
    rows = know_rows(R); y = 1222; step = min(84, 300 / max(1, len(rows)))
    for k, (lab, val) in enumerate(rows):
        aa = a * ease((t - 0.25 - 0.3 * k) / 0.35)
        text(c, lab, 88, y, 'Inter', 21, YEL if lab == 'NOTE' else MUTE, True, aa, track=3)
        one_line(c, val, 88, y + 38, 'Inter', 30, 900, CREAM, lab == 'NOTE', aa, 21); y += step
    c.restore(); footer(c)
def frame_outro(c, R, t):
    cam = cam_mix(cam_for(R['id']), OVER, t / 0.9); pts = base_map(c, R, cam, t); draw_pin(c, pts[-1][0], pts[-1][1], 0.8)
    header(c, R); a = ease((t - 0.2) / 0.4); card_box(c, 1100, 400, 1.0)
    pill(c, 'FREE · NO ADS', 88, 1128, BG, CYAN, 22, a, 16, 42)
    text(c, 'Plan this ride in', 88, 1250, 'Baloo2XB', 64, CREAM, False, a)
    w = text(c, 'one tap on ', 88, 1322, 'Baloo2XB', 64, CREAM, False, a); text(c, 'comeoff.in', 88 + w, 1322, 'Baloo2XB', 64, CYAN, False, a)
    text(c, 'Fuel stops, breakfast, weather and timings for %d rides.' % len(RIDES), 88, 1392, 'Inter', 30, CREAM, False, a)
    text(c, 'Riding with friends? It picks a fair meetup point.', 88, 1436, 'Inter', 30, MUTE, False, a)
    text(c, 'Link in bio', 88, 1482, 'Inter', 28, YEL, True, a * ease((t - 1.0) / 0.4))
    c.restore(); footer(c)
FRAMES = {'ride': frame_ride, 'what': frame_what, 'food': frame_food, 'know': frame_know, 'outro': frame_outro}

def still(R, scene, t, out):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(s); FRAMES[scene](c, R, t); s.write_to_png(out)
def render_scene(R, scene, dur, out):
    tmp = out[:-4] + '.part.mp4'; n = int(round(dur * FPS))
    p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', '%dx%d' % (W, H), '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-r', str(FPS), tmp], stdin=subprocess.PIPE)
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(s)
    for i in range(n):
        FRAMES[scene](c, R, i / FPS); s.flush(); p.stdin.write(bytes(s.get_data()))
    p.stdin.close()
    if p.wait() != 0: raise SystemExit('ffmpeg failed for ' + scene)
    os.replace(tmp, out)

# ---- words for the voice-over draft and the caption
ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
def num(n): return ONES[n] if n < 20 else ('twenty thirty forty fifty'.split()[n // 10 - 2] + ('' if n % 10 == 0 else ' ' + ONES[n % 10]))
def dur_words(m):
    h, mm = int(m) // 60, int(m) % 60
    if h == 0: return num(mm) + ' minutes'
    hs = 'An hour' if h == 1 else num(h).capitalize() + ' hours'
    return hs if mm == 0 else hs + ' ' + ('oh ' + num(mm) if mm < 10 else num(mm))
def plan(R):
    sc = scenes_for(R); lt = leave_text(R); fs = food_pick(R)
    vo = {'ride': '%s. %s from M G Road, %d kilometres one way. Take %s.%s' % (R['name'].split(',')[0], dur_words(R['mins']), R['km'], re.sub(r'\s*\([^)]*\)', '', R['route_label'] or 'the usual route'), (' ' + lt.replace('Leave', 'Leave by') + '.') if lt else ''),
          'what': R['description'],
          'food': ('For food on the way, stop at ' + ', or '.join('%s, %s' % (f['name'].split('(')[0].strip(), f['area']) for f in fs) + '.') if fs else None,
          'know': (R['destination_note'] or ('Best time to go: %s.' % R['season'])) if know_rows(R) else None,
          'outro': "Plan this ride in one tap, on comeoff dot in. It's free."}
    return {'ride': R, 'scenes': sc, 'draft_voice_over': {k: vo[k] for k in sc}, 'on_screen_food': fs, 'on_screen_before_you_go': know_rows(R), 'minimum_scene_seconds': {k: MIN_DUR[k] for k in sc}}
def caption(R):
    fs = food_pick(R); L = ['%s: %s and %d km one way from MG Road, Bengaluru.' % (R['name'], hm(R['mins']), R['km']), '', R['description'] or '']
    if R['route_label']: L += ['', 'Route: ' + R['route_label'] + '.']
    lt = leave_text(R)
    if lt: L.append(lt.replace('Leave', 'Leave around') + '.')
    if R['season']: L.append('Best time: ' + R['season'] + '.')
    if R['destination_note']: L.append(R['destination_note'])
    if fs: L += ['', 'Food on the way:'] + ['%d. %s, %s (km %d). %s' % (k + 1, f['name'], f['area'], f['km_in'], (f['notes'] or '').rstrip('.') + '.') for k, f in enumerate(fs)]
    L += ['', "Plan this ride in one tap on comeoff.in (link in bio). It's free.", '']
    if R['photo']: L.append('Photo: %s, %s, via Wikimedia Commons.' % (R['photo']['by'], R['photo']['lic']))
    L.append('Map: Natural Earth. Routes © OpenStreetMap contributors.')
    tag = re.sub(r'[^a-z0-9]', '', R['name'].split(',')[0].split('(')[0].lower())
    L += ['', '#bangalorebikers #bikeridesfrombangalore #%s #bengaluru #motorcycleride #weekendride #comeoff' % tag]
    return '\n'.join(L)

def adur(p): return float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p]).decode().strip())
def render(R, wd):
    sc = scenes_for(R); LEAD, TAIL = 0.25, 0.35; durs, starts, t0 = [], [], 0.0
    for s in sc:
        p = os.path.join(wd, s + '.mp3')
        if not os.path.exists(p): raise SystemExit('missing voice-over file ' + p)
        a = adur(p)
        if a < 0.8 or a > 25: raise SystemExit('voice-over for %s is %.1fs, outside 0.8 to 25s' % (s, a))
        d = math.ceil(max(MIN_DUR[s], LEAD + a + (1.0 if s == 'outro' else TAIL)) * FPS) / FPS; durs.append(d); starts.append(t0 + LEAD); t0 += d
    if not 15 <= t0 <= 75: raise SystemExit('reel would be %.1fs, outside 15 to 75s' % t0)
    lst = os.path.join(wd, 'list.txt'); open(lst, 'w').write(''.join("file 'sc_%s.mp4'\n" % s for s in sc))
    for s, d in zip(sc, durs): render_scene(R, s, d, os.path.join(wd, 'sc_%s.mp4' % s)); print('rendered', s, round(d, 2), flush=True)
    silent = os.path.join(wd, 'silent.mp4'); subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', silent])
    cmd = ['ffmpeg', '-loglevel', 'error', '-y', '-i', silent]; fc = []
    for k, s in enumerate(sc):
        cmd += ['-i', os.path.join(wd, s + '.mp3')]; fc.append('[%d:a]aresample=48000,aformat=channel_layouts=mono,adelay=%d[a%d]' % (k + 1, round(starts[k] * 1000), k))
    fc.append(''.join('[a%d]' % k for k in range(len(sc))) + 'amix=inputs=%d:normalize=0,apad[a]' % len(sc))
    out = os.path.join(wd, 'comeoff-%s.mp4' % R['id'])
    subprocess.check_call(cmd + ['-filter_complex', ';'.join(fc), '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', out])
    open(os.path.join(wd, 'caption.txt'), 'w').write(caption(R))
    # check sheet: one frame from the middle and the end of every scene
    ims = []; t = 0.0
    for s, d in zip(sc, durs):
        for tt in (t + min(1.2, d / 2), t + d - 0.2):
            f = os.path.join(wd, 'chk.png'); subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-ss', '%.2f' % tt, '-i', out, '-frames:v', '1', '-vf', 'scale=270:480', f]); ims.append(Image.open(f).convert('RGB'))
        t += d
    sheet = Image.new('RGB', (len(ims) * 276, 480), 'white')
    for k, im in enumerate(ims): sheet.paste(im, (k * 276, 0))
    sheet.save(os.path.join(wd, 'frames.jpg'), quality=85)
    vd = adur(out); print(json.dumps({'video': out, 'seconds': round(vd, 2), 'size_bytes': os.path.getsize(out), 'scenes': dict(zip(sc, [round(d, 2) for d in durs])), 'caption': os.path.join(wd, 'caption.txt'), 'check_frames': os.path.join(wd, 'frames.jpg'), 'thumbnail_offset_ms': 1200}))

def fetch_audio(wd, pairs, files):
    """pairs: scene=generation_id; files: JSON results of ElevenLabs creative_get_generations saved to disk"""
    urls = {}
    for f in files:
        d = json.load(open(f))
        if isinstance(d, dict) and 'result' in d and isinstance(d['result'], str): d = json.loads(d['result'])
        for g in d.get('generations', []):
            if g.get('status') == 'completed' and (g.get('preview_url') or g.get('full_res_url')): urls[g['generation_id']] = g.get('preview_url') or g['full_res_url']
    os.makedirs(wd, exist_ok=True); missing = []
    for p in pairs:
        scene, gid = p.split('=')
        if gid not in urls: missing.append(scene); continue
        out = os.path.join(wd, scene + '.mp3')
        if subprocess.call(['curl', '-sS', '--fail', '--max-time', '60', '-o', out, urls[gid]]) != 0 or os.path.getsize(out) < 2000: missing.append(scene)
        else: print(scene, round(adur(out), 2), 's')
    print('MISSING (still pending or failed): ' + ', '.join(missing) if missing else 'ALL AUDIO DOWNLOADED')
def short(R):
    n = re.split(r'[,(]', R['name'])[0].strip().upper()
    return n if len(n) <= 24 else n[:24].rsplit(' ', 1)[0]
def next_id():  # one-ride format only; the daily job uses five.py
    q = sorted(RIDES); done = {p['id'] for p in json.load(open(HERE + '/posted.json'))}
    left = [i for i in q if i not in done and i in RIDES]
    return left[0] if left else None
if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'next': print(next_id() or 'NONE')
    elif cmd == 'plan': print(json.dumps(plan(RIDES[sys.argv[2]]), indent=1, ensure_ascii=False))
    elif cmd == 'still': still(RIDES[sys.argv[2]], sys.argv[3], float(sys.argv[4]), sys.argv[5])
    elif cmd == 'render': render(RIDES[sys.argv[2]], sys.argv[3])
    elif cmd == 'audio':
        ps = [x for x in sys.argv[3:] if '=' in x and not os.path.exists(x)]; fetch_audio(sys.argv[2], ps, [x for x in sys.argv[3:] if x not in ps])
    elif cmd == 'posted':
        p = json.load(open(HERE + '/posted.json')); p.append({'id': sys.argv[2], 'post': sys.argv[3], 'at': datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')})
        json.dump(p, open(HERE + '/posted.json', 'w'), indent=1)
