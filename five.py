"""ComeOff daily reel, five rides per reel (the format of the first "sunrise rides" reel). 1080x1920, 30 fps.

  python3 five.py next                       -> id of the next theme in themes.json that is not in posted.json (or NONE)
  python3 five.py plan <theme>               -> JSON: the theme, its five rides' facts, the scenes and a draft voice-over line per scene
  python3 five.py still <theme> <scene> <t> out.png      (scenes: intro, r1 .. r5, outro)
  python3 reel.py audio <workdir> scene=generation_id ... results.json ...   -> downloads each scene's voice-over as <workdir>/<scene>.mp3
  python3 five.py render <theme> <workdir>   -> needs <workdir>/<scene>.mp3 for all seven scenes;
                                                writes <workdir>/comeoff-<theme>.mp4 (voice plus the backing track from music/), caption.txt and frames.jpg
  python3 five.py music <in.mp4> <out.mp4> [voice|silent]   -> adds the backing track to any other video (silent = the video has no sound of its own)
  python3 five.py posted <theme> <buffer_post_id>

Every fact on screen comes from rides.json (the app's data) and routes.jsonl (the app's routing).
"""
import json, math, os, re, subprocess, sys, datetime
import cairocffi as cairo
from PIL import Image
import reel as B
from reel import (W, H, FPS, BG, CYAN, CREAM, MUTE, YEL, RED, ease, lerp, text, fit, pill, hm, card_box, footer, draw_map, draw_city, draw_route, draw_pin,
                  label_box, route_pts, cam_for, cam_mix, proj, popup_then_dock, leave_text, towns_for, food_pick, one_line, short, RIDES, ROUTES, LOGO,
                  T_HOLD, T_DOCK, T_ROUTE, COS, CITY, BASE_TOWNS, dur_words, adur)

HERE = os.path.dirname(os.path.abspath(__file__))
THEMES = {t['id']: t for t in json.load(open(HERE + '/themes.json'))}
ORDER = [t['id'] for t in json.load(open(HERE + '/themes.json'))]
SCENES = ['intro', 'r1', 'r2', 'r3', 'r4', 'r5', 'outro']
MIN_DUR = {'intro': 3.8, 'outro': 3.8}

def rides_of(T): return [RIDES[i] for i in T['rides']]
def span(T):
    m = [r['mins'] for r in rides_of(T)]; return min(m), max(m)
def over_cam(T):
    xs, ys = [CITY[1]], [CITY[0]]
    for i in T['rides']:
        for lon, lat in ROUTES[i]['co']: xs.append(lon); ys.append(lat)
    s = min(760 / max((max(xs) - min(xs)) * COS, 1e-6), 520 / max(max(ys) - min(ys), 1e-6), 2300)
    return ((max(ys) + min(ys)) / 2, (max(xs) + min(xs)) / 2, s)
def header(c, T, k=None, a=1.0):
    g = cairo.LinearGradient(0, 0, 0, 520); g.add_color_stop_rgba(0, *BG, 0.96); g.add_color_stop_rgba(0.75, *BG, 0.78); g.add_color_stop_rgba(1, *BG, 0)
    c.set_source(g); c.rectangle(0, 0, W, 520); c.fill()
    sc = 150 / LOGO.get_width()
    c.save(); c.translate(56, 232); c.scale(sc, sc); c.set_source_surface(LOGO, 0, 0); c.paint_with_alpha(a); c.restore()
    x = 230; text(c, 'BENGALURU ON TWO WHEELS', x, 262, 'Inter', 23, MUTE, True, a, track=4)
    full = T['big'] + ' ' + T['accent']; sz = fit(c, full, 'Baloo2XB', 66, 610 if k else 780, lo=40)
    w = text(c, T['big'] + ' ', x, 330, 'Baloo2XB', sz, CREAM, False, a); text(c, T['accent'], x + w, 330, 'Baloo2XB', sz, CYAN, False, a)
    lo, hi = span(T); pill(c, '%s TO %s FROM THE CITY' % (hm(lo).upper(), hm(hi).upper()), x, 350, BG, YEL, 21, a, 16, 40)
    if k:
        text(c, 'RIDE', W - 64, 262, 'Inter', 23, MUTE, True, a, 'r', track=4)
        w2 = text(c, '/05', W - 64, 330, 'Baloo2XB', 40, MUTE, False, a, 'r'); text(c, '%02d' % k, W - 64 - w2, 330, 'Baloo2XB', 66, CREAM, False, a, 'r')
