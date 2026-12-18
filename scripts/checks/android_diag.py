import asyncio, json, os, re, subprocess, time, urllib.request, websockets, sys
sys.path.insert(0, 'scripts/checks')
import android_ride_check as A
OUT='out'; os.makedirs(OUT, exist_ok=True)
D = {}
PROBE = """(async()=>{const T=(p,ms)=>Promise.race([p,new Promise(r=>setTimeout(()=>r('TIMEOUT'),ms))]);const o={};
 o.hasCap=!!window.Capacitor; o.native=window.Capacitor&&Capacitor.isNativePlatform&&Capacitor.isNativePlatform(); o.platform=window.Capacitor&&Capacitor.getPlatform&&Capacitor.getPlatform();
 try{o.CAP=typeof CAP!=='undefined'?CAP:'undef';o.BG=typeof BG!=='undefined'?!!BG:'undef';o.LN=typeof LN!=='undefined'?!!LN:'undef';}catch(e){o.scopeErr=e.message}
 try{o.bgok=localStorage.getItem('co_bgok')}catch(e){}
 o.ua=navigator.userAgent.slice(0,120); return JSON.stringify(o)})()"""
NOTIF = """(async()=>{const T=(p,ms)=>Promise.race([p.then(v=>({ok:v}),e=>({err:e.message||String(e)})),new Promise(r=>setTimeout(()=>r('TIMEOUT'),ms))]);const L=Capacitor.Plugins.LocalNotifications;const o={};
 o.now=await T(L.schedule({notifications:[{id:901,title:'ComeOff now',body:'immediate'}]}),12000);
 o.at=await T(L.schedule({notifications:[{id:902,title:'ComeOff at',body:'in 5s',schedule:{at:new Date(Date.now()+5000)}}]}),12000);
 o.channels=await T(L.listChannels(),8000);
 return JSON.stringify(o).slice(0,1500)})()"""
async def main():
    print(A.adb('install -r -g ComeOff.apk', 300))
    for perm in ['ACCESS_FINE_LOCATION','ACCESS_COARSE_LOCATION','POST_NOTIFICATIONS']: A.adb(f'shell pm grant {A.PKG} android.permission.{perm}')
    A.adb('logcat -c'); A.launch(); time.sleep(5)
    _, pg = await A.connect(None)
    D['fresh'] = await pg.evaluate(PROBE); print('FRESH', D['fresh'], flush=True)
    D['notif_fresh'] = await pg.evaluate(NOTIF); print('NOTIF FRESH', D['notif_fresh'], flush=True)
    await asyncio.sleep(10); n = A.adb('shell dumpsys notification --noredact')
    D['shown_fresh'] = [t for t in ['ComeOff now', 'ComeOff at'] if t in n]; print('SHOWN FRESH', D['shown_fresh'], flush=True)
    await pg.evaluate('location.reload()'); await asyncio.sleep(6)
    _, pg = await A.connect(None)
    D['after_reload'] = await pg.evaluate(PROBE); print('AFTER RELOAD', D['after_reload'], flush=True)
    log = A.adb('logcat -d -v brief', 120)
    D['ln_log'] = [l for l in log.splitlines() if 'LocalNotif' in l or 'Capacitor/LN' in l or ('Capacitor' in l and ('rror' in l or 'xception' in l))][:40]
    for l in D['ln_log']: print('LOG', l[:300])
    open(f'{OUT}/logcat.txt','w').write(log)
asyncio.run(main())
json.dump(D, open(f'{OUT}/diag.json','w'), indent=1)
