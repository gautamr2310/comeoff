// @ts-nocheck
// ComeOff connector: a remote MCP server (Streamable HTTP, stateless JSON) for Muse, Claude and ChatGPT.
// Riders sign in with their own ComeOff account through Supabase Auth's OAuth 2.1 server and approve access on
// comeoff.in/oauth/consent/. Every call runs as that rider, so the same database rules as the app apply.
import { createClient } from 'jsr:@supabase/supabase-js@2';

const SB = Deno.env.get('SUPABASE_URL')!, ANON = Deno.env.get('SUPABASE_ANON_KEY')!;
// Public address: https://mcp.comeoff.in (a Vercel pass-through that forwards to .../comeoff-mcp/p); the Supabase address still works directly.
const DIRECT = 'https://fttreqayejhsemphkqyj.supabase.co/functions/v1/comeoff-mcp', PUBLIC = 'https://mcp.comeoff.in';
const selfOf = (u: URL) => /\/comeoff-mcp\/p(\/|$)/.test(u.pathname) ? PUBLIC : DIRECT;
const metaOf = (self: string) => self + '/.well-known/oauth-protected-resource';
const SITE = 'https://comeoff.in';
const VERSIONS = ['2025-06-18', '2025-03-26', '2024-11-05'];
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'authorization, content-type, mcp-session-id, mcp-protocol-version, last-event-id',
  'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS', 'Access-Control-Expose-Headers': 'WWW-Authenticate, Mcp-Session-Id' };
const send = (b: unknown, s = 200, h: Record<string, string> = {}) => new Response(b === null ? null : JSON.stringify(b), { status: s, headers: { ...CORS, ...(b === null ? {} : { 'Content-Type': 'application/json' }), ...h } });
const anon = createClient(SB, ANON, { auth: { persistSession: false } });

// ---------- public ride data (same source as the ride guides on comeoff.in) ----------
let DATA: { at: number; places: any[] } | null = null;
async function places() {
  if (DATA && Date.now() - DATA.at < 3600e3) return DATA.places;
  const r = await fetch(Deno.env.get('COMEOFF_DATA_URL') || SITE + '/rides/data.json', { headers: { 'Cache-Control': 'no-cache' } });
  if (!r.ok) { if (DATA) return DATA.places; throw new Error('Ride data is unavailable right now.'); }
  DATA = { at: Date.now(), places: (await r.json()).places }; return DATA.places;
}
const norm = (s: string) => String(s || '').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
async function findPlace(q: string) {
  const all = await places(), n = norm(q);
  if (!n) throw new Error('Name a place, for example "Nandi Hills".');
  return all.find(p => p.id === n.replace(/ /g, '') || norm(p.slug) === n || norm(p.name) === n)
    || all.find(p => norm(p.name).includes(n) || n.includes(norm(p.name).split(' ')[0]) && norm(p.name).split(' ')[0].length > 4)
    || (() => { throw new Error(`"${q}" isn't one of ComeOff's ${all.length} places. Use find_rides to see them.`); })();
}
const rideHrs = (km: number) => Math.max(20, Math.round(km / 45 * 60));
const hm = (m: number) => { const h = Math.floor(m / 60), r = m % 60; return h ? `${h} h${r ? ' ' + r + ' min' : ''}` : `${r} min`; };
const ist = (d: Date | string) => new Date(d).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
const istDate = (d: Date) => new Date(d.getTime() + 5.5 * 36e5).toISOString().slice(0, 10);
const brief = (p: any) => ({ name: p.name, kind: p.tags, distance_km_one_way: p.km, riding_time_one_way: hm(rideHrs(p.km)), best_time: p.arrive, time_there_hours: p.stay, about: p.blurb, guide: p.guide, plan_in_app: `${SITE}/?go=${p.id}` });
const slugOf = (s: string) => { const m = String(s || '').match(/[?&]r=([a-z0-9]{6,16})/i); return (m ? m[1] : String(s || '').trim()).toLowerCase(); };
const rid10 = () => { const a = 'abcdefghjkmnpqrstuvwxyz23456789'; return [...crypto.getRandomValues(new Uint8Array(10))].map(x => a[x % a.length]).join(''); };
const code8 = () => { const a = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; let s; do { s = [...crypto.getRandomValues(new Uint8Array(8))].map(x => a[x % 32]).join(''); } while (/^SELF/.test(s)); return s; };
const dbErr = (e: any) => { const m = e?.message || String(e); return new Error(/JWT|jwt|token/.test(m) ? 'Your ComeOff sign-in expired. Reconnect ComeOff.' : m); };

