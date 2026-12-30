// ComeOff admin portal (loaded by admin.html; kept in a file so the page can forbid inline scripts)
if(window.top!==window.self){document.documentElement.innerHTML='';throw new Error('framed');}
'use strict';
const SB_URL='https://fttreqayejhsemphkqyj.supabase.co', DB_KEY='sb_publishable_TpohBTreqijbT5C3sG_HlQ_amcuf0H_';
const sb=window.supabase.createClient(SB_URL,DB_KEY,{auth:{flowType:'pkce',persistSession:true,autoRefreshToken:true,detectSessionInUrl:true,storageKey:'co_auth'}});
const TZ='Asia/Kolkata';
// gear goals, same as the rewards plan. "verified rides" are not tracked yet, so tracked live rides stand in.
const GOALS={
  gloves:[['rides','rides',10],['km','km',1000],['places','places',5],['group_rides','group rides',3]],
  pants:[['rides','rides',20],['km','km',2500],['places','places',10]],
  jacket:[['rides','rides',35],['km','km',5000],['places','places',18],['hosted','hosted',5]],
  helmet:[['rides','rides',60],['km','km',10000],['places','places',30],['hosted','hosted',10]]
};
const UNTRACKED={pants:'300 km day, 2 sunrise starts',jacket:'overnight ride, 3+ finishers per hosted ride',helmet:'6 months, 500 km day, 4 directions'};
const STATUS_ORDER=['requested','approved','ordered','shipped','delivered','rejected','cancelled'];
const STATUS_LABEL={requested:'Waiting for review',approved:'Approved, to order',ordered:'Ordered, to ship',shipped:'Shipped',delivered:'Delivered',rejected:'Rejected',cancelled:'Cancelled'};
const S={tab:'overview',user:null,ov:null,riders:[],claims:[],items:[],q:'',cf:'open',loading:false};

const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $=sel=>document.querySelector(sel);
const inr=n=>'₹'+Number(n||0).toLocaleString('en-IN',{maximumFractionDigits:0});
const num=n=>Number(n||0).toLocaleString('en-IN');
const dt=s=>s?new Date(s).toLocaleString('en-IN',{timeZone:TZ,day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}):'';
const day=s=>s?new Date(s).toLocaleDateString('en-IN',{timeZone:TZ,day:'numeric',month:'short',year:'numeric'}):'';
function ago(s){if(!s)return 'never';const m=(Date.now()-new Date(s))/60000;if(m<1)return 'just now';if(m<60)return Math.round(m)+' min ago';const h=m/60;if(h<24)return Math.round(h)+' h ago';const d=h/24;return d<30?Math.round(d)+' d ago':day(s);}
function toast(t){const e=$('#toast');e.textContent=t;e.style.display='block';clearTimeout(toast.t);toast.t=setTimeout(()=>e.style.display='none',3200);}
function monthKey(s){return new Date(s).toLocaleDateString('en-CA',{timeZone:TZ}).slice(0,7);}
function monthLabel(k){const [y,m]=k.split('-');return new Date(+y,+m-1,1).toLocaleDateString('en-IN',{month:'long',year:'numeric'});}

function progress(r){
  if(r.progress&&r.progress.items){const it=r.progress.items.find(i=>!i.claim);if(!it)return {item:null,pct:100,parts:[]};
    return {item:it,pct:it.pct,parts:it.goals.map(g=>({l:g.label,v:g.v,g:g.g})),unlocked:it.unlocked};}
  const claimed=new Set(S.claims.filter(c=>c.user_id===r.id&&!['rejected','cancelled'].includes(c.status)).map(c=>c.item_id));
  const item=S.items.slice().sort((a,b)=>a.rank-b.rank).find(i=>!claimed.has(i.id)&&GOALS[i.id]);
  if(!item)return {item:null,pct:100,parts:[]};
  const parts=GOALS[item.id].map(([k,l,g])=>({l,v:Number(r[k]||0),g}));
  const pct=Math.round(100*parts.reduce((a,p)=>a+Math.min(1,p.v/p.g),0)/parts.length);
  return {item,pct,parts,untracked:UNTRACKED[item.id]};
}

async function rpc(fn,args){const {data,error}=await sb.rpc(fn,args||{});if(error)throw error;return data;}
const hhmm=d=>d.toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'});
async function load(manual){
  if(S.loading)return;
  S.loading=true;const b=$('#refresh');if(b){b.disabled=true;b.textContent='Loading…';}
  let ok=false;
  try{
    const [ov,riders,claims,items,usage]=await Promise.all([rpc('admin_overview'),rpc('admin_riders'),rpc('admin_claims'),rpc('admin_items'),rpc('admin_usage').catch(()=>null)]);
    Object.assign(S,{ov,riders,claims,items,usage});S.updated=new Date();ok=true;
  }catch(e){toast('Could not load: '+(e.message||e));}
  S.loading=false;render();
  if(manual===true&&ok)toast('Up to date as of '+hhmm(S.updated));
}

