"""ComeOff Instagram post renderer.

Usage: python3 render.py posts.json out_dir
posts.json is a list of posts. Each post: {"file": "2026-12-17-a", "kind": <kind>, ...fields}. Text is plain text;
in headings, wrap a word in *stars* to colour it yellow. Output: 2160x2700 PNG (Instagram 4:5 at 2x).

Kinds and fields
  spotlight  title, sub, chips[<=4 short lines], scene: sunset|sky|dark|forest
  list       title, sub, rows[<=6 {name, right}], foot, theme: dark|sky
  cards      title, cards[<=3 {title, right, note}], foot, theme: sky|dark
  steps      title, sub, steps[3 {title, note}], theme: sky|dark
  fact       kicker, title, text, source, theme: dark|sunset|sky
  checklist  title, sub, items[<=5 short lines], theme: dark|sky
  plan       title, sub, panel, rows[<=5 {color: black|red|yellow|green|blue, title, note}]
  sos        title, sub, badge, foot
"""
import asyncio, html, json, pathlib, re, sys
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent
F = ROOT / 'fonts'
CSS = f"""
@font-face{{font-family:Marker;src:url('{F}/kaushan-script-latin-400-normal.woff2')}}
@font-face{{font-family:Kalam;font-weight:700;src:url('{F}/kalam-latin-700-normal.woff2')}}
@font-face{{font-family:Inter;font-weight:600;src:url('{F}/inter-latin-600-normal.woff2')}}
@font-face{{font-family:Inter;font-weight:700;src:url('{F}/inter-latin-700-normal.woff2')}}
@font-face{{font-family:Inter;font-weight:800;src:url('{F}/inter-latin-800-normal.woff2')}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1080px;height:1350px;overflow:hidden;font-family:Inter,sans-serif}}
.post{{position:relative;width:1080px;height:1350px;overflow:hidden}}
.logo{{position:absolute;top:48px;left:50%;transform:translateX(-50%);width:360px}}
.h{{position:absolute;left:0;right:0;text-align:center;font-family:Marker;line-height:1.05;transform:rotate(-4deg);padding:0 60px}}
.y{{color:#ffb81c}}
.light .y{{-webkit-text-stroke:3px #111}}
.swoosh{{display:block;margin:6px auto 0;width:420px;height:34px}}
.sub{{position:absolute;left:0;right:0;text-align:center;font-family:Kalam;font-weight:700;transform:rotate(-3deg);padding:0 110px;line-height:1.2}}
.foot{{position:absolute;left:0;right:0;bottom:40px;text-align:center;font:600 26px Inter;opacity:.9;padding:0 60px}}
.card{{background:#fffaee;border:5px solid #111;border-radius:30px;box-shadow:0 10px 0 #111}}
.pill{{display:inline-block;background:#ffb81c;color:#111;font:800 44px Inter;padding:22px 52px;border-radius:60px;border:4px solid #111;box-shadow:0 8px 0 #111}}
"""
SWOOSH = '<svg class="swoosh" viewBox="0 0 420 34"><path d="M6 24 C120 6 300 4 414 14" stroke="#ffb81c" stroke-width="12" fill="none" stroke-linecap="round"/></svg>'
BG = {
    'sky': 'background:linear-gradient(180deg,#0b63d0 0%,#2f95ee 38%,#8fd0fb 70%,#d9f1ff 100%)',
    'dark': 'background:radial-gradient(circle at 50% 20%,#2a2a30,#121214 70%)',
    'sunset': 'background:linear-gradient(180deg,#2d3f86 0%,#7b5aa6 28%,#f0834a 62%,#ffc35a 100%)',
    'forest': 'background:linear-gradient(180deg,#0f5132 0%,#2f8f5b 45%,#a8d98a 100%)',
}
LIGHT = {'sky'}
CLOUDS = '''<svg style="position:absolute;inset:0" viewBox="0 0 1080 1350"><g fill="#fff" opacity=".9"><ellipse cx="90" cy="330" rx="150" ry="34"/><ellipse cx="150" cy="305" rx="70" ry="40"/>
<ellipse cx="1000" cy="520" rx="160" ry="32"/><ellipse cx="950" cy="498" rx="70" ry="36"/></g></svg>'''
HILLS = '''<svg style="position:absolute;left:0;bottom:0" width="1080" height="560" viewBox="0 790 1080 560">
<path d="M0 1150 L170 1080 L300 1120 L470 1050 L640 1110 L800 1060 L1080 1130 V1350 H0Z" fill="#6f9fd8"/>
<path d="M0 1190 L220 1130 L420 1170 L620 1120 L860 1170 L1080 1140 V1350 H0Z" fill="#4f86c7"/>
<path d="M0 1240 C200 1200 420 1225 600 1215 C800 1200 950 1220 1080 1210 V1350 H0Z" fill="#3f8f2f"/>
<path d="M0 1290 C250 1260 500 1280 700 1270 C850 1262 980 1275 1080 1265 V1350 H0Z" fill="#2f7524"/></svg>'''
PEAK = '''<svg style="position:absolute;left:0;bottom:0" width="1080" height="460" viewBox="0 890 1080 460">
<circle cx="760" cy="1010" r="120" fill="#ffd36b"/>
<path d="M0 1080 C140 1060 220 1000 300 990 C380 980 420 1040 520 1050 C620 1060 700 1030 800 1050 C900 1070 980 1060 1080 1080 V1350 H0Z" fill="#fbe3c2" opacity=".75"/>
<path d="M0 1350 V1130 L160 1010 L260 1060 L420 860 L520 930 L600 880 L760 1100 L900 1060 L1080 1150 V1350Z" fill="#2c1e33"/></svg>'''
TREES = '''<svg style="position:absolute;left:0;bottom:0" width="1080" height="420" viewBox="0 930 1080 420"><g fill="#0b3b24">
''' + ''.join(f'<path d="M{x} 1350 L{x+40} {1150 - (x*37) % 120} L{x+80} 1350Z"/>' for x in range(-20, 1100, 70)) + '''</g>
<path d="M380 1350 C470 1290 560 1250 700 1230 C800 1216 900 1214 1080 1220" stroke="#2b2b2f" stroke-width="90" fill="none"/>
<path d="M380 1350 C470 1290 560 1250 700 1230 C800 1216 900 1214 1080 1220" stroke="#fff" stroke-width="5" stroke-dasharray="30 28" fill="none"/></svg>'''
DOT = {'black': '#111', 'red': '#e8240a', 'yellow': '#ffb81c', 'green': '#3f8f2f', 'blue': '#1764c0'}


