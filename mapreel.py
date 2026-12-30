#!/usr/bin/env python3
"""ComeOff map reel: five rides drawn one after another on a satellite map, with a running km counter.
  python3 mapreel.py frames <theme> <outdir>     -> a few full-size check frames
  python3 mapreel.py render <theme> <out.mp4>    -> the silent video (add music afterwards)
Facts (names, km, ride time, route shapes) come only from rides.json and routes.jsonl."""
import json, math, os, subprocess, sys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
LON0, LON1, LAT0, LAT1 = 73.45, 81.05, 6.12, 19.28
HERE = os.path.dirname(os.path.abspath(__file__))
INTER = '/usr/share/fonts/opentype/inter/Inter-%s.otf'
LORA = '/usr/share/fonts/truetype/google-fonts/Lora-Italic-Variable.ttf'
GOLD = (99, 207, 242)        # BGR of #f2cf63
ORANGE = (60, 150, 255)      # BGR of #ff963c
WHITE = (255, 255, 255)
START = (77.5946, 12.9716, 'Bengaluru')
CITIES = [(80.27, 13.08, 'Chennai', 't'), (76.64, 12.30, 'Mysuru', 'b'), (74.86, 12.91, 'Mangaluru', 'r'), 
          (76.96, 11.00, 'Coimbatore', 'r'),
          (79.42, 13.63, 'Tirupati', 't')]
T_INTRO, T_DRAW, T_HOLD, T_OUTRO = 1.8, 2.7, 1.5, 5.0
CYAN = (226, 226, 60)         # BGR of ComeOff's cyan
# where a destination's name sits relative to its dot (dx, dy, anchor) when the default would run into another name
LABELS = {'jog': (14, -30, 'l'), 'murudeshwar': (-10, 34, 'l'), 'gokarna': (-12, -34, 'l'), 'mahabalipuram': (14, -34, 'r'), 'pondicherry': (14, 36, 'r')}


def xy(lon, lat):
    return ((lon - LON0) / (LON1 - LON0) * W, (LAT1 - lat) / (LAT1 - LAT0) * H)


def font(kind, size):
    if kind == 'serif':
        f = ImageFont.truetype(LORA, size)
        try: f.set_variation_by_axes([500])
        except Exception: pass
        return f
    return ImageFont.truetype(INTER % kind, size)


_cache = {}
def text_mask(s, kind, size, track=0):
    """White-on-black mask of a line of text, with optional letter spacing."""
    key = (s, kind, size, track)
    if key in _cache: return _cache[key]
    f = font(kind, size)
    if track:
        ws = [f.getlength(c) for c in s]; tw = int(sum(ws) + track * (len(s) - 1)) + 8
    else:
        tw = int(f.getlength(s)) + 8
    asc, desc = f.getmetrics(); th = asc + desc + 8
    im = Image.new('L', (tw, th), 0); d = ImageDraw.Draw(im)
    if track:
        x = 4
        for c, w in zip(s, ws): d.text((x, 4), c, font=f, fill=255); x += w + track
    else:
        d.text((4, 4), s, font=f, fill=255)
    m = np.asarray(im, dtype=np.float32) / 255
    _cache[key] = m
    return m


def put(frame, mask, cx, cy, color, alpha=1.0, shadow=0.55, anchor='c'):
    """Blend a text mask onto the frame, centred on (cx, cy) (or left/right anchored), with a soft dark shadow."""
    if alpha <= 0.003: return
    h, w = mask.shape
    x0 = int(round(cx - w / 2)) if anchor == 'c' else int(round(cx)) if anchor == 'l' else int(round(cx - w)); y0 = int(round(cy - h / 2))
    if shadow:
        pad = 14; sm = cv2.GaussianBlur(cv2.copyMakeBorder(mask, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0), (0, 0), 6) * shadow * alpha
        blend(frame, sm, x0 - pad, y0 - pad + 2, (0, 0, 0))
    blend(frame, mask * alpha, x0, y0, color)