// ---------- tools ----------
const RO = { readOnlyHint: true, destructiveHint: false, openWorldHint: false };
const TOOLS = [
  { name: 'find_rides', title: 'Find rides from Bangalore', annotations: { ...RO, title: 'Find rides from Bangalore' },
    description: "Lists ComeOff's curated motorcycle rides from Bangalore that fit the time or distance a rider has, the longest that fit first (nearest first when no limit is given). Use for questions like 'where can I ride on Sunday morning?' or 'a sunrise ride under 80 km'.",
    inputSchema: { type: 'object', properties: {
      hours: { type: 'number', description: 'Total time the rider has for the ride, out and back, in hours (e.g. 4 for a morning).' },
      days: { type: 'integer', minimum: 1, maximum: 4, description: 'Number of days for longer trips (2 = weekend).' },
      max_km: { type: 'number', description: 'Longest one-way distance from Bangalore in km.' },
      kind: { type: 'string', description: "A type of place or time to filter by, e.g. 'sunrise', 'fort', 'waterfall', 'lake', 'temple', 'forest', 'trek'." },
      limit: { type: 'integer', minimum: 1, maximum: 20, description: 'How many rides to return (default 8).' } } } },
  { name: 'get_ride_guide', title: 'Get a ride guide', annotations: { ...RO, title: 'Get a ride guide' },
    description: 'Full ComeOff guide for one place: routes riders take, when to start, season, where groups meet, breakfast, fuel, photo stops and warnings.',
    inputSchema: { type: 'object', required: ['place'], properties: { place: { type: 'string', description: "Place name, e.g. 'Nandi Hills' or 'Skandagiri'." } } } },
  { name: 'plan_ride', title: 'Plan a ride', annotations: { ...RO, title: 'Plan a ride' },
    description: 'Rough timing for riding to a place on a given day (when to leave, riding time, back home) plus a link that opens the full ComeOff plan with route, fuel, breakfast and photo stops.',
    inputSchema: { type: 'object', required: ['place'], properties: {
      place: { type: 'string', description: 'Place name.' },
      date: { type: 'string', description: 'Ride date as YYYY-MM-DD (India time). Defaults to tomorrow.' },
      when: { type: 'string', enum: ['early', 'day', 'night'], description: "'early' (sunrise or early morning, default), 'day' or 'night'." } } } },
  { name: 'list_my_rides', title: 'List my group rides', annotations: { ...RO, title: 'List my group rides' },
    description: "The rider's upcoming ComeOff group rides (ones they host or were invited to), with their reply for each.",
    inputSchema: { type: 'object', properties: {} } },
  { name: 'get_group_ride', title: 'Get a group ride', annotations: { ...RO, title: 'Get a group ride' },
    description: "Details of one group ride the rider is part of: time, place, meetup, host, notes and who is going, maybe or hasn't replied.",
    inputSchema: { type: 'object', required: ['ride'], properties: { ride: { type: 'string', description: 'The ride link (https://comeoff.in/?r=...) or its code from list_my_rides.' } } } },
  { name: 'create_group_ride', title: 'Create a group ride', annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: false, title: 'Create a group ride' },
    description: "Creates a ComeOff group ride hosted by the rider and returns its invite link to share with friends (for example on WhatsApp). Confirm the place, date and time with the rider before calling.",
    inputSchema: { type: 'object', required: ['place', 'date', 'time'], properties: {
      place: { type: 'string', description: 'Place name from find_rides.' },
      date: { type: 'string', description: 'YYYY-MM-DD, India time.' },
      time: { type: 'string', description: 'Meetup time as HH:MM, 24-hour India time, e.g. 05:30.' },
      title: { type: 'string', maxLength: 80, description: "Optional name, default 'Ride to <place>'." },
      notes: { type: 'string', maxLength: 500, description: 'Optional note for the group, e.g. full gear, fuel up before.' } } } },
  { name: 'rsvp_group_ride', title: 'Reply to a group ride', annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: false, title: 'Reply to a group ride' },
    description: "Sets the rider's reply to a group ride: going, maybe or no. The host is told in the app.",
    inputSchema: { type: 'object', required: ['ride', 'status'], properties: { ride: { type: 'string', description: 'Ride link or code.' }, status: { type: 'string', enum: ['going', 'maybe', 'no'] } } } },
  { name: 'set_ride_reminders', title: 'Set ride reminders', annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: false, title: 'Set ride reminders' },
    description: "Turns ComeOff reminders on or off for a group ride the rider is going to: night before at 9 PM, a wake-up alarm, time to leave, a roll call 10 minutes before the meet and a back-home check. They arrive on phones where ComeOff alerts are on.",
    inputSchema: { type: 'object', required: ['ride'], properties: {
      ride: { type: 'string', description: 'Ride link or code.' },
      on: { type: 'boolean', description: 'true to turn on (default), false to turn off.' },
      get_ready_minutes: { type: 'integer', minimum: 15, maximum: 120, description: 'Time the rider needs to get ready before leaving (default 45).' },
      travel_minutes: { type: 'integer', minimum: 5, maximum: 120, description: "Time to ride from home to the meetup (default 30)." } } } },
  { name: 'my_rewards', title: 'My ComeOff rewards', annotations: { ...RO, title: 'My ComeOff rewards' },
    description: "The rider's XP, rank and progress to the next rank, ride stats, awards and whether this month's gear claim is used.",
    inputSchema: { type: 'object', properties: {} } },
];

