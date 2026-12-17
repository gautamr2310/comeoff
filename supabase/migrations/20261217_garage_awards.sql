-- Garage setup: a rider's bike details, and one-time XP awards (first: Garage Ready, +100 XP)

create table if not exists public.garage (
  user_id uuid primary key references auth.users(id) on delete cascade,
  brand text not null check (char_length(brand) between 1 and 30),
  model text not null check (char_length(model) between 1 and 40),
  year int not null check (year between 1950 and 2100),
  reg_state text not null check (reg_state ~ '^[A-Z]{2}$' or reg_state = 'Other'),
  odo_km int not null check (odo_km between 0 and 2000000),
  riding_since int not null check (riding_since between 1950 and 2100),
  updated_at timestamptz not null default now()
);
alter table public.garage enable row level security;
drop policy if exists "own garage" on public.garage;
create policy "own garage" on public.garage for select to authenticated using (user_id = auth.uid());
revoke all on public.garage from anon, authenticated;
grant select on public.garage to authenticated;

create table if not exists public.rider_awards (
  user_id uuid not null references auth.users(id) on delete cascade,
  award_id text not null check (award_id ~ '^[a-z0-9_]{1,30}$'),
  xp int not null default 0 check (xp between 0 and 10000),
  earned_at timestamptz not null default now(),
  primary key (user_id, award_id)
);
alter table public.rider_awards enable row level security;
drop policy if exists "own awards" on public.rider_awards;
create policy "own awards" on public.rider_awards for select to authenticated using (user_id = auth.uid());
revoke all on public.rider_awards from anon, authenticated;
grant select on public.rider_awards to authenticated;

create or replace function public.complete_garage(p_brand text, p_model text, p_year int, p_state text, p_odo int, p_since int)
returns json language plpgsql security definer set search_path = public as $$
declare me uuid := auth.uid(); yr int := extract(year from now() at time zone 'Asia/Kolkata')::int; got int := 0;
  b text := btrim(coalesce(p_brand, '')); m text := btrim(coalesce(p_model, '')); s text := upper(btrim(coalesce(p_state, '')));
begin
  if me is null then raise exception 'Sign in first.' using errcode = '28000'; end if;
  if char_length(b) not between 1 and 30 then raise exception 'Pick your bike brand.' using errcode = '22023'; end if;
  if char_length(m) not between 1 and 40 then raise exception 'Add your bike model.' using errcode = '22023'; end if;
  if p_year is null or p_year < 1950 or p_year > yr + 1 then raise exception 'Check the year.' using errcode = '22023'; end if;
  if s = 'OTHER' then s := 'Other'; end if;
  if not (s = 'Other' or s = any (array['AN','AP','AR','AS','BR','CG','CH','DD','DL','GA','GJ','HP','HR','JH','JK','KA','KL','LA','LD','MH','ML','MN','MP','MZ','NL','OD','PB','PY','RJ','SK','TN','TR','TS','UK','UP','WB'])) then
    raise exception 'Pick the state your bike is registered in.' using errcode = '22023'; end if;
  if p_odo is null or p_odo < 0 or p_odo > 2000000 then raise exception 'Check the odometer reading.' using errcode = '22023'; end if;
  if p_since is null or p_since < 1950 or p_since > yr then raise exception 'Check the year you started riding.' using errcode = '22023'; end if;
  insert into public.garage (user_id, brand, model, year, reg_state, odo_km, riding_since, updated_at)
       values (me, b, m, p_year, s, p_odo, p_since, now())
  on conflict (user_id) do update set brand = excluded.brand, model = excluded.model, year = excluded.year, reg_state = excluded.reg_state,
       odo_km = excluded.odo_km, riding_since = excluded.riding_since, updated_at = now();
  update public.profiles set bike = left(b || ' ' || m, 60), updated_at = now() where id = me and coalesce(btrim(bike), '') = '';
  insert into public.rider_awards (user_id, award_id, xp) values (me, 'garage', 100) on conflict do nothing;
  get diagnostics got = row_count;
  return json_build_object('new_award', got > 0, 'xp', 100);
end $$;
revoke all on function public.complete_garage(text, text, int, text, int, int) from public, anon;
grant execute on function public.complete_garage(text, text, int, text, int, int) to authenticated;

-- Count award XP in the rider's total, and return their awards and garage with their progress
do $$
declare d text;
begin
  d := pg_get_functiondef('public.rider_progress(uuid)'::regprocedure);
  d := replace(d, 'select coalesce(sum(r.xp), 0) into v_xp from public.ride_results r where r.user_id = p_user;',
    'select coalesce(sum(r.xp), 0) + coalesce((select sum(a.xp) from public.rider_awards a where a.user_id = p_user), 0) into v_xp from public.ride_results r where r.user_id = p_user;');
  d := replace(d, '''xp'', v_xp, ''rank'', rk, ''stats'', st,',
    '''xp'', v_xp, ''rank'', rk, ''stats'', st, ''awards'', (select coalesce(json_agg(json_build_object(''id'', a.award_id, ''xp'', a.xp, ''earned_at'', a.earned_at) order by a.earned_at), ''[]''::json) from public.rider_awards a where a.user_id = p_user), ''garage'', (select row_to_json(gq) from (select brand, model, year, reg_state, odo_km, riding_since from public.garage where user_id = p_user) gq),');
  if position('from public.rider_awards a where a.user_id = p_user), 0)' in d) = 0 or position('''garage'', (select row_to_json' in d) = 0 then
    raise exception 'rider_progress patch did not apply';
  end if;
  execute d;
end $$;