def blend(frame, m, x0, y0, color):
    h, w = m.shape
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if xa >= xb or ya >= yb: return
    mm = m[ya - y0:yb - y0, xa - x0:xb - x0][..., None]
    reg = frame[ya:yb, xa:xb]
    reg[:] = reg * (1 - mm) + np.array(color, np.float32) * mm


def smooth(pts, n=14):
    """Catmull-Rom through the route points so the line curves like a road, not a zigzag."""
    p = np.array(pts, np.float64); p = np.vstack([p[0], p, p[-1]]); out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-2]); return np.array(out)


def ease(t):
    t = min(max(t, 0), 1); return t * t * (3 - 2 * t)


def partial(line, cum, frac):
    """The first frac of a polyline by length, and its head point."""
    d = cum[-1] * frac; k = int(np.searchsorted(cum, d))
    if k <= 0: return line[:1], line[0]
    if k >= len(line): return line, line[-1]
    a, b = line[k - 1], line[k]; u = (d - cum[k - 1]) / max(cum[k] - cum[k - 1], 1e-9); head = a + (b - a) * u
    return np.vstack([line[:k], head]), head


def glow(frame, pts, color, core=4, strength=1.0):
    """Add a glowing line: a wide soft halo, a tighter one and a bright core."""
    if len(pts) < 2: return
    x0, y0 = np.floor(pts.min(0)).astype(int) - 70; x1, y1 = np.ceil(pts.max(0)).astype(int) + 70
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if x1 <= x0 or y1 <= y0: return
    m = np.zeros((y1 - y0, x1 - x0), np.uint8)
    q = np.round((pts - [x0, y0]) * 8).astype(np.int32).reshape(-1, 1, 2)
    cv2.polylines(m, [q], False, 255, core + 5, cv2.LINE_AA, 3)
    wide = cv2.GaussianBlur(m, (0, 0), 16).astype(np.float32) / 255; tight = cv2.GaussianBlur(m, (0, 0), 5).astype(np.float32) / 255
    c = np.zeros_like(m); cv2.polylines(c, [q], False, 255, core, cv2.LINE_AA, 3); c = c.astype(np.float32) / 255
    reg = frame[y0:y1, x0:x1]; col = np.array(color, np.float32)
    reg += (wide * 0.55 + tight * 0.75)[..., None] * col * strength
    hot = np.array([200, 235, 255], np.float32)          # warm white core
    cc = (c * strength)[..., None]; reg[:] = reg * (1 - cc * 0.9) + hot * cc * 0.9
    np.clip(reg, 0, 255, out=reg)


def dot(frame, x, y, r, color, halo=0.0, halo_color=None):
    x0, y0, x1, y1 = int(x - 90), int(y - 90), int(x + 90), int(y + 90); x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if x1 <= x0 or y1 <= y0: return
    reg = frame[y0:y1, x0:x1]
    if halo > 0:
        m = np.zeros(reg.shape[:2], np.uint8); cv2.circle(m, (int(round((x - x0) * 8)), int(round((y - y0) * 8))), int(r * 2.2 * 8), 255, -1, cv2.LINE_AA, 3)
        g = cv2.GaussianBlur(m, (0, 0), 14).astype(np.float32) / 255
        reg += g[..., None] * np.array(halo_color or color, np.float32) * halo; np.clip(reg, 0, 255, out=reg)
    m = np.zeros(reg.shape[:2], np.uint8); cv2.circle(m, (int(round((x - x0) * 8)), int(round((y - y0) * 8))), int(r * 8), 255, -1, cv2.LINE_AA, 3)
    mm = (m.astype(np.float32) / 255)[..., None]; reg[:] = reg * (1 - mm) + np.array(color, np.float32) * mm