def know_line(R):
    f = food_pick(R)
    if f: return 'Food: %s, %s' % (f[0]['name'].split('(')[0].strip(), f[0]['area'])
    return R['destination_note'] or ('Best time: ' + R['season'] if R['season'] else '')

def frame_intro(c, T, t):
    cam = over_cam(T); draw_map(c, cam, BASE_TOWNS); rs = rides_of(T)
    for k, R in enumerate(rs):
        f = ease((t - 0.4 - 0.28 * k) / 1.2); pts = route_pts(cam, R['id']); draw_route(c, pts, f, CYAN, 0.9, 6, True)
        if f >= 1: draw_pin(c, pts[-1][0], pts[-1][1], 0.8, RED, str(k + 1))
    draw_city(c, cam, t); header(c, T, None, ease(t / 0.5))
    a = ease((t - 0.3) / 0.5); card_box(c, 1100, 400, a, (1 - a) * 40)
    pill(c, 'START · MG ROAD, BENGALURU', 88, 1128, BG, CYAN, 22, a, 16, 42)
    sz = fit(c, '5 ' + T['words'], 'Baloo2XB', 96, 900, lo=52)
    w = text(c, '5 ', 88, 1268, 'Baloo2XB', sz, CYAN, False, a); text(c, T['words'], 88 + w, 1268, 'Baloo2XB', sz, CREAM, False, a)
    lo, hi = span(T); text(c, 'From %s to %s one way.' % (hm(lo), hm(hi)), 88, 1342, 'Inter', 38, CREAM, True, a)
    text(c, 'When to leave, which road, and where to eat.', 88, 1400, 'Inter', 30, MUTE, False, a)
    text(c, 'Save this for your next free day.', 88, 1462, 'Inter', 30, YEL, True, a * ease((t - 1.0) / 0.4))
    c.restore(); footer(c)
def frame_ride(c, T, k, t):
    rs = rides_of(T); R = rs[k]; has = bool(R['photo']); prev = over_cam(T) if k == 0 else cam_for(rs[k - 1]['id'])
    cam = cam_mix(prev, cam_for(R['id']), t / 0.75); draw_map(c, cam, towns_for(R))
    for j in range(k):
        pj = route_pts(cam, rs[j]['id']); draw_route(c, pj, 1, CYAN, 0.28, 5, False); draw_pin(c, pj[-1][0], pj[-1][1], 0.55, (0.55, 0.3, 0.27))
    tr = T_ROUTE if has else 0.6; f = ease((t - tr) / 1.75); pts = route_pts(cam, R['id']); head = draw_route(c, pts, f); draw_city(c, cam, t)
    if 0 < f < 1:
        c.new_path(); c.set_source_rgb(*CREAM); c.arc(head[0], head[1], 11, 0, 7); c.fill()
    if f >= 1:
        pop = min(1.0, (t - tr - 1.75) / 0.22); s = 1 + 0.25 * math.sin(pop * math.pi) if pop < 1 else 1
        draw_pin(c, pts[-1][0], pts[-1][1], s * min(1, pop * 2)); label_box(c, short(R), pts[-1][0], pts[-1][1], ease((t - tr - 1.85) / 0.3))
    header(c, T, k + 1); a = ease(t / 0.35)
    e = ease((t - T_HOLD) / (T_DOCK - T_HOLD)) if has else 1.0; top = lerp(1290, 1100, e)
    card_box(c, top, lerp(210, 400, e), a, (1 - a) * 40); c.translate(0, top - 1100)
    pill(c, 'RIDE %d · FROM MG ROAD' % (k + 1), 88, 1128, BG, CYAN, 22, a, 16, 42)
    nm = R['name']; text(c, nm, 88, 1262, 'Baloo2XB', fit(c, nm, 'Baloo2XB', 86, 640 if has else 900, lo=34), CREAM, False, a)
    ta = a * (ease((t - T_DOCK + 0.05) / 0.25) if has else 1)
    w = text(c, hm(R['mins'] * f), 88, 1340, 'Baloo2XB', 62, CYAN, False, ta); text(c, '·  %d km one way' % round(R['km'] * f), 88 + w + 22, 1336, 'Inter', 32, MUTE, False, ta)
    d = ease((t - tr - 1.8) / 0.4)
    if d > 0:
        lt = leave_text(R) or ''; w = text(c, lt, 88, 1396, 'Inter', 31, CREAM, True, a * d) if lt else 0
        tg = ('  ·  ' if lt else '') + (R['tags'] or ''); text(c, tg, 88 + w, 1396, 'Inter', fit(c, tg, 'Inter', 31, 900 - w), CREAM, False, a * d)
        via = (R['route_label'] if R['route_label'].lower().startswith('via ') else 'via ' + R['route_label']) if R['route_label'] else ''; text(c, via, 88, 1438, 'Inter', fit(c, via, 'Inter', 27, 900), MUTE, False, a * d)
        kn = know_line(R)
        if kn: one_line(c, kn, 88, 1478, 'Inter', 27, 900, YEL, True, a * d, 21)
    c.restore(); footer(c)
    if has: popup_then_dock(c, R, t)