async function call(name: string, a: any, db: any, me: string) {
  switch (name) {
    case 'find_rides': {
      let maxKm = a.max_km ?? null;
      if (maxKm == null && a.days) maxKm = a.days >= 3 ? 600 : a.days === 2 ? 400 : 250;
      if (maxKm == null && a.hours) maxKm = Math.max(30, Math.round(a.hours * 45 / 2 * 0.7));
      const k = norm(a.kind || ''), all = await places();
      const list = all.filter(p => (maxKm == null || p.km <= maxKm) && (!k || norm(p.tags + ' ' + p.arrive + ' ' + p.blurb).includes(k)))
        .sort((x, y) => maxKm ? y.km - x.km : x.km - y.km).slice(0, Math.min(a.limit || 8, 20));
      return { count: list.length, max_km_one_way: maxKm, rides: list.map(brief), all_rides: SITE + '/rides/' };
    }
    case 'get_ride_guide': {
      const p = await findPlace(a.place);
      return { ...brief(p), start: p.start, season: p.season, routes: p.routes, meet_at: p.meet.map(m => m.name), breakfast: p.breakfast, fuel: p.fuel, photo_stops: p.photo, before_you_go: p.warn, timing_tip: p.timing_tip, permits_and_hours: p.note };
    }
    case 'plan_ride': {
      const p = await findPlace(a.place), when = a.when || 'early';
      const date = a.date || istDate(new Date(Date.now() + 864e5));
      if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error('Use the date as YYYY-MM-DD.');
      const ride = rideHrs(p.km) + 15 * Math.floor(rideHrs(p.km) / 90);
      const arrive = when === 'night' ? 22 * 60 : when === 'day' ? 10 * 60 : p.arrive === 'sunrise' ? 6 * 60 + 10 : 8 * 60;
      const leave = Math.max(3 * 60 + 30, arrive - ride - 15), back = p.stay >= 8 ? null : arrive + p.stay * 60 + ride;
      const t = (m: number) => { const h = Math.floor(m / 60) % 24, mm = String(Math.round(m % 60)).padStart(2, '0'); return `${(h + 11) % 12 + 1}:${mm} ${h < 12 ? 'AM' : 'PM'}`; };
      return { place: p.name, date, leave_around: t(leave), riding_time_one_way: hm(ride), arrive_around: t(leave + ride + 15), back_home_around: back ? t(back) : 'Overnight trip: stay the night',
        start_advice: p.start, meet_at: p.meet.map(m => m.name)[0] || null, breakfast: p.breakfast[0] || null, before_you_go: p.warn.slice(0, 3),
        note: 'Times are estimates from central Bangalore. The ComeOff plan works out exact times, route, fuel, breakfast and photo stops for your start point and that day\'s weather.',
        open_full_plan: `${SITE}/?go=${p.id}&d=${date}&s=${when}` };
    }
    case 'list_my_rides': {
      const since = new Date(Date.now() - 6 * 36e5).toISOString();
      const [r, m] = await Promise.all([db.from('group_rides').select('id,slug,title,starts_at,dest,owner').gte('starts_at', since).order('starts_at').limit(30), db.from('group_ride_members').select('ride_id,status').eq('user_id', me)]);
      if (r.error) throw dbErr(r.error);
      const st: Record<string, string> = {}; (m.data || []).forEach((x: any) => st[x.ride_id] = x.status);
      return { rides: (r.data || []).map((g: any) => ({ title: g.title, when: ist(g.starts_at), place: g.dest?.name || null, you: g.owner === me ? 'host' : (st[g.id] || 'invited'), ride: g.slug, link: `${SITE}/?r=${g.slug}` })) };
    }
    case 'get_group_ride': {
      const { data: g, error } = await db.rpc('ride_by_slug', { s: slugOf(a.ride) });
      if (error) throw dbErr(error);
      if (!g) throw new Error("Ride not found, or you're not on it.");
      const grp: Record<string, string[]> = { going: [], maybe: [], invited: [], no: [] };
      (g.members || []).forEach((x: any) => (grp[x.status] || grp.no).push(x.name));
      return { title: g.title, when: ist(g.starts_at), place: g.dest?.name || null, meet_at: g.meet?.name || null, host: g.owner_name || null, notes: g.notes || null,
        you: g.mine ? 'host' : (g.my_status || 'invited'), going: [g.owner_name, ...grp.going].filter(Boolean), maybe: grp.maybe, not_replied: grp.invited, not_coming: grp.no, link: `${SITE}/?r=${g.slug}` };
    }
    case 'create_group_ride': {
      const p = await findPlace(a.place);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(a.date || '') || !/^\d{1,2}:\d{2}$/.test(a.time || '')) throw new Error('Give the date as YYYY-MM-DD and the time as HH:MM (24-hour).');
      const starts = new Date(`${a.date}T${a.time.padStart(5, '0')}:00+05:30`);
      if (isNaN(+starts) || starts.getTime() < Date.now() + 15 * 6e4) throw new Error('Pick a time at least 15 minutes from now.');
      if (starts.getTime() > Date.now() + 90 * 864e5) throw new Error('Group rides can be planned up to 90 days ahead.');
      const m = p.meet[0] ? { name: p.meet[0].name, lat: p.meet[0].lat, lon: p.meet[0].lon, kind: 'Regroup' } : null;
      const h = +a.time.split(':')[0];
      const row = { id: crypto.randomUUID(), slug: rid10(), owner: me, title: String(a.title || `Ride to ${p.name.replace(/\s*\(.*\)/, '')}`).slice(0, 80), starts_at: starts.toISOString(),
        dest: { id: p.id, name: p.name, lat: p.lat, lon: p.lon }, meet: m, plan: { link: `${SITE}/?go=${p.id}&d=${a.date}`, label: '', km: p.km, slot: h >= 20 || h < 3 ? 'night' : h < 8 ? 'early' : 'day', stops: [] },
        code: code8(), notes: a.notes ? String(a.notes).slice(0, 500) : null };
      const { error } = await db.from('group_rides').insert(row);
      if (error) throw dbErr(error);
      const link = `${SITE}/?r=${row.slug}`;
      return { created: true, title: row.title, when: ist(starts), place: p.name, meet_at: m?.name || null, link, ride: row.slug,
        invite_message: `come off machi! ${row.title}, ${ist(starts)}${m ? ', meet at ' + m.name : ''}. Plan and RSVP: ${link}` };
    }
    case 'rsvp_group_ride': {
      if (!['going', 'maybe', 'no'].includes(a.status)) throw new Error("Status must be going, maybe or no.");
      const { data: g, error } = await db.rpc('join_ride', { s: slugOf(a.ride), st: a.status });
      if (error) throw dbErr(error);
      return { ok: true, title: g?.title, when: g ? ist(g.starts_at) : null, you: a.status, link: g ? `${SITE}/?r=${g.slug}` : null };
    }
    case 'set_ride_reminders': {
      const { data: g, error } = await db.rpc('ride_by_slug', { s: slugOf(a.ride) });
      if (error) throw dbErr(error);
      if (!g) throw new Error("Ride not found, or you're not on it.");
      const on = a.on !== false;
      if (on && !g.mine && !['going', 'maybe'].includes(g.my_status)) throw new Error("Say you're going first (rsvp_group_ride), then turn reminders on.");
      const s = new Date(g.starts_at), ready = a.get_ready_minutes || 45, travel = a.travel_minutes || 30;
      const where = g.meet?.name || g.dest?.name || 'the meetup', leave = new Date(s.getTime() - (travel + 5) * 6e4);
      const items: any[] = [];
      if (on) {
        const dayStart = new Date(`${istDate(s)}T00:00:00+05:30`);
        if (istDate(s) > istDate(new Date())) items.push({ kind: 'night', at: new Date(dayStart.getTime() - 3 * 36e5), title: `${g.title} tomorrow`, body: `Meet at ${where}, ${ist(s)}.` });
        items.push({ kind: 'wake', at: new Date(leave.getTime() - ready * 6e4), title: 'Wake up, ride day', body: `Leave for ${where} at ${ist(leave)}.` });
        items.push({ kind: 'leave', at: leave, title: `Leave now for ${where}`, body: `The group meets at ${ist(s)}.` });
        items.push({ kind: 'roll', at: new Date(s.getTime() - 10 * 6e4), title: 'Roll call in 10 minutes', body: `Tap "I'm at the meetup" when you reach ${where}.` });
        const p = g.dest?.id ? (await places()).find(x => x.id === g.dest.id) : null;
        if (p && p.stay < 8) { const one = rideHrs(p.km) + 15 * Math.floor(rideHrs(p.km) / 90); const back = new Date(s.getTime() + (2 * one + p.stay * 60 + travel) * 6e4);
          items.push({ kind: 'home', at: new Date(back.getTime() + 30 * 6e4), title: 'Home safe?', body: `The group planned to be back from ${p.name} by about ${ist(back)}. Drop them a message once you're home.` }); }
      }
      const due = items.filter(x => x.at.getTime() > Date.now() + 60e3);
      const { data: n, error: e2 } = await db.rpc('set_reminders', { p_ref: 'group:' + g.id, p_items: due.map(x => ({ kind: x.kind, at: x.at.toISOString(), title: x.title, body: x.body, url: '/?r=' + g.slug })) });
      if (e2) throw dbErr(e2);
      return on ? { on: true, set: n, reminders: due.map(x => ({ what: x.kind, at: ist(x.at), message: x.title })), note: 'They arrive on phones where ComeOff alerts are turned on. The wake-up alarm can also be added to the phone calendar from the ride page.' }
        : { on: false, message: 'Reminders turned off for this ride.' };
    }
    case 'my_rewards': {
      const { data, error } = await db.rpc('my_rewards');
      if (error) throw dbErr(error);
      const r = data || {};
      return { xp: r.xp, rank: r.rank?.name, next_rank: r.rank?.next || null, xp_to_next: r.rank?.next_min != null ? r.rank.next_min - r.xp : null, stats: r.stats,
        awards: (r.awards || []).map((x: any) => x.id), gear_claim_used_this_month: !!r.month_claim, garage_set_up: !!r.garage, open_rewards: SITE + '/' };
    }
  }
  throw new Error('Unknown tool: ' + name);
}