async function boot(){
  const {data:{session}}=await sb.auth.getSession();
  if(location.search.includes('code='))history.replaceState(null,'',location.pathname);
  if(!session){return gate('signin');}
  S.user=session.user;
  let ok=false;try{ok=await rpc('is_app_admin');}catch(e){}
  if(!ok)return gate('denied');
  render();load();
  setInterval(()=>{if(!document.hidden&&!$('#drawer').classList.contains('open')&&!/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName))load();},60000);
}
function gate(kind){
  const who=S.user?(S.user.email||S.user.phone||'this account'):'';
  $('#app').innerHTML=`<div class="gate"><img src="icons/logo-wide.png" alt="ComeOff" style="height:70px"><h1 style="font-size:34px;margin:10px 0 16px">Admin</h1><div class="card">${kind==='signin'?
    `<p style="margin-top:0">Sign in with an admin account.</p><button class="btn pri" id="gGoogle" type="button">Sign in with Google</button><p class="small mute" style="margin-bottom:0">Phone account? Sign in on <a href="./">comeoff.in</a> on this browser, then come back to this page.</p>`:
    `<p style="margin-top:0"><b>${esc(who)}</b> isn't an admin.</p><p class="small mute">Admins are listed in the app_admins table in Supabase.</p><button class="btn" id="gOut" type="button">Sign out</button>`}</div></div>`;
  const g=$('#gGoogle');if(g)g.onclick=()=>sb.auth.signInWithOAuth({provider:'google',options:{redirectTo:location.origin+location.pathname}});
  const o=$('#gOut');if(o)o.onclick=async()=>{await sb.auth.signOut();location.reload();};
}

const TABS=[['overview','Overview'],['visits','Visits'],['riders','Riders'],['claims','Claims'],['shipping','Shipping'],['billing','Billing']];
function render(){
  const open=S.claims.filter(c=>c.status==='requested').length;
  $('#app').innerHTML=`<header><img src="icons/logo-wide.png" alt="ComeOff"><h1 style="font-size:24px">Admin</h1>
    <nav aria-label="Sections">${TABS.map(([k,l])=>`<button type="button" data-tab="${k}" ${S.tab===k?'aria-current="page"':''}>${l}${k==='claims'&&open?` (${open})`:''}</button>`).join('')}</nav>
    <div class="who"><span>${esc(S.user.email||S.user.phone||'')}</span>${S.updated?`<span class="small mute" id="updAt">Updated ${hhmm(S.updated)}</span>`:''}<button class="btn sm" id="refresh" type="button" ${S.loading?'disabled':''}>${S.loading?'Loading…':'Refresh'}</button></div></header>
    <main id="main">${S.ov?VIEWS[S.tab]():'<p class="mute">Loading…</p>'}</main>`;
  document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{S.tab=b.dataset.tab;render();window.scrollTo(0,0);});
  $('#refresh').onclick=()=>load(true);
  (BIND[S.tab]||(()=>{}))();
}