def frame_outro(c, T, t):
    rs = rides_of(T); cam = cam_mix(cam_for(rs[-1]['id']), over_cam(T), t / 0.9); draw_map(c, cam, BASE_TOWNS)
    for R in rs: draw_route(c, route_pts(cam, R['id']), 1, CYAN, 0.9, 6, True)
    draw_city(c, cam, t)
    for k, R in enumerate(rs):
        p = route_pts(cam, R['id'])[-1]; draw_pin(c, p[0], p[1], 0.8, RED, str(k + 1))
    header(c, T); a = ease((t - 0.2) / 0.4); card_box(c, 1100, 400, 1.0)
    pill(c, 'FREE · NO ADS', 88, 1128, BG, CYAN, 22, a, 16, 42)
    text(c, 'Plan any of these in', 88, 1250, 'Baloo2XB', 64, CREAM, False, a)
    w = text(c, 'one tap on ', 88, 1322, 'Baloo2XB', 64, CREAM, False, a); text(c, 'comeoff.in', 88 + w, 1322, 'Baloo2XB', 64, CYAN, False, a)
    text(c, 'Fuel stops, breakfast, weather and timings for %d rides.' % len(RIDES), 88, 1392, 'Inter', 30, CREAM, False, a)
    text(c, 'Riding with friends? It picks a fair meetup point.', 88, 1436, 'Inter', 30, MUTE, False, a)
    text(c, 'Link in bio', 88, 1482, 'Inter', 28, YEL, True, a * ease((t - 1.0) / 0.4))
    c.restore(); footer(c)
def draw(c, T, scene, t):
    if scene == 'intro': frame_intro(c, T, t)
    elif scene == 'outro': frame_outro(c, T, t)
    else: frame_ride(c, T, int(scene[1]) - 1, t)

def still(T, scene, t, out):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(s); draw(c, T, scene, t); s.write_to_png(out)
def render_scene(T, scene, dur, out):
    tmp = out[:-4] + '.part.mp4'; n = int(round(dur * FPS))
    p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', '%dx%d' % (W, H), '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-r', str(FPS), tmp], stdin=subprocess.PIPE)
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(s)
    for i in range(n):
        draw(c, T, scene, i / FPS); s.flush(); p.stdin.write(bytes(s.get_data()))
    p.stdin.close()
    if p.wait() != 0: raise SystemExit('ffmpeg failed for ' + scene)
    os.replace(tmp, out)

def plan(T):
    rs = rides_of(T); lo, hi = span(T); vo = {'intro': 'Five %s from Bengaluru. From %s to %s one way.' % (T['words'], dur_words(lo).lower(), dur_words(hi).lower())}
    for k, R in enumerate(rs):
        lt = leave_text(R); f = food_pick(R)
        vo['r%d' % (k + 1)] = '%s. %s, on %s.%s%s' % (R['name'].split(',')[0], dur_words(R['mins']), re.sub(r'^[Vv]ia ', '', re.sub(r'\s*\([^)]*\)', '', R['route_label'] or 'the usual route')),
                                                 (' ' + lt.replace('Leave', 'Leave by') + '.') if lt else '', (' For food, stop at %s, %s.' % (f[0]['name'].split('(')[0].strip(), f[0]['area'])) if f else (' ' + (R['destination_note'] or '')))
    vo['outro'] = "Plan any of these in one tap, on comeoff dot in. It's free."
    keep = ('id', 'name', 'mins', 'km', 'usual_start', 'tags', 'season', 'description', 'destination_note', 'route_label', 'route_notes', 'photo')
    return {'theme': T, 'scenes': SCENES, 'rides': [dict({k: R[k] for k in keep}, on_screen_last_line=know_line(R), food=food_pick(R)) for R in rs], 'draft_voice_over': vo,
            'minimum_scene_seconds': {s: MIN_DUR.get(s, 6.4) for s in SCENES}}