def load(theme):
    R = json.load(open(os.path.join(HERE, 'rides.json'))); T = {t['id']: t for t in json.load(open(os.path.join(HERE, 'themes.json')))}
    shapes = {}
    for l in open(os.path.join(HERE, 'routes.jsonl')):
        d = json.loads(l); shapes.setdefault(d['id'], d)
    rides = []
    for rid in sorted(T[theme]['rides'], key=lambda r: R[r]['km']):
        r = R[rid]; co = shapes[rid]['co']
        line = smooth([xy(lon, lat) for lon, lat in co]); seg = np.hypot(*np.diff(line, axis=0).T); cum = np.concatenate([[0], np.cumsum(seg)])
        name = r['name'].split(' (')[0].split(',')[0]
        rides.append(dict(id=rid, name=name, km=int(round(r['km'])), mins=int(r['mins']), line=line, cum=cum, end=line[-1]))
    return T[theme], rides


def background():
    im = cv2.imread(os.path.join(HERE, 'bm.jpg')); im = cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32)
    im = np.clip((im - 20) * 0.86, 0, 255)                                   # a little darker, like dusk from orbit
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]; xx = np.linspace(-1, 1, W, dtype=np.float32)[None, :, None]
    top = np.clip(1 - yy / 0.30, 0, 1) ** 1.3 * 0.82; bot = np.clip((yy - 0.63) / 0.22, 0, 1) ** 1.2 * 0.9; side = np.abs(xx) ** 3 * 0.35
    im *= (1 - top) * (1 - bot) * (1 - side)
    # small place names, drawn once
    for lon, lat, nm, side_ in CITIES:
        x, y = xy(lon, lat); dot(im, x, y, 3.2, (215, 215, 215)); m = text_mask(nm, 'Medium', 23)
        if side_ == 'r': put(im, m, x + 9, y, (205, 205, 205), 0.85, 0.5, 'l')
        elif side_ == 'l': put(im, m, x - 9, y, (205, 205, 205), 0.85, 0.5, 'r')
        elif side_ == 't': put(im, m, x, y - 22, (205, 205, 205), 0.85, 0.5)
        else: put(im, m, x, y + 24, (205, 205, 205), 0.85, 0.5)
    return im


def paste_logo(f, logo, cx, y0, lh, a):
    lw = int(logo.shape[1] * lh / logo.shape[0]); lg = cv2.resize(logo, (lw, lh), interpolation=cv2.INTER_AREA).astype(np.float32)
    x0 = int(cx - lw / 2); al = lg[..., 3:4] / 255 * a; f[y0:y0 + lh, x0:x0 + lw] = f[y0:y0 + lh, x0:x0 + lw] * (1 - al) + lg[..., :3] * al


def pill(f, cx, cy, w, h, color, a):
    x0, y0 = int(cx - w / 2), int(cy - h / 2); m = np.zeros((h, w), np.uint8); r = h // 2
    cv2.rectangle(m, (r, 0), (w - r, h), 255, -1); cv2.circle(m, (r, r), r, 255, -1, cv2.LINE_AA); cv2.circle(m, (w - r - 1, r), r, 255, -1, cv2.LINE_AA)
    blend(f, m.astype(np.float32) / 255 * a, x0, y0, color)


