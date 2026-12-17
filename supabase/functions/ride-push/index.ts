// @ts-nocheck
// ComeOff group-ride push notifications.
// Riders' phones register here when they join a ride; when someone sends a quick message, SOS, status, voice clip,
// reaches the meetup or starts the ride, every other rider whose app isn't on screen gets a notification.
// Only fixed message types are sent, so this can't be used to push arbitrary text to people.
import { createClient } from 'jsr:@supabase/supabase-js@2';
import { newVapid, sendPush } from './webpush.ts';

const db = createClient(Deno.env.get('SUPABASE_URL')!, Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!, { auth: { persistSession: false } });
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'authorization, apikey, content-type, x-client-info', 'Access-Control-Allow-Methods': 'POST, OPTIONS' };
const json = (b: unknown, s = 200) => new Response(JSON.stringify(b), { status: s, headers: { ...CORS, 'Content-Type': 'application/json' } });

const QUICK = ['Fuel stop ahead', 'Slow down', 'Pull over', 'Police check ahead', 'Pothole ahead', 'All good', 'Wait for me'];
const GSTAT: Record<string, string> = { leaving: 'Leaving now', late: 'Running 10 min late', fuel: 'At a fuel stop', traffic: 'Stuck in traffic', here: "I'm at the meetup", ready: 'Ready to ride' };
const PUSH_HOSTS = /(^|\.)(googleapis\.com|push\.apple\.com|mozilla\.com|mozaws\.net|notify\.windows\.com)$/;
const okCode = (c: unknown) => typeof c === 'string' && /^[A-Z0-9]{4,8}$/.test(c);
const okId = (c: unknown) => typeof c === 'string' && /^[\w-]{3,40}$/.test(c);
const name = (n: unknown) => String(n || 'A rider').replace(/[\u0000-\u001f<>]/g, '').trim().slice(0, 24) || 'A rider';

let VAPID: { pub: string; jwk: JsonWebKey } | null = null;
async function vapid() {
  if (VAPID) return VAPID;
  let { data } = await db.from('push_keys').select('pub,jwk').eq('id', 1).maybeSingle();
  if (!data) { const k = await newVapid(); await db.from('push_keys').upsert({ id: 1, pub: k.pub, jwk: k.jwk }, { onConflict: 'id', ignoreDuplicates: true }); ({ data } = await db.from('push_keys').select('pub,jwk').eq('id', 1).single()); }
  return (VAPID = data);
}

function message(k: string, n: string, x: unknown, code: string) {
  switch (k) {
    case 'msg': return QUICK.includes(x as string) ? { t: `${n}: ${x}`, b: `Group ride ${code}` } : null;
    case 'st': return GSTAT[x as string] ? { t: `${n}: ${GSTAT[x as string]}`, b: `Group ride ${code}` } : null;
    case 'sos': return { t: `SOS from ${n}`, b: 'They need help. Open ComeOff to see where they are.', sos: true };
    case 'voice': return { t: `${n} sent a voice message`, b: 'Open ComeOff to hear it.' };
    case 'here': return { t: `${n} reached the meetup`, b: `Group ride ${code}` };
    case 'go': return { t: `${n} started the ride`, b: 'Ride out. Ride safe.' };
  }
  return null;
}

const recent = new Map<string, number[]>();
function nudgeLimited(k: string) { const now = Date.now(), a = (recent.get(k) || []).filter(t => now - t < 600000); a.push(now); recent.set(k, a); return a.length > 6; }
function limited(code: string) { const now = Date.now(), a = (recent.get(code) || []).filter(t => now - t < 60000); a.push(now); recent.set(code, a); return a.length > 40; }

// Ride-code actions need a signed-in rider who is on the ride; only the automated self-test codes (SELF + 4 digits) skip that.
const isSelftest = (c: unknown) => typeof c === 'string' && /^SELF\d{4}$/.test(c);
async function rideUser(req: Request, code: string) {
  const tok = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (!tok || tok.split('.').length !== 3) return { error: 'sign in first', status: 401 };
  const { data } = await db.auth.getUser(tok);
  const me = data?.user?.id;
  if (!me) return { error: 'sign in first', status: 401 };
  const { data: acc } = await db.rpc('code_access', { p_code: code, p_user: me });
  if (acc === 'denied') return { error: 'not on this ride', status: 403 };
  const { data: prof } = await db.from('profiles').select('name').eq('id', me).maybeSingle();
  return { me, name: prof?.name as string | undefined };
}