// ---------- MCP over HTTP ----------
const ok = (id: unknown, result: unknown) => ({ jsonrpc: '2.0', id, result });
const fail = (id: unknown, code: number, message: string) => ({ jsonrpc: '2.0', id: id ?? null, error: { code, message } });
const unauth = (self: string, why = 'Sign in to ComeOff to use this connector.') => send({ error: 'invalid_token', error_description: why }, 401,
  { 'WWW-Authenticate': `Bearer realm="ComeOff", resource_metadata="${metaOf(self)}", error="invalid_token", error_description="${why}"` });

async function handle(msg: any, ctx: any) {
  const { id, method, params } = msg || {};
  if (!method) return fail(id, -32600, 'Invalid request');
  if (method.startsWith('notifications/')) return null;
  if (method === 'initialize') {
    const v = VERSIONS.includes(params?.protocolVersion) ? params.protocolVersion : VERSIONS[0];
    return ok(id, { protocolVersion: v, capabilities: { tools: { listChanged: false } },
      serverInfo: { name: 'comeoff', title: 'ComeOff', version: '1.0.0', websiteUrl: SITE, icons: [{ src: SITE + '/brand/comeoff-connector-icon-512.png', mimeType: 'image/png', sizes: ['512x512'] }] },
      instructions: "ComeOff plans motorcycle rides from Bangalore. Use find_rides and get_ride_guide to suggest places, plan_ride for timing, and the group ride tools to create rides, check who's coming, reply and set reminders. Times are India time (IST). Always confirm before creating a group ride." });
  }
  if (method === 'ping') return ok(id, {});
  if (method === 'tools/list') return ok(id, { tools: TOOLS });
  if (method === 'tools/call') {
    const name = params?.name, args = params?.arguments || {};
    if (!TOOLS.find(t => t.name === name)) return fail(id, -32602, 'Unknown tool: ' + name);
    try {
      const out = await call(name, args, ctx.db, ctx.me);
      return ok(id, { content: [{ type: 'text', text: JSON.stringify(out, null, 1) }], structuredContent: out, isError: false });
    } catch (e) { return ok(id, { content: [{ type: 'text', text: (e as Error).message || 'Something went wrong.' }], isError: true }); }
  }
  if (method === 'resources/list') return ok(id, { resources: [] });
  if (method === 'prompts/list') return ok(id, { prompts: [] });
  return fail(id, -32601, 'Method not found: ' + method);
}