def e(s):
    return html.escape(str(s or ''))


def head(s):
    return re.sub(r'\*([^*]+)\*', r'<span class="y">\1</span>', e(s))


def need(p, k, n=None):
    v = p.get(k)
    if v in (None, '', []):
        raise ValueError(f"{p.get('file')}: missing {k}")
    if n and isinstance(v, list) and len(v) > n:
        raise ValueError(f"{p.get('file')}: {k} has more than {n} items")
    return v


def page(theme, inner, scene=''):
    cls = 'light' if theme in LIGHT else ''
    logo = f'<img class="logo" src="file://{ROOT}/logo.png">'
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f'<div class="post {cls}" style="{BG[theme]}">{scene}{logo}{inner}</div></body></html>')


def title_block(p, theme, top=320, size=104, sub_top=None):
    col = '#111' if theme in LIGHT else '#fff'
    subcol = '#0d2a4d' if theme in LIGHT else '#eee'
    t = f'<div class="h" style="top:{top}px;font-size:{size}px;color:{col};text-shadow:0 5px 0 rgba(0,0,0,.18)">{head(p["title"])}{SWOOSH}</div>'
    if p.get('sub'):
        t += f'<div class="sub" style="top:{sub_top or top + 205}px;font-size:42px;color:{subcol}">{e(p["sub"])}</div>'
    return t