def caption(T):
    rs = rides_of(T); lo, hi = span(T); L = ['5 %s from Bengaluru, from %s to %s one way from MG Road.' % (T['words'], hm(lo), hm(hi)), '']
    for k, R in enumerate(rs):
        lt = leave_text(R); f = food_pick(R); s = '%d. %s: %s, %d km.' % (k + 1, R['name'], hm(R['mins']), R['km'])
        if lt: s += ' ' + lt.replace('Leave', 'Leave around') + '.'
        if f: s += ' Food: %s, %s.' % (f[0]['name'].split('(')[0].strip(), f[0]['area'])
        elif R['destination_note']: s += ' ' + R['destination_note']
        L.append(s)
    L += ['', "Save this for your next free day. Plan any of these in one tap on comeoff.in (link in bio). It's free.", '']
    ph = ['%s (%s)' % (R['photo']['by'], R['photo']['lic']) for R in rs if R['photo']]
    if ph: L.append('Photos via Wikimedia Commons: ' + ', '.join(ph) + '.')
    L.append('Map: Natural Earth. Routes © OpenStreetMap contributors.')
    tags = ' '.join('#' + re.sub(r'[^a-z0-9]', '', R['name'].split(',')[0].split('(')[0].lower()) for R in rs[:3])
    L += ['', '#bangalorebikers #bikeridesfrombangalore %s #bengaluru #weekendride #comeoff' % tags]
    return '\n'.join(L)
MUSIC_DIR = HERE + '/music'
UNDER_VOICE_LU = 15.0     # how far below the voice the backing track sits (bigger = quieter music)
MUSIC_ONLY_LUFS = -15.0   # loudness of the track when the video has no voice (e.g. a map reel)
def tracks(): return sorted(f for f in (os.listdir(MUSIC_DIR) if os.path.isdir(MUSIC_DIR) else []) if f.lower().endswith(('.mp3', '.m4a', '.wav')))
def lufs(p):
    e = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', p, '-vn', '-af', 'ebur128=framelog=quiet', '-f', 'null', '-'], stderr=subprocess.PIPE, text=True).stderr
    m = re.findall(r'I:\s*(-?[\d.]+) LUFS', e)
    if not m: raise SystemExit('could not measure the loudness of ' + p)
    return float(m[-1])
def add_music(video, out, key='', voice=True):
    """Gautam, 31 Dec 2026: music on every reel. Lays a track from music/ under the video's own sound (voice=True)
    or as its only sound (voice=False). Tracks rotate by the theme's place in themes.json. Stops if there is no track."""
    ts = tracks()
    if not ts: raise SystemExit('no backing track in music/: every reel needs music, so nothing was written')
    tr = ts[(ORDER.index(key) if key in ORDER else 0) % len(ts)]; src = os.path.join(MUSIC_DIR, tr); d = adur(video); ml = lufs(src)
    vl = lufs(video) if voice else None
    # the voice is mono and is copied at full level to both speakers (as a mono file plays), which reads 3 LU louder in stereo
    gain = ((vl + 3.0 - UNDER_VOICE_LU) if voice else MUSIC_ONLY_LUFS) - ml
    m = '[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=%.2fdB,atrim=0:%.3f,afade=t=in:st=0:d=0.6,afade=t=out:st=%.3f:d=1.8[m]' % (gain, d, max(0, d - 1.8))
    if voice: fc = m + ';[0:a]aresample=48000,aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0[v];[v][m]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[a]'
    else: fc = m[:-3] + '[a]'
    tmp = out + '.part.mp4'
    subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-i', video, '-stream_loop', '-1', '-i', src, '-filter_complex', fc, '-map', '0:v', '-map', '[a]',
                           '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-t', '%.3f' % d, tmp])
    os.replace(tmp, out)
    return {'music': tr, 'music_gain_db': round(gain, 1), 'voice_lufs': None if vl is None else round(vl, 1), 'music_under_voice_lu': UNDER_VOICE_LU if voice else None, 'final_lufs': round(lufs(out), 1)}
