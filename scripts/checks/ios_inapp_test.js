// Test-only script: added to the app bundle by the iPhone check workflow, never shipped. Drives the app and logs results.
(async()=>{
  const log=(n,ok,d)=>console.log('IOSTEST|'+n+'|'+(ok?'PASS':'FAIL')+'|'+String(d==null?'':d).replace(/\s+/g,' ').slice(0,300));
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  const until=async(f,ms)=>{const t=Date.now()+ms;while(Date.now()<t){try{if(await f())return true;}catch(e){}await sleep(700);}return false;};
  const $=s=>document.querySelector(s),txt=s=>($(s)?$(s).innerText:'');
  const T=(p,ms)=>Promise.race([Promise.resolve(p).then(v=>({ok:v}),e=>({err:e&&e.message||String(e)})),new Promise(r=>setTimeout(()=>r({timeout:true}),ms))]);
  try{
    await until(()=>window.__co&&document.querySelectorAll('#list .card').length>0,30000);
    const nat=window.__co.nat();log('App reaches the iPhone features (plugins connected)',nat.cap&&nat.bg&&nat.ln,JSON.stringify(nat));
    const P=window.Capacitor.Plugins;log('Share, keep-awake, contacts and browser plugins present',!!(P.Share&&P.KeepAwake&&P.Contacts&&P.Browser),Object.keys(P).join(','));
    log('Explore lists rides',document.querySelectorAll('#list .card').length>5,document.querySelectorAll('#list .card').length);
    log('Top pick and mood rows show',!!$('#tpk .tpick')&&document.querySelectorAll('#tpk .rail').length>=2);
    document.querySelectorAll('#tpk img,#list img').forEach(i=>i.loading='eager');await sleep(4000);
    const imgs=[...document.querySelectorAll('#tpk img,#list img')];log('Ride photos load inside the app',imgs.length>5&&imgs.every(i=>i.complete&&i.naturalWidth),imgs.filter(i=>!i.naturalWidth).length+' broken of '+imgs.length);
    const hs=[...new Set([...document.querySelectorAll('#list .card')].map(x=>Math.round(x.getBoundingClientRect().height)))];log('All-rides cards are even',hs.length===1,hs);
    console.log('IOSTEST-SHOT explore');await sleep(3000);
    const name=txt('#tpk .tn').trim();$('#tpk .tpick').click();
    log('Ride plan builds with stops (real routing)',await until(()=>document.querySelector('.tl li'),45000),txt('#planBody').slice(0,120));
    log('Opened ride matches the top pick, with its photo',txt('#planBody h2').trim()===name&&!!$('#planBody .phero img'),txt('#planBody h2'));
    console.log('IOSTEST-SHOT plan');await sleep(3000);
    // notifications: can the app talk to them without hanging?
    const perm=await T(P.LocalNotifications.checkPermissions(),8000);log('Notification plugin answers',!!perm.ok,JSON.stringify(perm));
    // live ride, phone leads
    window.__co.goRide();$('#myName').value='iPhone Lead';$('#myName').dispatchEvent(new Event('input',{bubbles:true}));$('#createBtn').click();
    const ex=await until(()=>$('#bgYes')||txt('#netState')==='Connected',45000);await sleep(1500);
    log('Location explainer shows before background sharing starts',!!$('#bgYes'));
    if($('#bgYes'))$('#bgYes').click();
    const con=await until(()=>txt('#netState')==='Connected',60000);const code=txt('#rcode').trim();
    log('Phone starts a live ride on the real relays',con&&code.length===8,txt('#netState')+' '+code);
    console.log('IOSTEST-CODE '+code);
    log('Phone sees both riders on the meetup board',await until(()=>/Ravi/.test(txt('#roster'))&&/Arjun/.test(txt('#roster')),150000),txt('#roster').slice(0,200));
    console.log('IOSTEST-SHOT board');
    log('Quick message from Ravi reaches the phone',await until(()=>/Slow down/.test(txt('#banner')),90000),txt('#banner'));
    const b=$('#sosBtn');b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0}));await sleep(1700);b.dispatchEvent(new PointerEvent('pointerup',{bubbles:true}));
    console.log('IOSTEST-SOS-SENT');await sleep(4000);console.log('IOSTEST-SHOT sos');
    // keep logging a heartbeat so the runner can tell the app is alive in the background
    let n=0;setInterval(()=>console.log('IOSTEST-BEAT '+(++n)+' hidden='+document.hidden+' net='+txt('#netState')),5000);
  }catch(e){log('In-app test ran to the end',false,e&&e.stack||e);}
  console.log('IOSTEST-DONE');
})();