Deno.serve(async (req) => {
  if (req.method === 'OPTIONS') return new Response('ok', { headers: CORS });
  if (req.method !== 'POST') return json({ error: 'POST only' }, 405);
  let q: any; try { q = await req.json(); } catch { return json({ error: 'bad json' }, 400); }
  try {
    if (q.a === 'key') return json({ key: (await vapid()).pub });

    if (q.a === 'sub') {
      const s = q.sub;
      if (!okCode(q.code) || !okId(q.rider) || !s || typeof s.endpoint !== 'string' || !s.keys?.p256dh || !s.keys?.auth) return json({ error: 'bad subscription' }, 400);
      let host = ''; try { const u = new URL(s.endpoint); if (u.protocol !== 'https:') throw 0; host = u.hostname; } catch { return json({ error: 'bad endpoint' }, 400); }
      if (!PUSH_HOSTS.test(host)) return json({ error: 'unknown push service' }, 400);
      if (!isSelftest(q.code)) { const u = await rideUser(req, q.code); if ('error' in u) return json({ error: u.error }, u.status); }
      await db.from('ride_push_subs').upsert({ endpoint: s.endpoint, code: q.code, rider: q.rider, sub: { endpoint: s.endpoint, keys: { p256dh: s.keys.p256dh, auth: s.keys.auth } }, fg: !!q.fg, updated_at: new Date().toISOString() });
      await db.from('ride_push_subs').delete().lt('updated_at', new Date(Date.now() - 3 * 86400000).toISOString());
      return json({ ok: true });
    }
    if (q.a === 'fg') { if (typeof q.endpoint !== 'string') return json({ error: 'bad' }, 400); await db.from('ride_push_subs').update({ fg: !!q.fg, updated_at: new Date().toISOString() }).eq('endpoint', q.endpoint); return json({ ok: true }); }
    if (q.a === 'off') { if (typeof q.endpoint !== 'string') return json({ error: 'bad' }, 400); await db.from('ride_push_subs').delete().eq('endpoint', q.endpoint); return json({ ok: true }); }

    // ---- signed-in actions: verify the rider's own session token
    if (q.a === 'usub' || q.a === 'notify_invite' || q.a === 'notify_rsvp' || q.a === 'notify_nudge' || q.a === 'signup') {
      const tok = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
      const { data: ud } = tok ? await db.auth.getUser(tok) : { data: null };
      const me = ud?.user?.id;
      if (!me) return json({ error: 'sign in first' }, 401);
      if (q.a === 'usub') {
        const s = q.sub; let host = '';
        try { const u = new URL(s.endpoint); if (u.protocol !== 'https:') throw 0; host = u.hostname; } catch { return json({ error: 'bad endpoint' }, 400); }
        if (!PUSH_HOSTS.test(host) || !s.keys?.p256dh || !s.keys?.auth) return json({ error: 'bad subscription' }, 400);
        await db.from('user_push_subs').upsert({ endpoint: s.endpoint, user_id: me, sub: { endpoint: s.endpoint, keys: { p256dh: s.keys.p256dh, auth: s.keys.auth } }, updated_at: new Date().toISOString() });
        return json({ ok: true });
      }
      const { data: prof } = await db.from('profiles').select('name').eq('id', me).maybeSingle();
      const who = name(prof?.name);
      const pushUsers = async (ids: string[], payload: any) => {
        if (!ids.length) return 0;
        const { data: subs } = await db.from('user_push_subs').select('endpoint,sub').in('user_id', ids);
        const v = await vapid(); let n = 0;
        await Promise.all((subs || []).map(async r => { try { const resp = await sendPush(r.sub, payload, v, { ttl: 86400, urgency: 'normal' });
          if (resp.status === 404 || resp.status === 410) await db.from('user_push_subs').delete().eq('endpoint', r.endpoint); else if (resp.status < 300) n++; } catch { /* skip */ } }));
        return n;
      };
      const when = (t: string) => new Date(t).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
      if (q.a === 'notify_invite') {
        if (typeof q.ride !== 'string' || !Array.isArray(q.users)) return json({ error: 'bad' }, 400);
        const { data: g } = await db.from('group_rides').select('id,slug,title,starts_at,owner').eq('id', q.ride).maybeSingle();
        if (!g) return json({ error: 'not found' }, 404);
        const { data: mem } = await db.from('group_ride_members').select('user_id').eq('ride_id', g.id).eq('user_id', me).maybeSingle();
        if (g.owner !== me && !mem) return json({ error: 'not your ride' }, 403);
        // only people the inviter actually invited to this ride
        const { data: inv } = await db.from('group_ride_members').select('user_id').eq('ride_id', g.id).eq('status', 'invited').eq('invited_by', me).in('user_id', q.users.slice(0, 50));
        const n = await pushUsers((inv || []).map(r => r.user_id), { t: `${who} invited you to a ride`, b: `${g.title} · ${when(g.starts_at)}`, tag: `co-inv-${g.slug}`, url: `/?r=${g.slug}` });
        return json({ ok: true, sent: n });
      }
      if (q.a === 'notify_nudge') {
        // "Are you riding?" to riders on this ride who haven't said they're going. Only the ride's own people can send it.
        if (typeof q.ride !== 'string' || !Array.isArray(q.users)) return json({ error: 'bad' }, 400);
        const { data: g } = await db.from('group_rides').select('id,slug,title,starts_at,owner').eq('id', q.ride).maybeSingle();
        if (!g) return json({ error: 'not found' }, 404);
        const { data: mem } = await db.from('group_ride_members').select('status').eq('ride_id', g.id).eq('user_id', me).maybeSingle();
        if (g.owner !== me && !(mem && mem.status === 'going')) return json({ error: 'not your ride' }, 403);
        if (nudgeLimited('nudge:' + g.id + ':' + me)) return json({ error: 'slow down' }, 429);
        // live: the group has started gathering, so nudge anyone on the ride who hasn't opened it yet
        const sts = q.live ? ['going', 'maybe', 'invited'] : ['invited', 'maybe'];
        const { data: who2 } = await db.from('group_ride_members').select('user_id').eq('ride_id', g.id).in('status', sts).in('user_id', q.users.slice(0, 50));
        const ids = (who2 || []).map(r => r.user_id).concat(q.live && q.users.includes(g.owner) ? [g.owner] : []).filter(u => u !== me);
        const n = await pushUsers(ids, q.live
          ? { t: `${who}: the group is getting ready`, b: `${g.title}. Open ComeOff to join the live ride.`, tag: `co-live-${g.slug}`, url: `/?r=${g.slug}` }
          : { t: `${who}: are you riding?`, b: `${g.title} · ${when(g.starts_at)}. Tap to say if you're in.`, tag: `co-nudge-${g.slug}`, url: `/?r=${g.slug}` });
        return json({ ok: true, sent: n });
      }
      if (q.a === 'signup') {
        // A new rider finished signing up: tell the admins once (phone alert, plus Slack if a webhook is set).
        const u = ud.user;
        if (Date.now() - new Date(u.created_at).getTime() > 86400000) return json({ ok: true, new: false });
        const method = u.app_metadata?.provider === 'google' ? 'Google' : u.phone ? 'phone' : 'email';
        const { data: ins, error } = await db.from('signup_alerts').insert({ user_id: me, method }).select('user_id');
        if (error || !ins?.length) return json({ ok: true, new: false });
        const { count } = await db.from('profiles').select('id', { count: 'exact', head: true });
        const { data: admins } = await db.from('app_admins').select('user_id');
        const title = `New rider on ComeOff: ${who}`, body = `Signed up with ${method} · rider #${count ?? '?'}`;
        const n = await pushUsers((admins || []).map(a => a.user_id).filter(a => a !== me), { t: title, b: body, tag: `co-signup-${me}`, url: '/' });
        const hook = Deno.env.get('SLACK_WEBHOOK_URL');
        let slack = false;
        if (hook && /^https:\/\/hooks\.slack\.com\//.test(hook)) {
          try { const r = await fetch(hook, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: `:motorcycle: *${title}*\n${body}` }) }); slack = r.ok; } catch { /* ignore */ }
        }
        return json({ ok: true, new: true, pushed: n, slack });
      }
      if (q.a === 'notify_rsvp') {
        const { data: g } = await db.from('group_rides').select('id,slug,title,owner').eq('slug', String(q.slug || '')).maybeSingle();
        if (!g || g.owner === me) return json({ ok: true, sent: 0 });
        const { data: mem } = await db.from('group_ride_members').select('status').eq('ride_id', g.id).eq('user_id', me).maybeSingle();
        if (!mem || !['going', 'maybe', 'no'].includes(mem.status)) return json({ ok: true, sent: 0 });
        const txt = mem.status === 'going' ? 'is going' : mem.status === 'maybe' ? 'might come' : "can't make it";
        const n = await pushUsers([g.owner], { t: `${who} ${txt}`, b: g.title, tag: `co-rsvp-${g.slug}-${me}`, url: `/?r=${g.slug}` });
        return json({ ok: true, sent: n });
      }
    }

    // Ride reminders a rider turned on: a once-a-minute database job calls this with its key; due reminders go to that rider's phones.
    if (q.a === 'tick') {
      const { data: k } = await db.from('cron_keys').select('key').eq('id', 'reminders').maybeSingle();
      if (!k || typeof q.key !== 'string' || q.key !== k.key) return json({ error: 'no' }, 403);
      const { data: due, error } = await db.rpc('claim_due_reminders');
      if (error) throw error;
      if (!due || !due.length) return json({ ok: true, due: 0, sent: 0 });
      const ids = [...new Set(due.map((r: any) => r.user_id))];
      const { data: subs } = await db.from('user_push_subs').select('endpoint,sub,user_id').in('user_id', ids);
      const v = await vapid(); let sent = 0;
      await Promise.all(due.flatMap((r: any) => (subs || []).filter(s => s.user_id === r.user_id).map(async s => {
        const alarm = r.kind === 'wake';
        try {
          const resp = await sendPush(s.sub, { t: r.title, b: r.body, tag: `co-rem-${r.id}`, url: r.url, alarm }, v, { ttl: 1800, urgency: alarm || r.kind === 'leave' ? 'high' : 'normal' });
          if (resp.status === 404 || resp.status === 410) await db.from('user_push_subs').delete().eq('endpoint', s.endpoint); else if (resp.status < 300) sent++;
        } catch { /* skip */ }
      })));
      return json({ ok: true, due: due.length, sent });
    }

    if (q.a === 'send') {
      if (!okCode(q.code) || !okId(q.from)) return json({ error: 'bad' }, 400);
      let who = q.n;
      if (!isSelftest(q.code)) { const u = await rideUser(req, q.code); if ('error' in u) return json({ error: u.error }, u.status); who = u.name || q.n; }
      const n = name(who), m = message(String(q.k), n, q.x, q.code);
      if (!m) return json({ error: 'unknown message' }, 400);
      if (limited(q.code)) return json({ error: 'slow down' }, 429);
      // phones that reported being on screen in the last 3 minutes already show it in the app
      const fresh = new Date(Date.now() - 180000).toISOString();
      const { data: subs } = await db.from('ride_push_subs').select('endpoint,sub,fg,updated_at').eq('code', q.code).neq('rider', q.from);
      const targets = (subs || []).filter(r => !(r.fg && r.updated_at > fresh));
      const v = await vapid();
      const payload = { ...m, code: q.code, tag: `co-${q.k}-${q.from}`, url: `/?ride=${q.code}` };
      const res = await Promise.all(targets.map(async r => {
        try {
          const resp = await sendPush(r.sub, payload, v, { ttl: q.k === 'sos' ? 3600 : 900, urgency: 'high' });
          if (resp.status === 404 || resp.status === 410) await db.from('ride_push_subs').delete().eq('endpoint', r.endpoint);
          return resp.status;
        } catch (e) { return 'err'; }
      }));
      return json({ ok: true, sent: res.filter(s => typeof s === 'number' && s < 300).length, skipped: (subs || []).length - targets.length, status: res });
    }
    return json({ error: 'unknown action' }, 400);
  } catch (e) { console.error(e); return json({ error: 'server error' }, 500); }
});
