-- Who gets "new rider" alerts, and which sign-ups have already been announced. Server-only: RLS on, no policies.
create table if not exists public.app_admins (user_id uuid primary key references auth.users(id) on delete cascade, created_at timestamptz default now());
create table if not exists public.signup_alerts (user_id uuid primary key references auth.users(id) on delete cascade, method text, created_at timestamptz default now());
alter table public.app_admins enable row level security;
alter table public.signup_alerts enable row level security;
-- admins are added by hand: insert into public.app_admins(user_id) values ('<auth user id>');
