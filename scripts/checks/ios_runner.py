"""Runs beside the simulated iPhone (also covers the group ride board): reads the in-app test's log, joins the ride as two riders on comeoff.in, moves the phone."""
import asyncio, json, os, re, subprocess, sys, time
from playwright.async_api import async_playwright
UDID, LOG = sys.argv[1], sys.argv[2]
R = []; os.makedirs('out', exist_ok=True)
def ok(n, c, d=''):
    R.append({'name': n, 'ok': bool(c), 'detail': str(d)[:400]}); print(('PASS ' if c else 'FAIL ') + n + ('' if c else ' :: ' + str(d)[:400]), flush=True)
def sh(c): return subprocess.run(c, shell=True, capture_output=True, text=True).stdout
def log(): 
    try: return open(LOG, errors='replace').read()
    except Exception: return ''
def geo(lat, lon): sh(f'xcrun simctl location {UDID} set {lat},{lon}')
seen = set()
def shots():
    for m in re.finditer(r'IOSTEST-SHOT (\w+)', log()):
        if m.group(1) not in seen: seen.add(m.group(1)); sh(f'xcrun simctl io {UDID} screenshot out/ios-{m.group(1)}.png')
async def wait_log(pat, secs):
    t = time.time() + secs
    while time.time() < t:
        shots(); m = re.search(pat, log())
        if m: return m
        await asyncio.sleep(1)
    return None
async def txt(pg, s):
    try: return (await pg.inner_text(s, timeout=3000)).replace('\n', ' | ')
    except Exception: return ''
GATE_OFF = "Object.defineProperty(window,'COMEOFF_SIGNIN_REQUIRED',{get:()=>false,set(){},configurable:false});"
async def main():
    geo(12.9756, 77.6067)
    m = await wait_log(r'IOSTEST-CODE (\w{8})', 240)
    if not m: ok('Phone produced a ride code', False, log()[-600:]); return
    code = m.group(1)
    geo(12.9760, 77.6067); time.sleep(2)  # one first GPS fix, then the phone stands still
    async with async_playwright() as p:
        b = await p.chromium.launch(); riders = {}
        for nm, ll in [('Ravi', (12.9698, 77.7499)), ('Arjun', (13.1007, 77.5963))]:
            c = await b.new_context(viewport={'width': 390, 'height': 844}, geolocation={'latitude': ll[0], 'longitude': ll[1]}, permissions=['geolocation'])
            await c.add_init_script(GATE_OFF); pg = await c.new_page()
            await pg.goto('https://comeoff.in/?ride=' + code, wait_until='domcontentloaded'); await pg.wait_for_timeout(3000)
            await pg.fill('#myName', nm); await pg.click('#joinBtn')
            try: await pg.wait_for_function("document.querySelector('#netState').textContent==='Connected'", timeout=45000); j = True
            except Exception: j = False
            ok(f'{nm} joins from comeoff.in over the real relays', j); riders[nm] = pg
        rv = riders['Ravi']; await rv.wait_for_timeout(30000)
        ro = await txt(rv, '#roster'); ok('Ravi sees the iPhone leader while it stands still', 'iPhone' in ro and 'km' in ro, ro[:300])
        before = ro
        for k in range(1, 9): geo(12.9756 + 0.009*k, 77.6067); await asyncio.sleep(1.5)
        await rv.wait_for_timeout(10000); after = await txt(rv, '#roster')
        ok('iPhone live location reaches riders as it moves', after != before, f'{before[:150]} || {after[:150]}')
        await rv.click('#moreBtn'); await rv.click('[data-q="Slow down"]')
        s = await wait_log(r'IOSTEST-SOS-SENT', 120); await rv.wait_for_timeout(5000)
        sb = await txt(rv, '#banner'); ok('Hold-SOS on the iPhone reaches Ravi', bool(s) and 'SOS' in sb.upper() and 'iPhone' in sb, sb[:200])
        await rv.screenshot(path='out/rider-ravi.png')
        # background: bring Safari to the front, keep moving the phone
        await wait_log(r'IOSTEST-BEAT', 30)
        sh(f'xcrun simctl launch {UDID} com.apple.mobilesafari'); await asyncio.sleep(6); sh(f'xcrun simctl io {UDID} screenshot out/ios-background.png')
        before = await txt(rv, '#roster')
        for k in range(1, 10): geo(13.0476 + 0.009*k, 77.6067); await asyncio.sleep(2)
        await rv.wait_for_timeout(15000); after = await txt(rv, '#roster')
        ok('Background: iPhone keeps sharing location with the app hidden', after != before, f'{before[:150]} || {after[:150]}')
        beats = re.findall(r'IOSTEST-BEAT \d+ hidden=true net=(\S+)', log()); print('background beats:', beats[-5:])
        sh(f'xcrun simctl launch {UDID} in.comeoff.app'); await asyncio.sleep(6)
        last = re.findall(r'IOSTEST-BEAT \d+ hidden=(\w+) net=([^\n]*)', log())
        ok('Back from background: ride still connected', bool(last) and last[-1][1].strip().startswith('Connected'), last[-3:])
        sh(f'xcrun simctl io {UDID} screenshot out/ios-back.png'); await b.close()
asyncio.run(main())
shots()
for m in re.finditer(r'IOSTEST\|([^|]*)\|(PASS|FAIL)\|([^\n]*)', log()):
    R.append({'name': m.group(1), 'ok': m.group(2) == 'PASS', 'detail': m.group(3)}); print(m.group(2), m.group(1), '' if m.group(2) == 'PASS' else ':: ' + m.group(3))
errs = [l for l in log().splitlines() if re.search(r'\[error\].*(TypeError|ReferenceError|SyntaxError|Uncaught)', l)]
ok('No JavaScript errors in the app log', not errs, errs[:4])
json.dump(R, open('out/results.json', 'w'), indent=1); open('out/ios-log.txt', 'w').write(log())
print(f"{sum(r['ok'] for r in R)}/{len(R)} passed")