const VIEWS={
visits(){
  const u=S.usage;if(!u)return '<p class="empty">Visit counts are not available yet.</p>';
  const max=Math.max(1,...u.by_day.map(d=>d.n)),pf=u.platforms||{},PF=[['web','Browser'],['installed','Added to Home Screen'],['android','Android app'],['ios','iPhone app']];
  return `<div class="grid kpis">
    ${kpi(u.today,'visitors today',u.today>0)}${kpi(u.week,'visitors in 7 days')}${kpi(u.month,'visitors in 30 days')}${kpi(u.returning,'came back on another day (7 days)')}
    ${kpi(u.planners_week,'visitors who opened a ride plan (7 days)')}${kpi(u.plans_week,'ride plans opened (7 days)')}${kpi(u.signed_week,'visitors signed in (7 days)')}</div>
  <p class="small mute" style="margin-top:8px">A visitor is one phone or browser. Your own signed-in use is left out. ${u.since?'Counting since '+esc(day(u.since))+'.':'Nothing counted yet.'}</p>
  ${(()=>{const f=u.funnel||{},fs=u.funnel_src||[],w=u.walls||{},o=f.open||0,pc=n=>o?Math.round(100*n/o)+'%':'';
    const ST=[['open','Opened ComeOff'],['plan','Opened a ride plan'],['wall','Were asked to sign in'],['try','Started signing in (code or Google)'],['signin','Finished signing in']];
    const TAPS=[['browse','Tapped Browse rides on the first screen'],['nav','Tapped Navigate'],['save','Tapped Save ride'],['remind','Turned reminders on'],['gear','Opened the free gear card']];
    const WL={navigate:'Navigate',save:'Save ride',remind:'Reminders',group:'Group ride',gear:'Free gear',account:'I have an account',other:'Other'};
    return `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));margin-top:12px">
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">From visit to sign-up, last 7 days</h3>
      <table class="tbl"><thead><tr><th>Step</th><th class="num">Visitors</th><th class="num">Of opens</th></tr></thead><tbody>${ST.map(([k,l])=>`<tr><td><b>${l}</b></td><td class="num">${f[k]||0}</td><td class="num">${pc(f[k]||0)}</td></tr>`).join('')}</tbody></table>
      <p class="small mute" style="margin-top:8px">Steps after "Opened a ride plan" are counted from 30 Dec 2026.</p></div>
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">What they tapped, last 7 days</h3>
      <table class="tbl"><tbody>${TAPS.map(([k,l])=>`<tr><td>${l}</td><td class="num">${f[k]||0}</td></tr>`).join('')}</tbody></table>
      <h3 style="font-size:16px;margin:12px 0 6px">Why the sign-in sheet came up</h3>
      ${Object.keys(w).length?`<table class="tbl"><tbody>${Object.entries(w).sort((a,b)=>b[1]-a[1]).map(([k,n])=>`<tr><td>${esc(WL[k]||k)}</td><td class="num">${n}</td></tr>`).join('')}</tbody></table>`:'<p class="empty">Not shown to anyone yet</p>'}</div>
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">By where they came from, last 7 days</h3>
      ${fs.length?`<table class="tbl"><thead><tr><th>Source</th><th class="num">Opened</th><th class="num">Plan</th><th class="num">Asked</th><th class="num">Started</th><th class="num">Signed in</th></tr></thead><tbody>${fs.map(r=>`<tr><td>${esc(r.src)}</td><td class="num">${r.opened}</td><td class="num">${r.planned}</td><td class="num">${r.asked}</td><td class="num">${r.tried}</td><td class="num">${r.signed}</td></tr>`).join('')}</tbody></table>`:'<p class="empty">No visits yet</p>'}</div>
  </div>`;})()}
  <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));margin-top:12px">
    <div class="card"><h3 style="font-size:20px">Visitors, last 14 days</h3>
      <div class="chart" role="img" aria-label="Daily visitors for the last 14 days">${u.by_day.map(d=>`<div class="${d.n?'':'z'}" style="height:${Math.max(2,100*d.n/max)}%" title="${esc(day(d.d))}: ${d.n} visitors, ${d.plans} plans opened"></div>`).join('')}</div>
      <div class="row small mute" style="margin-top:4px"><span>${esc(day(u.by_day[0].d))}</span><span class="sp"></span><span>today</span></div></div>
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">Ride plans opened, last 30 days</h3>
      ${u.rides.length?`<table class="tbl"><thead><tr><th>Ride</th><th class="num">Opens</th><th class="num">Visitors</th></tr></thead><tbody>${u.rides.map(r=>`<tr><td><b>${esc(r.name)}</b></td><td class="num">${r.n}</td><td class="num">${r.riders}</td></tr>`).join('')}</tbody></table>`:'<p class="empty">No ride plans opened yet</p>'}</div>
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">Where visitors came from, last 30 days</h3>
      ${u.sources.length?`<table class="tbl"><tbody>${u.sources.map(r=>`<tr><td>${esc(r.src)}</td><td class="num">${r.n}</td></tr>`).join('')}</tbody></table>`:'<p class="empty">No visits yet</p>'}</div>
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">How they opened it, last 30 days</h3>
      <table class="tbl"><tbody>${PF.map(([k,l])=>`<tr><td>${l}</td><td class="num">${pf[k]||0}</td></tr>`).join('')}</tbody></table></div>
  </div>`;
},
overview(){
  const o=S.ov,c=o.claims||{},max=Math.max(1,...o.by_day.map(d=>d.n));
  const recent=S.riders.slice(0,6);
  return `<div class="grid kpis">
    ${kpi(o.riders,'riders signed up')}${kpi(o.today,'new today',o.today>0)}${kpi(o.week,'new in 7 days')}${kpi(o.month,'new in 30 days')}
    ${kpi(c.requested||0,'claims waiting for review',(c.requested||0)>0)}${kpi((c.approved||0)+(c.ordered||0),'claims to order or ship')}
    ${kpi(inr(o.spend_month),'gear spend this month')}${kpi(inr(o.spend_total),'gear spend so far')}</div>
  <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));margin-top:12px">
    <div class="card"><div class="row"><h3 style="font-size:20px">Sign-ups, last 30 days</h3><span class="sp"></span><span class="small mute">${(o.by_method.phone||0)} by phone · ${(o.by_method.google||0)} by Google</span></div>
      <div class="chart" role="img" aria-label="Daily sign-ups for the last 30 days">${o.by_day.map(d=>`<div class="${d.n?'':'z'}" style="height:${Math.max(2,100*d.n/max)}%" title="${esc(day(d.d))}: ${d.n}"></div>`).join('')}</div>
      <div class="row small mute" style="margin-top:4px"><span>${esc(day(o.by_day[0].d))}</span><span class="sp"></span><span>today</span></div></div>
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">Newest riders</h3>
      ${recent.length?`<table class="tbl"><tbody>${recent.map(r=>`<tr class="click" data-rider="${esc(r.id)}"><td><b>${esc(r.name||'No name yet')}</b><div class="small mute">${esc(r.phone||r.email||'')}</div></td><td class="small mute num">${esc(ago(r.created_at))}</td></tr>`).join('')}</tbody></table>`:'<p class="empty">No riders yet</p>'}</div>
    <div class="card"><h3 style="font-size:20px;margin-bottom:8px">Rides</h3>
      <div class="grid" style="grid-template-columns:1fr 1fr">${kpi(o.group_rides,'group rides planned')}${kpi(o.upcoming_rides,'still to happen')}${kpi(o.live_rides,'live rides finished')}</div></div>
  </div>`;
},
riders(){
  const q=S.q.trim().toLowerCase();
  const list=S.riders.filter(r=>!q||[r.name,r.phone,r.email,r.bike].some(v=>String(v||'').toLowerCase().includes(q)));
  return `<div class="sec"><h2>Riders</h2><span class="mute">${list.length} of ${S.riders.length}</span><span class="sp"></span>
    <div style="width:min(320px,100%)"><input type="search" id="q" placeholder="Search name, phone, email, bike" aria-label="Search riders" value="${esc(S.q)}"></div>
    <button class="btn" id="csvR" type="button">Download CSV</button></div>
  <p class="note">Rides, km and places count verified rides only (check-in at start and destination, another rider there, route adds up). Solo rides earn titles and XP but not gear.</p>
  <div class="wrap" style="margin-top:10px"><table class="tbl"><thead><tr><th>Rider</th><th>Contact</th><th>Joined</th><th>Last seen</th><th class="num">Verified</th><th class="num">Solo</th><th class="num">km</th><th class="num">Places</th><th class="num">XP</th><th class="num">Hosted</th><th>Next gear</th></tr></thead><tbody>
  ${list.map(r=>{const p=progress(r);return `<tr class="click" data-rider="${esc(r.id)}"><td><b>${esc(r.name||'No name yet')}</b>${r.is_admin?' <span class="pill st-approved">admin</span>':''}<div class="small mute">${esc(r.bike||'')}</div></td>
    <td class="small">${esc(r.phone||'')}${r.phone&&r.email?'<br>':''}${esc(r.email||'')}<div class="mute">${esc(r.method==='google'?'Google':r.method==='phone'?'Phone':r.method)}</div></td>
    <td class="small">${esc(day(r.created_at))}</td><td class="small mute">${esc(ago(r.last_sign_in_at))}</td>
    <td class="num">${num(r.rides)}</td><td class="num">${num(r.solo)}</td><td class="num">${num(r.km)}</td><td class="num">${num(r.places)}</td><td class="num">${num(r.progress&&r.progress.xp)}</td><td class="num">${num(r.hosted)}</td>
    <td>${p.item?`<div class="small"><b>${esc(p.item.name)}</b> · ${p.pct}%${p.unlocked?' <span class="pill st-delivered">unlocked</span>':''}</div><div class="bar"><i style="width:${p.pct}%"></i></div>`:'<span class="small mute">All gear claimed</span>'}</td></tr>`;}).join('')||`<tr><td colspan="11" class="empty">No riders match</td></tr>`}
  </tbody></table></div>`;
},
claims(){
  const counts={};S.claims.forEach(c=>counts[c.status]=(counts[c.status]||0)+1);
  const openSt=['requested','approved','ordered','shipped'];
  const list=S.claims.filter(c=>S.cf==='all'?true:S.cf==='open'?openSt.includes(c.status):c.status===S.cf)
    .sort((a,b)=>STATUS_ORDER.indexOf(a.status)-STATUS_ORDER.indexOf(b.status)||new Date(a.claimed_at)-new Date(b.claimed_at));
  const chips=[['open','Open',openSt.reduce((a,s)=>a+(counts[s]||0),0)],...STATUS_ORDER.map(s=>[s,STATUS_LABEL[s],counts[s]||0]),['all','All',S.claims.length]];
  return `<div class="sec"><h2>Claims</h2><span class="mute">One claim per rider per month, one of each item per rider</span><span class="sp"></span><button class="btn" id="csvC" type="button">Download CSV</button></div>
  <div class="chips" role="group" aria-label="Filter claims">${chips.map(([k,l,n])=>`<button type="button" class="chip" data-cf="${k}" aria-pressed="${S.cf===k}">${esc(l)} ${n}</button>`).join('')}</div>
  <div style="margin-top:14px">${list.length?list.map(claimCard).join(''):`<div class="card empty">No claims here yet. Riders can't claim in the app until rewards launch; you can log one by hand from a rider's page.</div>`}</div>`;
},
shipping(){
  const list=S.claims.filter(c=>['approved','ordered','shipped'].includes(c.status)).sort((a,b)=>STATUS_ORDER.indexOf(a.status)-STATUS_ORDER.indexOf(b.status));
  const month=monthKey(new Date());
  return `<div class="sec"><h2>Shipping</h2><span class="mute">Claims ship together once a month · ${esc(monthLabel(month))} batch</span></div>
  ${list.length?`<div class="wrap"><table class="tbl"><thead><tr><th>Status</th><th>Rider</th><th>Item</th><th>Ship to</th><th>Courier</th><th>Tracking</th><th>Since</th><th></th></tr></thead><tbody>
  ${list.map(c=>`<tr><td><span class="pill st-${c.status}">${esc(STATUS_LABEL[c.status])}</span></td><td><b>${esc(c.ship_name||c.rider_name||'')}</b><div class="small mute">${esc(c.ship_phone||'')}</div></td>
    <td>${esc(c.item_name)}${c.size?` · ${esc(c.size)}`:''}</td><td class="small">${esc(c.ship_address||'No address yet')}${c.ship_pincode?`<br><b>${esc(c.ship_pincode)}</b>`:''}</td>
    <td class="small">${esc(c.courier||'')}</td><td class="small">${esc(c.tracking_no||'')}</td>
    <td class="small mute">${esc(ago(c.shipped_at||c.ordered_at||c.reviewed_at))}</td>
    <td><button class="btn sm" type="button" data-copy="${esc(c.id)}">Copy address</button></td></tr>`).join('')}</tbody></table></div>`
  :`<div class="card empty">Nothing to ship. Approved and ordered claims show up here.</div>`}`;
},
billing(){
  const paid=S.claims.filter(c=>c.ordered_at&&c.cost!=null);
  const months={};paid.forEach(c=>{const k=monthKey(c.ordered_at);(months[k]=months[k]||{n:0,t:0,items:{}});months[k].n++;months[k].t+=Number(c.cost);months[k].items[c.item_name]=(months[k].items[c.item_name]||0)+Number(c.cost);});
  const keys=Object.keys(months).sort().reverse();
  const toOrder=S.claims.filter(c=>c.status==='approved'||c.status==='requested');
  const owed=toOrder.reduce((a,c)=>a+Number(c.unit_cost||0),0),missing=toOrder.filter(c=>c.unit_cost==null).length;
  const near=S.riders.map(r=>({r,p:progress(r)})).filter(x=>x.p.item&&x.p.pct>=80);
  const nearCost=near.reduce((a,x)=>a+Number(x.p.item.unit_cost||0),0);
  return `<div class="sec"><h2>Billing</h2><span class="mute">What the gear costs you</span></div>
  <div class="grid kpis">${kpi(inr(S.ov.spend_month),'spent this month')}${kpi(inr(S.ov.spend_total),'spent so far')}
    ${kpi(inr(owed),'to spend on open claims'+(missing?` (${missing} without a price)`:''))}${kpi(near.length,'riders 80%+ to their next gear'+(nearCost?` · about ${inr(nearCost)}`:''))}</div>
  <div class="sec"><h2 style="font-size:22px">Gear prices</h2><span class="mute small">Your usual cost per item, used for the estimates above. The real cost goes on each claim when you order it.</span></div>
  <div class="wrap"><table class="tbl"><thead><tr><th>Item</th><th>Cost per item (₹)</th><th>Claimed</th><th class="num">Spent</th><th></th></tr></thead><tbody>
  ${S.items.map(i=>{const cs=S.claims.filter(c=>c.item_id===i.id&&!['rejected','cancelled'].includes(c.status));const sp=cs.reduce((a,c)=>a+Number(c.cost||0),0);
    return `<tr><td><b>${esc(i.name)}</b></td><td style="max-width:180px"><input type="number" min="0" step="1" inputmode="numeric" aria-label="Cost of ${esc(i.name)}" data-cost="${esc(i.id)}" value="${i.unit_cost==null?'':esc(Math.round(i.unit_cost))}" placeholder="Not set"></td>
      <td>${cs.length}</td><td class="num">${inr(sp)}</td><td><button class="btn sm" type="button" data-savecost="${esc(i.id)}">Save</button></td></tr>`;}).join('')}</tbody></table></div>
  <div class="sec"><h2 style="font-size:22px">By month</h2></div>
  ${keys.length?`<div class="wrap"><table class="tbl"><thead><tr><th>Month</th><th class="num">Items ordered</th><th>Breakdown</th><th class="num">Total</th></tr></thead><tbody>
  ${keys.map(k=>`<tr><td><b>${esc(monthLabel(k))}</b></td><td class="num">${months[k].n}</td><td class="small">${Object.entries(months[k].items).map(([n,v])=>`${esc(n)} ${inr(v)}`).join(' · ')}</td><td class="num"><b>${inr(months[k].t)}</b></td></tr>`).join('')}</tbody></table></div>`
  :`<div class="card empty">No gear ordered yet. Spend shows here when you mark a claim as ordered with its cost.</div>`}`;
}
};
function kpi(n,l,hot){return `<div class="card kpi${hot?' hot':''}"><div class="n">${esc(n)}</div><div class="l">${esc(l)}</div></div>`;}