def build(p):
    k = p['kind']
    need(p, 'title')
    if k == 'spotlight':
        scene_name = p.get('scene', 'sunset')
        theme = scene_name if scene_name in BG else 'sunset'
        scene = {'sunset': PEAK, 'sky': CLOUDS + HILLS, 'dark': '', 'forest': TREES}[theme]
        chips = ''.join(f'<div style="background:rgba(255,255,255,.94);border:4px solid #111;border-radius:22px;padding:16px 26px;font:700 34px/1.25 Inter;color:#111;box-shadow:0 6px 0 #111;text-align:center">{e(c)}</div>'
                        for c in need(p, 'chips', 4))
        return page(theme, title_block(p, theme, 320, 108) + f'<div style="position:absolute;left:90px;right:90px;top:640px;display:grid;gap:18px;justify-items:center">{chips}</div>', scene)
    if k == 'list':
        theme = p.get('theme', 'dark')
        fg, acc, line = ('#fff', '#ffb81c', '#3a3a40') if theme == 'dark' else ('#111', '#b77900', '#0d2a4d55')
        rows = ''.join(f'<div style="display:flex;align-items:center;gap:26px;padding:20px 0;border-bottom:2px dashed {line}">'
                       f'<svg width="44" height="60" viewBox="0 0 52 72"><path d="M26 0C11.6 0 0 11.4 0 25.6 0 45 26 72 26 72S52 45 52 25.6C52 11.4 40.4 0 26 0Z" fill="#ffb81c" stroke="#111" stroke-width="3"/><circle cx="26" cy="25" r="10" fill="#121214"/></svg>'
                       f'<span style="flex:1;font:800 42px/1.15 Inter;color:{fg}">{e(r["name"])}</span><span style="font:400 48px Marker;color:{acc};white-space:nowrap">{e(r.get("right", ""))}</span></div>'
                       for r in need(p, 'rows', 6))
        foot = f'<div class="foot" style="color:{"#bbb" if theme == "dark" else "#0d2a4d"}">{e(p.get("foot", "comeoff.in"))}</div>'
        return page(theme, title_block(p, theme, 330, 100) + f'<div style="position:absolute;left:110px;right:110px;top:640px">{rows}</div>' + foot, CLOUDS if theme == 'sky' else '')
    if k == 'cards':
        theme = p.get('theme', 'sky')
        cards = ''.join(f'<div class="card" style="padding:28px 34px;display:grid;gap:8px"><div style="display:flex;justify-content:space-between;align-items:baseline;gap:20px">'
                        f'<span style="font:800 44px/1.15 Inter;color:#111">{e(c["title"])}</span><span style="font:400 50px Marker;color:#e8a100;white-space:nowrap">{e(c.get("right", ""))}</span></div>'
                        f'<div style="font:600 31px/1.3 Inter;color:#4a4438">{e(c.get("note", ""))}</div></div>' for c in need(p, 'cards', 3))
        foot = f'<div class="foot" style="color:#fff">{e(p.get("foot", "comeoff.in"))}</div>'
        return page(theme, title_block(p, theme, 320, 104) + f'<div style="position:absolute;left:90px;right:90px;top:{560 if not p.get("sub") else 620}px;display:grid;gap:28px">{cards}</div>' + foot,
                    (CLOUDS + HILLS) if theme == 'sky' else '')
    if k == 'steps':
        theme = p.get('theme', 'sky')
        st = ''.join(f'<div class="card" style="display:flex;gap:30px;align-items:center;padding:26px 34px">'
                     f'<span style="flex:none;width:96px;height:96px;border-radius:50%;background:#ffb81c;border:5px solid #111;display:flex;align-items:center;justify-content:center;font:400 58px Marker;color:#111">{i + 1}</span>'
                     f'<div><div style="font:800 44px/1.15 Inter;color:#111">{e(s["title"])}</div><div style="font:600 31px/1.25 Inter;color:#6b6150">{e(s.get("note", ""))}</div></div></div>'
                     for i, s in enumerate(need(p, 'steps', 3)))
        return page(theme, title_block(p, theme, 320, 104) + f'<div style="position:absolute;left:100px;right:100px;top:{580 if not p.get("sub") else 640}px;display:grid;gap:30px">{st}</div>',
                    (CLOUDS + HILLS) if theme == 'sky' else '')
    if k == 'fact':
        theme = p.get('theme', 'dark')
        col = '#111' if theme in LIGHT else '#fff'
        kick = f'<div style="position:absolute;top:300px;left:0;right:0;text-align:center;font:800 34px Inter;letter-spacing:.12em;color:#ffb81c">{e(p.get("kicker", "DID YOU KNOW?"))}</div>'
        src = f'<div style="margin-top:22px;font:600 26px Inter;color:#6b6150">Source: {e(p["source"])}</div>' if p.get('source') else ''
        body = f'<div class="card" style="position:absolute;left:90px;right:90px;top:660px;padding:46px 50px;font:700 42px/1.35 Inter;color:#111">{e(need(p, "text"))}{src}</div>'
        return page(theme, kick + title_block(p, theme, 380, 100) + body, PEAK if theme == 'sunset' else (CLOUDS if theme == 'sky' else ''))
    if k == 'checklist':
        theme = p.get('theme', 'dark')
        fg = '#fff' if theme == 'dark' else '#111'
        items = ''.join(f'<div style="display:flex;gap:26px;align-items:flex-start;padding:18px 0">'
                        f'<span style="flex:none;width:58px;height:58px;border-radius:16px;background:#ffb81c;border:4px solid #111;display:flex;align-items:center;justify-content:center">'
                        f'<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#111" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5 9-10"/></svg></span>'
                        f'<span style="font:700 40px/1.3 Inter;color:{fg}">{e(i)}</span></div>' for i in need(p, 'items', 5))
        return page(theme, title_block(p, theme, 320, 104) + f'<div style="position:absolute;left:110px;right:100px;top:{600 if not p.get("sub") else 640}px">{items}</div>'
                    + f'<div class="foot" style="color:{"#bbb" if theme == "dark" else "#0d2a4d"}">{e(p.get("foot", "comeoff.in"))}</div>', CLOUDS if theme == 'sky' else '')
    if k == 'plan':
        rows = ''.join(f'<div style="display:flex;gap:22px;align-items:flex-start;padding:14px 0"><span style="flex:none;width:34px;height:34px;border-radius:50%;background:{DOT.get(r.get("color"), "#111")};border:4px solid #111;margin-top:4px"></span>'
                       f'<div><div style="font:800 36px Inter;color:#111">{e(r["title"])}</div><div style="font:600 26px Inter;color:#6b6150">{e(r.get("note", ""))}</div></div></div>' for r in need(p, 'rows', 5))
        return page('sky', title_block(p, 'sky', 300, 100, 565) +
                    f'<div style="position:absolute;left:250px;width:580px;top:660px;height:820px;background:#fef5da;border:10px solid #111;border-radius:64px;padding:50px 46px;box-shadow:0 14px 0 rgba(0,0,0,.25)">'
                    f'<div style="font:400 40px Marker;color:#111;margin-bottom:10px">{e(p.get("panel", "Your ride plan"))}</div>{rows}</div>', CLOUDS)
    if k == 'sos':
        return page('dark', title_block(p, 'dark', 310, 104, 600) +
                    f'<div style="position:absolute;left:50%;top:760px;transform:translateX(-50%);width:400px;height:400px;border-radius:50%;background:#e8240a;border:12px solid #fff;'
                    f'box-shadow:0 0 0 30px rgba(232,36,10,.25),0 0 0 70px rgba(232,36,10,.12);display:flex;align-items:center;justify-content:center;font:800 {130 if len(p.get("badge", "SOS")) <= 3 else 80}px Inter;color:#fff">{e(p.get("badge", "SOS"))}</div>'
                    f'<div class="foot" style="color:#bbb">{e(p.get("foot", "comeoff.in"))}</div>')
    raise ValueError(f'unknown kind {k}')


