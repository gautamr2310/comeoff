// @ts-nocheck
// ComeOff ride tips: a database job calls this twice a day (morning and night) with its key. Riders who switched ride tips on
// get one weather nudge built from the live forecast for a ride near Bangalore. Nothing is sent twice for the same slot.
// The text is composed here from forecast numbers only, so this can't be used to push arbitrary text to people.
import { createClient } from 'jsr:@supabase/supabase-js@2';
import { sendPush } from './webpush.ts';

const db = createClient(Deno.env.get('SUPABASE_URL')!, Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!, { auth: { persistSession: false } });
const json = (b: unknown, s = 200) => new Response(JSON.stringify(b), { status: s, headers: { 'Content-Type': 'application/json' } });
async function vapid() { const { data } = await db.from('push_keys').select('pub,jwk').eq('id', 1).single(); return data; }

Deno.serve(async (req) => {
  if (req.method !== 'POST') return json({ error: 'POST only' }, 405);
  let q: any; try { q = await req.json(); } catch { return json({ error: 'bad json' }, 400); }
  try {
    const { data: k } = await db.from('cron_keys').select('key').eq('id', 'tips').maybeSingle();
    if (!k || typeof q.key !== 'string' || q.key !== k.key) return json({ error: 'no' }, 403);
    const slot = q.slot === 'am' ? 'am' : 'pm';
    const dry = !!q.dry, only = typeof q.only === 'string' && /^[0-9a-f-]{36}$/.test(q.only) ? q.only : null;
    const ist = (ms: number) => new Date(ms + 19800000).toISOString();
    const today = ist(Date.now()).slice(0, 10), tomorrow = ist(Date.now() + 86400000).slice(0, 10);
    const day = slot === 'am' ? today : tomorrow;                 // the morning the tip is about
    const h0 = slot === 'am' ? 8 : 5, h1 = slot === 'am' ? 11 : 9; // hours of that morning that matter to a rider
    const dow = new Date(day + 'T12:00:00Z').getUTCDay(), weekend = dow === 0 || dow === 6;
    const reach = slot === 'pm' && weekend ? 220 : 90;            // straight-line km from the city centre
    const { data: rides } = await db.from('rides').select('id,name,lat,lon').eq('status', 'live');
    const km = (la: number, lo: number) => { const R = 6371, p = Math.PI / 180, a = Math.sin((la - 12.9716) * p / 2) ** 2 + Math.cos(12.9716 * p) * Math.cos(la * p) * Math.sin((lo - 77.5946) * p / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(a)); };
    const cand = (rides || []).filter(r => typeof r.lat === 'number' && typeof r.lon === 'number' && km(r.lat, r.lon) <= reach && km(r.lat, r.lon) >= 20).slice(0, 40);
    if (!cand.length) return json({ ok: true, slot, sent: 0, note: 'no rides in reach' });
    const wx = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${cand.map(r => r.lat.toFixed(4)).join(',')}&longitude=${cand.map(r => r.lon.toFixed(4)).join(',')}&hourly=temperature_2m,precipitation_probability,cloud_cover&timezone=Asia%2FKolkata&forecast_days=2`);
    if (!wx.ok) return json({ error: 'forecast unavailable', status: wx.status }, 502);
    const wj = await wx.json(), arr = Array.isArray(wj) ? wj : [wj];
    const rows = cand.map((r, i) => {
      const h = arr[i]?.hourly; if (!h?.time) return null;
      const idx = h.time.map((t: string, j: number) => (t.slice(0, 10) === day && +t.slice(11, 13) >= h0 && +t.slice(11, 13) <= h1) ? j : -1).filter((j: number) => j >= 0);
      if (!idx.length) return null;
      const temps = idx.map((j: number) => h.temperature_2m[j]).filter((v: unknown) => typeof v === 'number');
      const rains = idx.map((j: number) => h.precipitation_probability[j]).filter((v: unknown) => typeof v === 'number');
      const clouds = idx.map((j: number) => h.cloud_cover[j]).filter((v: unknown) => typeof v === 'number');
      if (!temps.length || !rains.length) return null;
      return { id: r.id, name: r.name, temp: Math.round(Math.min(...temps)), rain: Math.round(Math.max(...rains)), cloud: clouds.length ? clouds.reduce((a: number, b: number) => a + b, 0) / clouds.length : 50 };
    }).filter(Boolean) as { id: string; name: string; temp: number; rain: number; cloud: number }[];
    if (!rows.length) return json({ error: 'no forecast rows' }, 502);
    const { data: past } = await db.from('tip_log').select('ride_id').order('created_at', { ascending: false }).limit(6);
    const used = new Set((past || []).map(p => p.ride_id));
    const dry_ = rows.filter(r => r.rain <= 25).sort((a, b) => a.rain - b.rain || a.temp - b.temp);
    const pick = dry_.find(r => !used.has(r.id)) || dry_[0] || null;
    const short = (n: string) => n.split(/ and |,| \(/)[0].trim().slice(0, 28);
    let title: string, body: string, url = '/';
    if (pick) {
      const sky = pick.cloud < 30 ? 'Clear skies' : pick.cloud < 70 ? 'Some cloud' : 'Overcast';
      const rainTxt = pick.rain <= 5 ? 'no rain expected' : `${pick.rain}% chance of rain`;
      url = `/?go=${encodeURIComponent(pick.id)}`;
      if (slot === 'am') { title = `${pick.temp}°C at ${short(pick.name)} this morning`; body = `${sky}, ${rainTxt} till ${h1} am. Good morning for a ride. Tap for the plan.`; }
      else { title = `Tomorrow at ${short(pick.name)}: ${pick.temp}°C at sunrise`; body = `${sky}, ${rainTxt}. Tap to plan the ride and set a wake-up.`; }
    } else {
      const least = Math.min(...rows.map(r => r.rain));
      if (slot === 'am') { title = 'Wet morning around Bangalore'; body = `Rain is likely on the rides near the city this morning (${least}% or more). If you go, carry rain gear and take it slow.`; }
      else { title = 'Rain likely tomorrow morning'; body = `The rides near the city show ${least}% or more chance of rain at sunrise. Check again in the morning before you ride.`; }
    }
    if (dry) return json({ ok: true, dry: true, slot, day, pick: pick?.id || null, title, body, url, checked: rows.length });
    const payload = { t: title, b: body, tag: `co-tip-${day}-${slot}`, url };
    let ids: string[];
    if (only) ids = [only];
    else {
      // one tip per slot per day, even if the job fires twice
      const { data: claim, error: ce } = await db.from('tip_log').insert({ day, slot, ride_id: pick?.id || null, title, body }).select('day');
      if (ce || !claim?.length) return json({ ok: true, slot, day, sent: 0, note: 'already sent' });
      const { data: on } = await db.from('profiles').select('id').eq('ride_tips', true);
      ids = (on || []).map(p => p.id);
    }
    let sent = 0, subsN = 0;
    if (ids.length) {
      const { data: subs } = await db.from('user_push_subs').select('endpoint,sub').in('user_id', ids);
      subsN = (subs || []).length;
      const v = await vapid();
      await Promise.all((subs || []).map(async r => { try { const resp = await sendPush(r.sub, payload, v, { ttl: 6 * 3600, urgency: 'normal' });
        if (resp.status === 404 || resp.status === 410) await db.from('user_push_subs').delete().eq('endpoint', r.endpoint); else if (resp.status < 300) sent++; } catch { /* skip */ } }));
    }
    if (!only) await db.from('tip_log').update({ sent }).eq('day', day).eq('slot', slot);
    return json({ ok: true, slot, day, pick: pick?.id || null, title, body, riders: ids.length, phones: subsN, sent });
  } catch (e) { console.error(e); return json({ error: 'server error' }, 500); }
});
