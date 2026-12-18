"""Android check: the released ComeOff.apk on an Android 14 emulator, driven like a rider would,
leading a live group ride that two riders join on comeoff.in over the real relays."""
import asyncio, json, os, re, subprocess, time, urllib.request
import websockets
from playwright.async_api import async_playwright
PKG = 'in.comeoff.app'
OUT = 'out'; os.makedirs(OUT, exist_ok=True)
R = []
def ok(name, cond, detail=''):
    R.append({'name': name, 'ok': bool(cond), 'detail': str(detail)[:400]})
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else '  ::  ' + str(detail)[:400]), flush=True)
def sh(cmd, t=120):
    try: return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t).stdout
    except Exception as e: return ''
def adb(a, t=120): return sh('adb ' + a, t)
def shot(n): sh(f'adb exec-out screencap -p > {OUT}/{n}.png')
def geo(lat, lon): adb(f'emu geo fix {lon} {lat}')
def ui():
    adb('shell uiautomator dump /sdcard/ui.xml', 60); return adb('shell cat /sdcard/ui.xml')
def nodes(xml):
    for m in re.finditer(r'<node [^>]*?text="([^"]*)"[^>]*?class="([^"]*)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml):
        yield m.group(1), m.group(2), tuple(map(int, m.groups()[2:]))
def allow_dialogs(rounds=4):
    hit = []
    for _ in range(rounds):
        xml = ui(); done = False
        for txt, cls, (x1, y1, x2, y2) in nodes(xml):
            if txt in ('While using the app', 'Only this time', 'Allow', 'ALLOW', 'Allow all the time') and 'Button' in cls:
                adb(f'shell input tap {(x1+x2)//2} {(y1+y2)//2}'); hit.append(txt); done = True; time.sleep(1.5); break
        if not done: break
    return hit
def resumed(): return PKG in adb('shell dumpsys activity activities | grep -E "mResumedActivity|topResumedActivity"')
def launch(): adb(f'shell monkey -p {PKG} -c android.intent.category.LAUNCHER 1'); time.sleep(6)
def webview_box():
    for txt, cls, b in nodes(ui()):
        if cls == 'android.webkit.WebView': return b
    return (0, 0, 1080, 2400)
GATE_OFF = "Object.defineProperty(window,'COMEOFF_SIGNIN_REQUIRED',{get:()=>false,set(){},configurable:false});"

class WV:
    """Minimal DevTools client for the app's WebView (Android WebView has no browser-level endpoint)."""
    def __init__(self, ws): self.ws = ws; self.i = 0
    async def cmd(self, method, params=None):
        self.i += 1; i = self.i
        await self.ws.send(json.dumps({'id': i, 'method': method, 'params': params or {}}))
        while True:
            m = json.loads(await asyncio.wait_for(self.ws.recv(), 60))
            if m.get('id') == i:
                if 'error' in m: raise RuntimeError(m['error'])
                return m.get('result', {})
    async def evaluate(self, expr, arg=None):
        if arg is not None: expr = f'({expr})({json.dumps(arg)})'
        r = await self.cmd('Runtime.evaluate', {'expression': expr, 'awaitPromise': True, 'returnByValue': True})
        if 'exceptionDetails' in r: raise RuntimeError(str(r['exceptionDetails'].get('exception', {}).get('description', r['exceptionDetails'].get('text')))[:300])
        return r.get('result', {}).get('value')
    async def eval_on_selector_all(self, sel, fn): return await self.evaluate(f'({fn})([...document.querySelectorAll({json.dumps(sel)})])')
    async def count(self, sel): return await self.evaluate(f'document.querySelectorAll({json.dumps(sel)}).length')
    async def fill(self, sel, v): return await self.evaluate("a=>{const e=document.querySelector(a[0]);e.focus();e.value=a[1];e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}", [sel, v])
    async def inner_text(self, sel, timeout=0):
        v = await self.evaluate(f'(()=>{{const e=document.querySelector({json.dumps(sel)});return e?e.innerText:null}})()')
        if v is None: raise RuntimeError('missing ' + sel)
        return v
    async def wait_for_function(self, expr, timeout=30000):
        t = time.time() + timeout/1000
        while time.time() < t:
            try:
                if await self.evaluate(f'!!({expr})'): return True
            except Exception: pass
            await asyncio.sleep(0.7)
        raise TimeoutError(expr)
    async def wait_for_selector(self, sel, timeout=30000): return await self.wait_for_function(f'document.querySelector({json.dumps(sel)})', timeout)
    async def wait_for_timeout(self, ms): await asyncio.sleep(ms/1000)
    async def add_init_script(self, js): await self.cmd('Page.addScriptToEvaluateOnNewDocument', {'source': js})
    async def reload(self): await self.cmd('Page.reload', {'ignoreCache': True}); await asyncio.sleep(3)

async def connect(p):
    pid = adb(f'shell pidof {PKG}').strip().split()
    socks = adb('shell cat /proc/net/unix | grep -o "webview_devtools_remote_[0-9]*"')
    print('pid', pid, 'devtools sockets:', socks.split(), flush=True)
    sock = ('webview_devtools_remote_' + pid[0]) if pid else (socks.split() or [''])[0]
    adb('forward --remove-all'); adb(f'forward tcp:9222 localabstract:{sock}')
    last = None
    for _ in range(25):
        try:
            lst = json.loads(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=5).read())
            pages = [x for x in lst if x.get('type') == 'page' and x.get('url', '').startswith('https://localhost')]
            if pages:
                ws = await websockets.connect(pages[0]['webSocketDebuggerUrl'], max_size=2**26, open_timeout=20, ping_interval=None)
                w = WV(ws); await w.cmd('Runtime.enable'); await w.cmd('Page.enable')
                return None, w
            last = [x.get('url') for x in lst]
        except Exception as e: last = repr(e)
        await asyncio.sleep(2)
    raise RuntimeError(f'no WebView page found: {last}')