function claimCard(c){
  const addr=[c.ship_name,c.ship_phone,c.ship_address,c.ship_pincode].filter(Boolean).map(esc).join(' · ')||'<span class="mute">No delivery details yet</span>';
  const f=(k,l,v,t)=>`<div><label for="${k}-${esc(c.id)}">${l}</label><input type="${t||'text'}" id="${k}-${esc(c.id)}" data-f="${k}" value="${esc(v==null?'':v)}"></div>`;
  let form='',acts='';
  if(c.status==='requested'){acts=`<button class="btn pri sm" type="button" data-act="approved">Approve</button><button class="btn warn sm" type="button" data-act="rejected">Reject</button>`;
    form=`<div style="grid-column:1/-1"><label for="review_note-${esc(c.id)}">Note (shown in the history)</label><input type="text" id="review_note-${esc(c.id)}" data-f="review_note" value="${esc(c.review_note||'')}" placeholder="e.g. rides checked, looks fine"></div>`;}
  if(c.status==='approved'){acts=`<button class="btn pri sm" type="button" data-act="ordered">Mark ordered</button>`;
    form=f('cost','Cost (₹)',c.cost!=null?Math.round(c.cost):(c.unit_cost!=null?Math.round(c.unit_cost):''),'number')+f('vendor','Bought from',c.vendor)+f('order_ref','Order number',c.order_ref);}
  if(c.status==='ordered'){acts=`<button class="btn pri sm" type="button" data-act="shipped">Mark shipped</button>`;form=f('courier','Courier',c.courier)+f('tracking_no','Tracking number',c.tracking_no);}
  if(c.status==='shipped')acts=`<button class="btn pri sm" type="button" data-act="delivered">Mark delivered</button>`;
  if(['requested','approved','ordered'].includes(c.status))acts+=`<button class="btn sm" type="button" data-act="cancelled">Cancel</button>`;
  const editAddr=['requested','approved','ordered'].includes(c.status)?f('ship_name','Name',c.ship_name)+f('ship_phone','Phone',c.ship_phone)+f('ship_pincode','Pincode',c.ship_pincode)+f('size','Size',c.size)+`<div style="grid-column:1/-1"><label for="ship_address-${esc(c.id)}">Address</label><input type="text" id="ship_address-${esc(c.id)}" data-f="ship_address" value="${esc(c.ship_address||'')}"></div>`:'';
  const tl=(c.events||[]).map(e=>`${esc(dt(e.at))} ${esc(e.status?STATUS_LABEL[e.status]||e.status:'edited')}${e.note?`: ${esc(e.note)}`:''}`).join(' → ');
  return `<div class="card claim" data-claim="${esc(c.id)}"><div>
    <div class="row"><span class="pill st-${c.status}">${esc(STATUS_LABEL[c.status])}</span><b style="font-size:17px">${esc(c.item_name)}${c.size?` · ${esc(c.size)}`:''}</b><span class="mute">for</span><button type="button" class="btn sm" data-rider="${esc(c.user_id)}">${esc(c.rider_name||'Rider')}</button></div>
    <div class="small" style="margin-top:6px">${addr}</div>
    <div class="small mute" style="margin-top:4px">Claimed ${esc(dt(c.claimed_at))}${c.cost!=null?` · cost ${inr(c.cost)}`:''}${c.vendor?` · ${esc(c.vendor)}`:''}${c.order_ref?` #${esc(c.order_ref)}`:''}${c.courier?` · ${esc(c.courier)}`:''}${c.tracking_no?` ${esc(c.tracking_no)}`:''}</div>
    ${c.snapshot&&c.snapshot.goals?`<div class="small" style="margin-top:6px"><b>At claim:</b> ${c.snapshot.goals.map(g=>`${esc(g.label)} ${num(g.v)}/${num(g.g)}`).join(' · ')}</div>`:''}
    ${form||editAddr?`<div class="form">${form}${editAddr}</div>`:''}
    ${tl?`<div class="tl">${tl}</div>`:''}</div>
    <div class="row" style="align-items:flex-start;justify-content:flex-end;gap:6px">${acts}${editAddr?`<button class="btn sm" type="button" data-act="">Save details</button>`:''}</div></div>`;
}

const BIND={
overview(){bindRiders();},
riders(){const q=$('#q');q.oninput=()=>{S.q=q.value;const pos=q.selectionStart;render();const n=$('#q');n.focus();n.setSelectionRange(pos,pos);};
  $('#csvR').onclick=()=>csv('comeoff-riders.csv',['name','phone','email','method','bike','created_at','last_sign_in_at','rides','solo','km','places','xp','rank','group_rides','hosted','claims'],S.riders.map(r=>({...r,xp:r.progress&&r.progress.xp,rank:r.progress&&r.progress.rank&&r.progress.rank.name})));bindRiders();},
claims(){document.querySelectorAll('[data-cf]').forEach(b=>b.onclick=()=>{S.cf=b.dataset.cf;render();});
  $('#csvC').onclick=()=>csv('comeoff-claims.csv',['rider_name','item_name','size','status','claim_month','claimed_at','ship_name','ship_phone','ship_address','ship_pincode','cost','vendor','order_ref','courier','tracking_no','ordered_at','shipped_at','delivered_at'],S.claims);
  document.querySelectorAll('[data-claim]').forEach(card=>card.querySelectorAll('[data-act]').forEach(b=>b.onclick=()=>act(card,b.dataset.act)));bindRiders();},
shipping(){document.querySelectorAll('[data-copy]').forEach(b=>b.onclick=async()=>{const c=S.claims.find(x=>x.id===b.dataset.copy);
  const t=[c.ship_name||c.rider_name,c.ship_phone,c.ship_address,c.ship_pincode].filter(Boolean).join('\n');try{await navigator.clipboard.writeText(t);toast('Address copied');}catch(e){toast(t);}});},
billing(){document.querySelectorAll('[data-savecost]').forEach(b=>b.onclick=async()=>{const id=b.dataset.savecost,v=document.querySelector(`[data-cost="${id}"]`).value.trim();
  b.disabled=true;try{await rpc('admin_item_update',{p_id:id,p_cost:v===''?null:Number(v),p_active:null});toast('Price saved');await load();}catch(e){toast('Could not save: '+e.message);b.disabled=false;}});}
};
function bindRiders(){document.querySelectorAll('[data-rider]').forEach(el=>el.onclick=()=>openRider(el.dataset.rider));}

async function act(card,status){
  const id=card.dataset.claim,c=S.claims.find(x=>x.id===id),p={};
  card.querySelectorAll('[data-f]').forEach(i=>{const k=i.dataset.f,v=i.value.trim();const cur=c[k]==null?'':(k==='cost'?String(Math.round(c[k])):String(c[k]));if(v!==cur||(k==='cost'&&status==='ordered'))p[k]=v;});
  if(status){p.status=status;}
  if(status==='ordered'&&!p.cost){toast('Add the cost first');return;}
  if(status==='shipped'&&!(p.tracking_no||c.tracking_no)){if(!confirmInline(card,'No tracking number. Mark shipped anyway?'))return;}
  if(status==='rejected'||status==='cancelled'){if(!confirmInline(card,status==='rejected'?'Reject this claim? The rider can claim again.':'Cancel this claim?'))return;}
  if(!status&&!Object.keys(p).length){toast('Nothing changed');return;}
  if(p.review_note)p.event_note=p.review_note;
  card.querySelectorAll('button').forEach(b=>b.disabled=true);
  try{await rpc('admin_claim_update',{p_id:id,p});toast(status?STATUS_LABEL[status]:'Saved');await load();}
  catch(e){toast('Could not save: '+e.message);card.querySelectorAll('button').forEach(b=>b.disabled=false);}
}
// two-step confirm on the button itself (no browser pop-ups)
function confirmInline(card,msg){if(card.dataset.sure===msg){delete card.dataset.sure;return true;}card.dataset.sure=msg;toast(msg+' Tap again to confirm.');setTimeout(()=>{if(card.dataset.sure===msg)delete card.dataset.sure;},5000);return false;}

function openRider(id){
  const r=S.riders.find(x=>x.id===id);if(!r)return;const p=progress(r);
  const cs=S.claims.filter(c=>c.user_id===id);
  const thisMonth=monthKey(new Date()),usedMonth=cs.some(c=>c.claim_month===thisMonth&&!['rejected','cancelled'].includes(c.status));
  const free=S.items.filter(i=>!cs.some(c=>c.item_id===i.id&&!['rejected','cancelled'].includes(c.status)));
  $('#drawerBody').innerHTML=`<div class="row"><h2 style="font-size:28px">${esc(r.name||'No name yet')}</h2><span class="sp"></span><button class="btn sm" type="button" id="dClose">Close</button></div>
  <p class="mute" style="margin:4px 0 14px">${esc(r.bike||'No bike added')} · joined ${esc(day(r.created_at))} by ${esc(r.method==='google'?'Google':r.method==='phone'?'phone':r.method)} · last seen ${esc(ago(r.last_sign_in_at))}</p>
  <div class="card small">${r.phone?`Phone: <b>${esc(r.phone)}</b> · <a href="https://wa.me/${esc(String(r.phone).replace(/\D/g,'').replace(/^(\d{10})$/,'91$1'))}" target="_blank" rel="noopener">WhatsApp</a><br>`:''}${r.email?`Email: <b>${esc(r.email)}</b><br>`:''}<span class="mute">User id ${esc(r.id)}</span></div>
  <div class="grid" style="grid-template-columns:repeat(3,1fr);margin-top:10px">${kpi(r.rides,'verified rides')}${kpi(num(r.km),'verified km')}${kpi(r.places,'places')}${kpi(r.solo||0,'solo rides')}${kpi(num(r.progress&&r.progress.xp),'XP'+(r.progress&&r.progress.rank?' · '+r.progress.rank.name:''))}${kpi(r.hosted,'hosted')}</div>
  <h3 style="font-size:20px;margin:18px 0 8px">Next gear</h3>
  ${p.item?`<div class="card"><div class="row"><b>${esc(p.item.name)}</b><span class="sp"></span><b>${p.pct}%</b></div><div class="bar" style="margin:8px 0"><i style="width:${p.pct}%"></i></div>
    ${p.parts.map(x=>`<div class="row small"><span>${esc(x.l)}</span><span class="sp"></span><span>${num(x.v)} / ${num(x.g)}</span></div>`).join('')}
    ${p.untracked?`<div class="small mute" style="margin-top:6px">Not tracked yet: ${esc(p.untracked)}</div>`:''}</div>`:'<p class="mute">All gear claimed.</p>'}
  <h3 style="font-size:20px;margin:18px 0 8px">Rides</h3>
  ${(r.progress&&r.progress.recent||[]).length?r.progress.recent.map(x=>{const c=x.checks||{};const ok=k=>c[k]&&c[k].ok?'✓':'✗';
    return `<div class="small" style="padding:6px 0;border-bottom:1px solid var(--line)"><div class="row"><span class="pill ${x.status==='verified'?'st-delivered':'st-cancelled'}">${x.status==='verified'?'Verified':'Solo'}</span><b>${esc(x.headline||x.title||'Ride')}</b><span class="sp"></span><span class="mute">${esc(day(x.started_at))}</span></div>
      <div class="mute">${num(x.km)} km · ${x.finishers||0} reached · start ${ok('start')} destination ${ok('dest')} other rider ${ok('buddy')} route ${ok('sanity')}${c.sanity&&c.sanity.jumps?` · ${c.sanity.jumps} jump(s)`:''}</div></div>`;}).join(''):'<p class="mute small">No rides with check-ins yet.</p>'}
  <h3 style="font-size:20px;margin:18px 0 8px">Claims</h3>
  ${cs.length?cs.map(c=>`<div class="row small" style="padding:6px 0;border-bottom:1px solid var(--line)"><span class="pill st-${c.status}">${esc(STATUS_LABEL[c.status])}</span><b>${esc(c.item_name)}</b><span class="sp"></span><span class="mute">${esc(day(c.claimed_at))}</span></div>`).join(''):'<p class="mute small">No claims yet.</p>'}
  <h3 style="font-size:20px;margin:18px 0 8px">Log a claim by hand</h3>
  ${usedMonth?'<p class="note">This rider already has a claim this month. One claim per rider per month.</p>':free.length?`<div class="card"><div class="form" style="border:0;margin:0;padding:0">
    <div><label for="nItem">Item</label><select id="nItem">${free.map(i=>`<option value="${esc(i.id)}">${esc(i.name)}</option>`).join('')}</select></div>
    <div><label for="nSize">Size</label><input type="text" id="nSize" placeholder="L"></div>
    <div><label for="nName">Name</label><input type="text" id="nName" value="${esc(r.name||'')}"></div>
    <div><label for="nPhone">Phone</label><input type="text" id="nPhone" value="${esc(r.phone||'')}"></div>
    <div><label for="nPin">Pincode</label><input type="text" id="nPin" inputmode="numeric"></div>
    <div style="grid-column:1/-1"><label for="nAddr">Address</label><textarea id="nAddr"></textarea></div></div>
    <button class="btn pri" type="button" id="nGo" style="margin-top:10px">Log claim</button></div>`:'<p class="mute small">Every item is claimed.</p>'}`;
  const d=$('#drawer');d.classList.add('open');$('#dClose').focus();
  $('#dClose').onclick=closeRider;d.onclick=e=>{if(e.target===d)closeRider();};
  const go=$('#nGo');if(go)go.onclick=async()=>{go.disabled=true;
    try{await rpc('admin_claim_create',{p_user:id,p_item:$('#nItem').value,p:{size:$('#nSize').value.trim(),ship_name:$('#nName').value.trim(),ship_phone:$('#nPhone').value.trim(),ship_pincode:$('#nPin').value.trim(),ship_address:$('#nAddr').value.trim()}});
      toast('Claim logged');closeRider();S.tab='claims';S.cf='open';await load();}
    catch(e){toast(/duplicate|unique/i.test(e.message)?'This rider already has a claim this month or for this item':'Could not log: '+e.message);go.disabled=false;}};
}
function closeRider(){$('#drawer').classList.remove('open');}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#drawer').classList.contains('open'))closeRider();});

function csv(name,cols,rows){
  const cell=v=>{v=v==null?'':String(v);if(/^[=+\-@]/.test(v))v="'"+v;return /[",\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;};
  const t=[cols.join(','),...rows.map(r=>cols.map(c=>cell(r[c])).join(','))].join('\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/csv'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
sb.auth.onAuthStateChange((ev)=>{if(ev==='SIGNED_OUT')location.reload();});
boot();