async def main(spec, out):
    posts = json.loads(pathlib.Path(spec).read_text())
    out = pathlib.Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    pages = [(p['file'], build(p)) for p in posts]
    async with async_playwright() as pw:
        exe = next((x for x in ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'] if pathlib.Path(x).exists()), None)
        b = await pw.chromium.launch(executable_path=exe, args=['--allow-file-access-from-files']) if exe else await pw.chromium.launch(args=['--allow-file-access-from-files'])
        pg = await b.new_page(viewport={'width': 1080, 'height': 1350}, device_scale_factor=2)
        for name, doc in pages:
            f = out / f'_{name}.html'; f.write_text(doc)
            await pg.goto(f'file://{f}'); await pg.evaluate('document.fonts.ready'); await pg.wait_for_timeout(250)
            # flag text that spills past the bottom of the post
            over = await pg.evaluate("[...document.querySelectorAll('.card,.h,.sub,div')].some(n=>n.getBoundingClientRect().bottom>1352&&n.textContent.trim()&&getComputedStyle(n).position!=='static')")
            await pg.screenshot(path=str(out / f'{name}.png'))
            f.unlink()
            print(('OVERFLOW ' if over else 'ok ') + name)
        await b.close()

if __name__ == '__main__':
    asyncio.run(main(sys.argv[1], sys.argv[2]))