async def tap_el(pg, sel, long_ms=0):
    r = await pg.evaluate("s=>{const e=document.querySelector(s);if(!e)return null;e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2,devicePixelRatio]}", sel)
    if not r: return False
    await asyncio.sleep(0.6)
    r = await pg.evaluate("s=>{const b=document.querySelector(s).getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2,devicePixelRatio]}", sel)
    x1, y1, x2, y2 = webview_box(); x = int(x1 + r[0]*r[2]); y = int(y1 + r[1]*r[2])
    if long_ms: adb(f'shell input swipe {x} {y} {x} {y} {long_ms}')
    else: adb(f'shell input tap {x} {y}')
    return True

async def txt(pg, sel):
    try: return (await pg.inner_text(sel)).replace('\n', ' | ')
    except Exception: return ''

async def main():
    # ---- install ----
    o = adb('install -r -g ComeOff.apk', 300)
    ok('APK installs on Android 14', 'Success' in o, o[-200:])
    for perm in ['ACCESS_FINE_LOCATION', 'ACCESS_COARSE_LOCATION', 'POST_NOTIFICATIONS', 'RECORD_AUDIO']:
        adb(f'shell pm grant {PKG} android.permission.{perm}')
    adb('logcat -c'); geo(12.9756, 77.6067)
    launch(); time.sleep(4); shot('01-launch')
    ok('App opens and stays open', resumed() and adb(f'shell pidof {PKG}').strip(), adb('shell dumpsys activity activities | grep -E "Resumed"')[:300])
    async with async_playwright() as p:
        b, pg = await connect(p)
        ok('App screen is reachable for testing (WebView debugging on)', True)
        await pg.wait_for_timeout(2000)
        gate = await pg.evaluate("(()=>{const g=document.getElementById('gate');return g&&!g.hidden&&getComputedStyle(g).display!=='none'})()")
        ok('Sign-in screen shows first (sign-in required)', gate)
        gt = await txt(pg, '#gate'); ok('Sign-in screen offers phone sign-in', 'phone' in gt.lower() or 'mobile' in gt.lower(), gt[:200])
        shot('02-signin')
        # ---- Explore (sign-in switched off for this test only) ----
        await pg.add_init_script(GATE_OFF); await pg.reload(); await pg.wait_for_timeout(5000)
        try: print('APP SEES:', await pg.evaluate('JSON.stringify(window.__co&&__co.nat?__co.nat():null)'), flush=True)
        except Exception as e: print('APP SEES: error', e)
        n = await pg.count('#list .card'); ok('Explore lists rides', n > 5, n)
        ok('Top pick card shows', await pg.count('#tpk .tpick') == 1)
        rails = await pg.count('#tpk .rail'); ok('Mood rows show', rails >= 2, rails)
        await pg.evaluate("document.querySelectorAll('#tpk img,#list img').forEach(i=>i.loading='eager')"); await pg.wait_for_timeout(3000)
        broken = await pg.evaluate("[...document.querySelectorAll('#tpk img,#list img')].filter(i=>!i.complete||!i.naturalWidth).length")
        total = await pg.evaluate("document.querySelectorAll('#tpk img,#list img').length")
        ok('Ride photos load inside the app', total > 5 and broken == 0, f'{broken} broken of {total}')
        hs = await pg.eval_on_selector_all('#list .card', 'e=>[...new Set(e.map(x=>Math.round(x.getBoundingClientRect().height)))]')
        ok('All-rides cards are even', len(hs) == 1, hs)
        await pg.evaluate("window.scrollTo(0,document.querySelector('.tlbl').getBoundingClientRect().top+scrollY-60)"); await pg.wait_for_timeout(800); shot('03-explore')
        await pg.evaluate("window.scrollTo(0,document.querySelector('#tpk .rail').getBoundingClientRect().top+scrollY-60)"); await pg.wait_for_timeout(800); shot('04-rows')
        # swipe a row sideways with a real finger swipe
        await pg.evaluate("document.querySelector('#tpk .rrow').scrollLeft=0")
        r = await pg.evaluate("(()=>{const b=document.querySelector('#tpk .rrow').getBoundingClientRect();return [b.x,b.y+b.height/2,b.width,devicePixelRatio]})()")
        x1, y1, x2, y2 = webview_box(); y = int(y1 + r[1]*r[3]); xa = int(x1 + (r[0]+r[2]*0.85)*r[3]); xb = int(x1 + (r[0]+r[2]*0.15)*r[3])
        adb(f'shell input swipe {xa} {y} {xb} {y} 400'); await pg.wait_for_timeout(1200)
        sl = await pg.evaluate("document.querySelector('#tpk .rrow').scrollLeft"); ok('Mood row swipes sideways with a finger', sl > 50, sl)
        # ---- open a ride with a real tap ----
        name = (await txt(pg, '#tpk .tn')).strip()
        await tap_el(pg, '#tpk .tpick'); await pg.wait_for_timeout(4000)
        h2 = (await txt(pg, '#planBody h2')).strip(); ok('Tapping the top pick opens that ride', h2 == name, (h2, name))
        try: await pg.wait_for_selector('.tl li', timeout=40000); okr = True
        except Exception: okr = False
        ok('Ride plan builds with stops (real routing)', okr, await txt(pg, '#planBody'))
        tiles = await pg.evaluate("document.querySelectorAll('#pmap .leaflet-tile-loaded').length"); ok('Map tiles load on the ride page', tiles > 3, tiles)
        ok('Ride page photo shows', await pg.count('#planBody .phero img') == 1)
        shot('05-ride-page')
        # ---- phone back button ----
        adb('shell input keyevent 4'); time.sleep(2.5)
        alive = resumed()
        onlist = False
        if alive:
            try: onlist = await pg.evaluate("!document.getElementById('v-discover')||!document.getElementById('v-discover').classList.contains('hide')")
            except Exception: onlist = False
        ok('Phone back button returns to the ride list (app stays open)', alive and onlist, f'app open={alive}, on list={onlist}')
        shot('06-after-back')
        if not alive:
            launch(); b, pg = await connect(p); await pg.add_init_script(GATE_OFF); await pg.reload(); await pg.wait_for_timeout(4000)
        # ---- live group ride: Android phone leads ----
        await pg.evaluate('__co.goRide()'); await pg.fill('#myName', 'Android Lead'); await pg.fill('#myBike', 'Pixel test')
        await tap_el(pg, '#createBtn')
        try: await pg.wait_for_function("document.querySelector('#bgYes')||document.querySelector('#netState').textContent==='Connected'", timeout=45000)
        except Exception: pass
        await pg.wait_for_timeout(2500)
        notice = await pg.count('#bgYes')
        ok('Location explainer shows before background sharing starts', notice == 1)
        shot('07a-location-explainer')
        if notice: await tap_el(pg, '#bgYes'); time.sleep(3)
        hits = allow_dialogs(); print('dialogs tapped:', hits, flush=True)
        for k in range(3): geo(12.9756 + 0.00002*k, 77.6067); time.sleep(1)  # a real phone's GPS keeps ticking; the emulator only reports when told
        shot('07b-after-permission')
        try:
            await pg.wait_for_function("document.querySelector('#netState').textContent==='Connected'", timeout=60000); con = True
        except Exception: con = False
        code = (await txt(pg, '#rcode')).strip()
        ok('Phone starts a live ride on the real relays', con and len(code) == 8, f'{await txt(pg, "#netState")} code={code}')
        shot('07-ride-lead')
        desk = await p.chromium.launch()
        riders = {}
        for nm, ll in [('Ravi', (12.9698, 77.7499)), ('Arjun', (13.1007, 77.5963))]:
            c = await desk.new_context(viewport={'width': 390, 'height': 844}, geolocation={'latitude': ll[0], 'longitude': ll[1]}, permissions=['geolocation'])
            await c.add_init_script(GATE_OFF); rp = await c.new_page()
            await rp.goto('https://comeoff.in/?ride=' + code, wait_until='domcontentloaded'); await rp.wait_for_timeout(3000)
            await rp.fill('#myName', nm); await rp.click('#joinBtn')
            try: await rp.wait_for_function("document.querySelector('#netState').textContent==='Connected'", timeout=45000); j = True
            except Exception: j = False
            ok(f'{nm} joins from comeoff.in over the real relays', j, await txt(rp, '#netState'))
            riders[nm] = (c, rp)
        geo(12.9760, 77.6067)  # one first GPS fix after the ride is up, then the phone stands still
        await pg.wait_for_timeout(30000)
        ro = await txt(pg, '#roster')
        ok('Phone sees all 3 riders on the meetup board', 'of 3 here' in ro and 'Ravi' in ro and 'Arjun' in ro, ro[:300])
        rv = riders['Ravi'][1]; rro = await txt(rv, '#roster')
        ok('Ravi sees the phone leader with a distance', 'Android' in rro and 'km' in rro, rro[:300])
        shot('08-board')
        # phone moves 8 km north: the riders' boards should update
        before = rro
        for k in range(1, 9):
            geo(12.9756 + 0.009*k, 77.6067); await asyncio.sleep(1.5)
        await rv.wait_for_timeout(10000); after = await txt(rv, '#roster')
        ok('Phone live location reaches riders as it moves', after != before, f'before: {before[:160]} || after: {after[:160]}')
        # quick message rider -> phone
        await rv.click('#moreBtn'); await rv.click('[data-q="Slow down"]'); await pg.wait_for_timeout(3000)
        bn = await txt(pg, '#banner'); ok('Quick message from Ravi reaches the phone', 'Slow down' in bn, bn[:160])
        # SOS from the phone by a real long press
        await tap_el(pg, '#sosBtn', long_ms=1800); await rv.wait_for_timeout(4000)
        sb = await txt(rv, '#banner'); ok('Long-press SOS on the phone reaches Ravi', 'SOS' in sb.upper() and 'Android' in sb, sb[:160])
        shot('09-sos')
        # ---- background: app hidden, location must keep flowing ----
        adb('shell input keyevent 3'); time.sleep(3)
        notif = adb('shell dumpsys notification --noredact')
        ok('Background: "ride is live" notification shows while sharing', 'ComeOff ride is live' in notif or 'Sharing your location' in notif, re.findall(r'android.title=[^\n]{0,80}', notif)[:6])
        await rv.click('#moreBtn'); await rv.click('[data-q="Pothole ahead"]'); await asyncio.sleep(6)
        notif2 = adb('shell dumpsys notification --noredact')
        ok('Background: a rider message pops up as a phone notification', 'Pothole ahead' in notif2, re.findall(r'android.(?:title|text)=[^\n]{0,80}', notif2)[:8])
        adb('shell cmd statusbar expand-notifications'); time.sleep(2); shot('09b-background-notifications'); adb('shell cmd statusbar collapse')
        before = await txt(rv, '#roster')
        for k in range(1, 9):
            geo(13.0476 + 0.009*k, 77.6067); await asyncio.sleep(2)
        await rv.wait_for_timeout(15000); after = await txt(rv, '#roster')
        ok('Background: phone keeps sharing location with the app hidden', after != before, f'before: {before[:160]} || after: {after[:160]}')
        launch(); time.sleep(3)
        b, pg = await connect(p)
        ns = await txt(pg, '#netState'); ro = await txt(pg, '#roster')
        ok('Back from background: ride still connected with riders listed', ns == 'Connected' and 'Ravi' in ro, f'{ns} | {ro[:160]}')
        shot('10-back-from-background')
        # ---- reminder notifications on Android ----
        # immediate notification the way the app now sends pocket pop-ups (no alarm needed)
        d1 = await pg.evaluate("""(async()=>{const T=(p,ms)=>Promise.race([p.then(v=>'ok',e=>'err '+(e.message||e)),new Promise(r=>setTimeout(()=>r('TIMEOUT'),ms))]);
            return await T(Capacitor.Plugins.LocalNotifications.schedule({notifications:[{id:777,title:'ComeOff pop-up test',body:'Pothole ahead',isExactNotification:false}]}),12000)})()""")
        await asyncio.sleep(4); n1 = adb('shell dumpsys notification --noredact')
        ok('Pop-up notifications post on Android', d1 == 'ok' and 'ComeOff pop-up test' in n1, d1)
        # reminders, the way a rider turns them on: tomorrow's Nandi plan, Ride reminders switch
        await pg.evaluate("__co.goRide&&0"); adb('shell input keyevent 4'); time.sleep(1)
        await pg.evaluate("document.querySelector('nav.tabs [data-v=discover]').click()"); await pg.wait_for_timeout(800)
        await pg.evaluate("document.querySelector('[data-d=\"1\"]').click()"); await pg.wait_for_timeout(500)
        await pg.evaluate("document.querySelector('[data-b=\"q\"]').click()"); await pg.wait_for_timeout(800)
        await pg.evaluate("(document.querySelector('#list .card[data-id=\"nandi\"]')||document.querySelector('#list .card')).click()")
        try: await pg.wait_for_selector('#remOn', timeout=40000); rc = True
        except Exception: rc = False
        ok('Ride reminders card shows on a ride plan', rc)
        if rc:
            await tap_el(pg, '#remOn'); await pg.wait_for_timeout(9000)
            still = resumed()
            pend = await pg.evaluate("(async()=>{try{const p=await Capacitor.Plugins.LocalNotifications.getPending();return (p.notifications||[]).map(x=>x.title)}catch(e){return 'err '+e.message}})()")
            msg = await txt(pg, '#remMsg')
            ok('Turning on ride reminders queues them on Android', isinstance(pend, list) and len(pend) >= 1, f'pending={pend} msg={msg}')
            ok('Reminders do not throw the rider into Android settings', still, adb('shell dumpsys activity activities | grep -E "Resumed"')[:200])
            ok('Card offers to make the wake-up ring on time', await pg.count('#remExact') == 1)
            shot('11a-reminders-on')
        adb('shell cmd statusbar expand-notifications'); time.sleep(2); shot('11-notifications'); adb('shell cmd statusbar collapse')
        # ---- end ----
        for c, rp in riders.values():
            try: await rp.screenshot(path=f'{OUT}/rider-{(await rp.evaluate("document.querySelector(\'#myName\')&&document.querySelector(\'#myName\').value"))}.png')
            except Exception: pass
        await desk.close()
    log = adb('logcat -d -v brief', 120)
    open(f'{OUT}/logcat.txt', 'w').write(log)
    fatal = [l for l in log.splitlines() if 'FATAL EXCEPTION' in l or ('AndroidRuntime' in l and ' E/' in l[:4])]
    crash = [l for l in log.splitlines() if 'Process: in.comeoff.app' in l]
    ok('No ComeOff crashes in the Android log', not crash, crash[:3])
    jserr = [l for l in log.splitlines() if 'Capacitor/Console' in l and ('Error' in l or 'Uncaught' in l)]
    ok('No JavaScript errors in the app log', not jserr, jserr[:6])

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as e:
        ok('Test run finished without stopping', False, repr(e)); shot('zz-stopped')
    json.dump(R, open(f'{OUT}/results.json', 'w'), indent=1)
    print(f"{sum(r['ok'] for r in R)}/{len(R)} passed")