Deno.serve(async (req) => {
  const u = new URL(req.url), self = selfOf(u);
  if (req.method === 'OPTIONS') return new Response('ok', { headers: CORS });
  if (u.pathname.endsWith('/.well-known/oauth-protected-resource') || u.pathname.includes('/.well-known/oauth-protected-resource/')) {
    return send({ resource: self, authorization_servers: [SB + '/auth/v1'], scopes_supported: ['openid', 'email', 'profile'], bearer_methods_supported: ['header'],
      resource_name: 'ComeOff', resource_documentation: SITE + '/rides/', logo_uri: SITE + '/brand/comeoff-connector-icon-512.png' }, 200, { 'Cache-Control': 'public, max-age=3600' });
  }
  if (req.method === 'GET' || req.method === 'DELETE') return send({ error: 'Use POST for MCP messages.' }, 405, { Allow: 'POST, OPTIONS' });
  if (req.method !== 'POST') return send({ error: 'POST only' }, 405);
  const tok = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '').trim();
  if (!tok || tok.split('.').length !== 3) return unauth(self);
  const { data: ud, error: ue } = await anon.auth.getUser(tok);
  if (ue || !ud?.user) return unauth(self, 'Your ComeOff sign-in expired or was revoked.');
  const ctx = { me: ud.user.id, db: createClient(SB, ANON, { auth: { persistSession: false }, global: { headers: { Authorization: `Bearer ${tok}` } } }) };
  let body: any; try { body = await req.json(); } catch { return send(fail(null, -32700, 'Parse error'), 400); }
  try {
    if (Array.isArray(body)) { const r = (await Promise.all(body.map(m => handle(m, ctx)))).filter(Boolean); return r.length ? send(r) : send(null, 202); }
    const r = await handle(body, ctx); return r ? send(r) : send(null, 202);
  } catch (e) { console.error(e); return send(fail(body?.id, -32603, 'Server error'), 500); }
});