def hm(mins):
    return '%dH %02dM' % (mins // 60, mins % 60)


def label_side(r):
    return 'r' if r['end'][0] > xy(START[0], START[1])[0] else 'l'


class Reel:
    def __init__(self, theme):
        self.theme, self.rides = load(theme)
        self.bg = background(); self.done = self.bg.copy(); self.ndone = 0
        self.total = sum(r['km'] for r in self.rides); self.n = len(self.rides)
        self.dur = T_INTRO + self.n * (T_DRAW + T_HOLD) + T_OUTRO
        self.logo = cv2.imread(os.path.join(HERE, 'logo.png'), cv2.IMREAD_UNCHANGED)
        self.head = ('%s FROM BENGALURU' % self.theme['words']).upper()

    def finish(self, k):
        """Bake rides up to k into the still layer (a calmer glow than the live one)."""
        while self.ndone < k:
            r = self.rides[self.ndone]; glow(self.done, r['line'], ORANGE, 3, 0.62); self.ndone += 1

    def end_label(self, f, r, a):
        x, y = r['end']; dot(f, x, y, 6.5, WHITE, 0.7 * a, ORANGE)
        m = text_mask(r['name'], 'Bold', 31)
        # coast destinations sit near the frame edge: put the name on the inland side, just above the line
        pos = LABELS.get(r['id'])
        if pos: put(f, m, x + pos[0], y + pos[1], WHITE, a, 0.7, pos[2])
        elif label_side(r) == 'r': put(f, m, min(x + 14, W - 24), y - 34, WHITE, a, 0.7, 'r')
        else: put(f, m, max(x - 14, 24), y - 34, WHITE, a, 0.7, 'l')

    def frame(self, t):
        i = int((t - T_INTRO) // (T_DRAW + T_HOLD)) if t >= T_INTRO else -1
        outro = i >= self.n; i = min(i, self.n)
        self.finish(max(i, 0) if not outro else self.n)
        f = self.done.copy()
        sx, sy = xy(START[0], START[1]); big = '%d rides' % self.n
        for r in self.rides[:self.ndone]: self.end_label(f, r, 1.0)
        title = sub = ''; ta = 1.0
        if i < 0:                                              # intro
            title, sub = 'Where to, this long weekend?', 'FIVE RIDES FROM BENGALURU'; ta = ease((t - 0.35) / 0.6); line2 = 'ONE WAY, FROM MG ROAD'
        elif not outro:
            r = self.rides[i]; lt = t - T_INTRO - i * (T_DRAW + T_HOLD); p = ease(lt / T_DRAW)
            pts, head = partial(r['line'], r['cum'], p); glow(f, pts, ORANGE, 4, 1.0)
            if p < 1: dot(f, head[0], head[1], 8, (225, 250, 255), 1.0, (90, 190, 255))
            self.end_label(f, r, ease((lt - T_DRAW + 0.15) / 0.4))
            big = '{:,} km'.format(int(round(r['km'] * p))); title, sub = 'Bengaluru to ' + r['name'], '%s RIDING TIME' % hm(r['mins'])   # each ride counts its own distance from zero
            ta = min(ease(lt / 0.35), ease((T_DRAW + T_HOLD - lt) / 0.3)); line2 = 'RIDE %d OF %d  ·  ONE WAY' % (i + 1, self.n)
        else:
            lt = t - T_INTRO - self.n * (T_DRAW + T_HOLD); ta = ease(lt / 0.5); line2 = 'FIVE RIDES  ·  ONE WAY'
        # Bengaluru: always on top of the lines
        pulse = 0.55 + 0.25 * math.sin(t * 3.2); dot(f, sx, sy, 8.5, WHITE, pulse, (90, 190, 255))
        put(f, text_mask(START[2], 'Bold', 31), sx - 14, sy + 32, WHITE, 1, 0.75, 'r')
        # top block: the ComeOff logo stays on screen for the whole reel
        a0 = ease(t / 0.7)
        if not outro:
            paste_logo(f, self.logo, W / 2, 118, 118, a0)
            put(f, text_mask(self.head, 'SemiBold', 30, 5), W / 2, 296, WHITE, a0 * 0.95)
            put(f, text_mask(big, 'Bold', 104), W / 2, 382, WHITE, a0)
            put(f, text_mask(line2, 'SemiBold', 27, 4), W / 2, 462, GOLD, a0)
        # bottom block (kept above Instagram's caption area)
        if not outro:
            put(f, text_mask(title, 'serif', 66), W / 2, 1368, WHITE, ta)
            put(f, text_mask(sub, 'SemiBold', 28, 5), W / 2, 1444, GOLD, ta)
        else:
            # closing card: the map dims and the brand and the link take over
            f *= 1 - 0.82 * ta
            paste_logo(f, self.logo, W / 2, 560, 290, ta)
            tot = int(round(self.total * ease((lt - 0.2) / 1.3)))            # the overall total appears only here
            put(f, text_mask('{:,} km'.format(tot), 'Bold', 150), W / 2, 960, WHITE, ta)
            put(f, text_mask('OF RIDING ACROSS %d RIDES' % self.n, 'SemiBold', 28, 5), W / 2, 1066, GOLD, ta)
            put(f, text_mask('Planned and ready for you', 'serif', 72), W / 2, 1180, WHITE, ta)
            put(f, text_mask('on ComeOff. It\u2019s free.', 'serif', 72), W / 2, 1268, WHITE, ta)
            pill(f, W / 2, 1400, 520, 104, CYAN, ta); put(f, text_mask('comeoff.in', 'Bold', 58), W / 2, 1398, (20, 20, 20), ta, 0)
            put(f, text_mask('ROUTE  ·  STOPS  ·  TIMINGS  ·  GROUP RIDES', 'SemiBold', 26, 4), W / 2, 1506, GOLD, ta)
        # progress bar, the link, and credits
        bw, by = 600, 1508; bx = (W - bw) // 2; pr = min(t / self.dur, 1)
        if not outro:
            cv2.rectangle(f, (bx, by), (bx + bw, by + 4), (120, 120, 120), -1); cv2.rectangle(f, (bx, by), (bx + int(bw * pr), by + 4), GOLD, -1)
            a_, b_ = text_mask('Plan it free on ', 'SemiBold', 31), text_mask('comeoff.in', 'Bold', 31); tw = a_.shape[1] + b_.shape[1] - 8; x0 = (W - tw) / 2
            put(f, a_, x0, 1560, WHITE, a0, 0.6, 'l'); put(f, b_, x0 + a_.shape[1] - 8, 1560, CYAN, a0, 0.6, 'l')
        put(f, text_mask('Imagery: NASA Blue Marble / GIBS  ·  Routes: OpenStreetMap', 'Medium', 17), W / 2, 1606, (170, 170, 170), 0.8, 0.4)
        if t < 0.5: f *= ease(t / 0.5)                         # open from black
        if t > self.dur - 0.35: f *= ease((self.dur - t) / 0.35)
        return np.clip(f, 0, 255).astype(np.uint8)


def main():
    cmd, theme, out = sys.argv[1], sys.argv[2], sys.argv[3]
    R = Reel(theme)
    if cmd == 'frames':
        os.makedirs(out, exist_ok=True); step = T_DRAW + T_HOLD
        ts = [1.4, T_INTRO + 1.6, T_INTRO + step * 1 + 3.4, T_INTRO + step * 3 + 2.0, T_INTRO + step * 4 + 3.6, R.dur - 1.5]
        ims = [R.frame(t) for t in ts]
        for k, im in enumerate(ims): cv2.imwrite(os.path.join(out, 'f%d.jpg' % k), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
        sheet = np.hstack([cv2.resize(im, (360, 640), interpolation=cv2.INTER_AREA) for im in ims]); cv2.imwrite(os.path.join(out, 'sheet.jpg'), sheet)
        print('duration %.1fs, total %d km' % (R.dur, R.total), [(r['name'], r['km'], hm(r['mins'])) for r in R.rides])
    else:
        tmp = out.replace('.mp4', '.part.mp4'); n = int(round(R.dur * FPS))
        p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', '%dx%d' % (W, H), '-r', str(FPS), '-i', '-',
                              '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', tmp], stdin=subprocess.PIPE)
        for k in range(n): p.stdin.write(R.frame(k / FPS).tobytes())
        p.stdin.close()
        if p.wait() != 0: sys.exit('ffmpeg failed')
        os.replace(tmp, out); print('wrote', out, '%d frames, %.1fs' % (n, R.dur))


if __name__ == '__main__':
    main()
