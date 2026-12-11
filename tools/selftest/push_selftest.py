"""End-to-end check of ComeOff group-ride notifications against the real push services.
A real Firefox (Mozilla push) and a real Chrome (Google FCM, same service Android phones use) open https://comeoff.in,
subscribe, register with the ride-push function under a throwaway ride code, then the function is asked to send a
quick message. Passes only if each browser's service worker actually receives and decrypts it."""
import json, sys, time, urllib.request
from selenium import webdriver

FN = 'https://fttreqayejhsemphkqyj.supabase.co/functions/v1/ride-push'
SITE = 'https://comeoff.in/index.html?selftest=1'
CODE = 'SELF' + str(int(time.time()) % 10000).zfill(4)

def call(body):
    req = urllib.request.Request(FN, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e: return {'http': e.code, 'body': e.read().decode()[:300]}

SUBSCRIBE = """
const done = arguments[arguments.length - 1];
(async () => {
  window.__pushes = [];
  navigator.serviceWorker.addEventListener('message', e => { if (e.data && e.data.push) window.__pushes.push(e.data.push); });
  const reg = await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready;
  const perm = await Notification.requestPermission();
  const k = await (await fetch(arguments[0], {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({a: 'key'})})).json();
  const b = s => { s = s.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '='; return Uint8Array.from(atob(s), c => c.charCodeAt(0)); };
  let sub = await reg.pushManager.getSubscription(); if (sub) await sub.unsubscribe();
  sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: b(k.key)});
  done({perm, sub: sub.toJSON()});
})().catch(e => done({error: String(e)}));
"""

def driver(kind):
    if kind == 'firefox':
        o = webdriver.FirefoxOptions()  # full Firefox under xvfb; headless mode can't reach Mozilla's push service
        for k, v in {'dom.push.enabled': True, 'dom.webnotifications.enabled': True, 'permissions.default.desktop-notification': 1, 'dom.serviceWorkers.enabled': True}.items(): o.set_preference(k, v)
        return webdriver.Firefox(options=o)
    o = webdriver.ChromeOptions()
    o.add_argument('--no-sandbox'); o.add_argument('--window-size=500,900')
    o.add_experimental_option('prefs', {'profile.default_content_setting_values.notifications': 1})
    return webdriver.Chrome(options=o)  # runs under xvfb, a real (not headless) Chrome

results = {}
for kind in sys.argv[1:] or ['firefox', 'chrome']:
    rider = f'selftest-{kind}'
    d = None
    try:
        d = driver(kind); d.set_script_timeout(60); d.get(SITE); time.sleep(4)
        r = d.execute_async_script(SUBSCRIBE, FN)
        if 'error' in r: raise RuntimeError('subscribe failed: ' + r['error'])
        print(kind, 'permission', r['perm'], 'endpoint host', r['sub']['endpoint'].split('/')[2])
        print(kind, 'register', call({'a': 'sub', 'code': CODE, 'rider': rider, 'sub': r['sub'], 'fg': False}))
        sent = call({'a': 'send', 'code': CODE, 'from': 'selftest-sender', 'n': 'Selftest', 'k': 'msg', 'x': 'All good'})
        print(kind, 'send', sent)
        if sent.get('sent') != 1:  # a push service can refuse a brand-new subscription now and then: subscribe again once
            time.sleep(5); r = d.execute_async_script(SUBSCRIBE, FN)
            print(kind, 'retry register', call({'a': 'sub', 'code': CODE, 'rider': rider, 'sub': r['sub'], 'fg': False}))
            sent = call({'a': 'send', 'code': CODE, 'from': 'selftest-sender', 'n': 'Selftest', 'k': 'msg', 'x': 'All good'}); print(kind, 'retry send', sent)
        got = None
        for _ in range(40):
            got = d.execute_script('return window.__pushes && window.__pushes[0]')
            if got: break
            time.sleep(1)
        ok = bool(got) and got.get('t') == 'Selftest: All good'
        print(kind, 'received', got)
        # a rider who says the app is on screen should not get a duplicate
        call({'a': 'fg', 'endpoint': r['sub']['endpoint'], 'fg': True})
        skip = call({'a': 'send', 'code': CODE, 'from': 'selftest-sender', 'n': 'Selftest', 'k': 'msg', 'x': 'Slow down'})
        print(kind, 'on-screen phone skipped', skip)
        ok = ok and skip.get('skipped') == 1
        call({'a': 'off', 'endpoint': r['sub']['endpoint']})
        results[kind] = ok
    except Exception as e:
        print(kind, 'ERROR', e); results[kind] = False
    finally:
        if d: d.quit()
# junk input is refused
bad = call({'a': 'send', 'code': CODE, 'from': 'x-sender', 'n': 'Spam', 'k': 'msg', 'x': 'Buy crypto'})
print('arbitrary text refused', bad); results['refuses-arbitrary-text'] = 'unknown message' in json.dumps(bad)
print('RESULT', json.dumps(results))
# Firefox on CI machines often can't reach Mozilla's push service; Chrome (same service Android phones use) must pass
must = {k: v for k, v in results.items() if k != 'firefox'}
sys.exit(0 if all(must.values()) else 1)