def render(T, wd):
    LEAD, TAIL = 0.25, 0.35; durs, starts, t0 = [], [], 0.0
    for s in SCENES:
        p = os.path.join(wd, s + '.mp3')
        if not os.path.exists(p): raise SystemExit('missing voice-over file ' + p)
        a = adur(p)
        if a < 0.8 or a > 20: raise SystemExit('voice-over for %s is %.1fs, outside 0.8 to 20s' % (s, a))
        d = math.ceil(max(MIN_DUR.get(s, 6.4), LEAD + a + (1.0 if s == 'outro' else TAIL)) * FPS) / FPS; durs.append(d); starts.append(t0 + LEAD); t0 += d
    if not 30 <= t0 <= 90: raise SystemExit('reel would be %.1fs, outside 30 to 90s' % t0)
    lst = os.path.join(wd, 'list.txt'); open(lst, 'w').write(''.join("file 'sc_%s.mp4'\n" % s for s in SCENES))
    for s, d in zip(SCENES, durs): render_scene(T, s, d, os.path.join(wd, 'sc_%s.mp4' % s)); print('rendered', s, round(d, 2), flush=True)
    silent = os.path.join(wd, 'silent.mp4'); subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', silent])
    cmd = ['ffmpeg', '-loglevel', 'error', '-y', '-i', silent]; fc = []
    for k, s in enumerate(SCENES):
        cmd += ['-i', os.path.join(wd, s + '.mp3')]; fc.append('[%d:a]aresample=48000,aformat=channel_layouts=mono,adelay=%d[a%d]' % (k + 1, round(starts[k] * 1000), k))
    fc.append(''.join('[a%d]' % k for k in range(len(SCENES))) + 'amix=inputs=%d:normalize=0,apad[a]' % len(SCENES))
    out = os.path.join(wd, 'comeoff-%s.mp4' % T['id'])
    subprocess.check_call(cmd + ['-filter_complex', ';'.join(fc), '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', out])
    mu = add_music(out, out, T['id'])  # backing track under the voice; stops here if music/ is empty
    open(os.path.join(wd, 'caption.txt'), 'w').write(caption(T))
    ims = []; t = 0.0
    for s, d in zip(SCENES, durs):  # check sheet: early (photo up) and late (details in) frame of every scene
        for tt in (t + min(1.2, d / 2), t + d - 0.2):
            f = os.path.join(wd, 'chk.png'); subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-ss', '%.2f' % tt, '-i', out, '-frames:v', '1', '-vf', 'scale=270:480', f]); ims.append(Image.open(f).convert('RGB'))
        t += d
    sheet = Image.new('RGB', (7 * 276, 960), 'white')
    for k, im in enumerate(ims): sheet.paste(im, ((k // 2) * 276, (k % 2) * 480))
    sheet.save(os.path.join(wd, 'frames.jpg'), quality=85)
    print(json.dumps({'video': out, 'seconds': round(adur(out), 2), 'size_bytes': os.path.getsize(out), 'scenes': dict(zip(SCENES, [round(d, 2) for d in durs])),
                      'caption': os.path.join(wd, 'caption.txt'), 'check_frames': os.path.join(wd, 'frames.jpg'), 'thumbnail_offset_ms': int((durs[0] + 1.3) * 1000), **mu}))
def next_id():
    done = {p['id'] for p in json.load(open(HERE + '/posted.json'))}; left = [i for i in ORDER if i not in done]
    return left[0] if left else None
if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'next': print(next_id() or 'NONE')
    elif cmd == 'plan': print(json.dumps(plan(THEMES[sys.argv[2]]), indent=1, ensure_ascii=False))
    elif cmd == 'still': still(THEMES[sys.argv[2]], sys.argv[3], float(sys.argv[4]), sys.argv[5])
    elif cmd == 'render': render(THEMES[sys.argv[2]], sys.argv[3])
    elif cmd == 'music': print(json.dumps(add_music(sys.argv[2], sys.argv[3], '', voice=(sys.argv[4] if len(sys.argv) > 4 else 'voice') != 'silent')))
    elif cmd == 'posted':
        p = json.load(open(HERE + '/posted.json')); p.append({'id': sys.argv[2], 'post': sys.argv[3], 'at': datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')})
        json.dump(p, open(HERE + '/posted.json', 'w'), indent=1)
