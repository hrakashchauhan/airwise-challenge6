-- AIRWISE identity, persistent history, and atomic AI quota schema for Supabase project xvwmvolauhtfslylvfmc.
-- Mapped 1:1 to implemented backend/frontend features (6 user-owned tables only).
-- Unimplemented speculative tables (saved_locations, consent_records, user_feedback, chat_conversations,
-- chat_messages, security_audit_events, source_ingestion_events, app_admins) are intentionally omitted
-- until their product flows are built.
-- Review and approve before applying to production Postgres.

begin;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create or replace function public.set_status_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.status_updated_at = now();
  return new;
end;
$$;

-- 1. Minimal profile linked 1:1 to auth.users
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text null check (display_name is null or char_length(display_name) <= 80),
  locale text not null default 'en' check (locale in ('en', 'hi')),
  onboarding_completed boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 2. User preferences & routine context
create table if not exists public.user_preferences (
  user_id uuid primary key references auth.users(id) on delete cascade,
  persona text not null default 'other'
    check (persona in ('home', 'commuter', 'outdoor_worker', 'student', 'caregiver', 'other', 'resident', 'student_commuter', 'household_cook', 'older_adult')),
  schedule_context text null check (schedule_context is null or char_length(schedule_context) <= 80),
  budget_preference text not null default 'not_set'
    check (budget_preference in ('free_only', 'low_cost', 'flexible', 'not_set', 'no_cost')),
  routine jsonb not null default '[]'::jsonb check (jsonb_typeof(routine) = 'array'),
  goals jsonb not null default '[]'::jsonb check (jsonb_typeof(goals) = 'array'),
  history_enabled boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Additive columns in case user_preferences already existed without routine/goals
alter table public.user_preferences
  add column if not exists routine jsonb not null default '[]'::jsonb;
alter table public.user_preferences
  add column if not exists goals jsonb not null default '[]'::jsonb;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'user_preferences_routine_is_array'
      and conrelid = 'public.user_preferences'::regclass
  ) then
    alter table public.user_preferences
      add constraint user_preferences_routine_is_array check (jsonb_typeof(routine) = 'array');
  end if;

  if not exists (
    select 1 from pg_constraint
    where conname = 'user_preferences_goals_is_array'
      and conrelid = 'public.user_preferences'::regclass
  ) then
    alter table public.user_preferences
      add constraint user_preferences_goals_is_array check (jsonb_typeof(goals) = 'array');
  end if;
end;
$$;

-- 3. Immutable user-saved air-quality check snapshots
create table if not exists public.air_check_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  location_snapshot jsonb not null check (jsonb_typeof(location_snapshot) = 'object'),
  data_snapshot jsonb not null check (jsonb_typeof(data_snapshot) = 'object'),
  snapshot_schema_version text not null default '1',
  saved_at timestamptz not null default now()
);
create index if not exists air_check_history_user_saved_idx
  on public.air_check_history(user_id, saved_at desc);

-- 4. Immutable user-saved daily-plan snapshots
create table if not exists public.plan_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  location_snapshot jsonb not null check (jsonb_typeof(location_snapshot) = 'object'),
  plan_snapshot jsonb not null check (jsonb_typeof(plan_snapshot) = 'object'),
  snapshot_schema_version text not null default '1',
  saved_at timestamptz not null default now()
);
create index if not exists plan_history_user_saved_idx
  on public.plan_history(user_id, saved_at desc);

-- 5. Action checklist completion history
create table if not exists public.action_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  action_id text not null check (char_length(action_id) between 1 and 120),
  rule_id text not null check (char_length(rule_id) between 1 and 120),
  rule_version text not null check (char_length(rule_version) between 1 and 40),
  title_snapshot text not null check (char_length(title_snapshot) between 1 and 180),
  status text not null default 'saved'
    check (status in ('saved', 'started', 'completed', 'not_feasible', 'dismissed')),
  reason_code text null
    check (reason_code is null or reason_code in ('time', 'cost', 'access', 'work_constraint', 'not_relevant', 'other')),
  created_at timestamptz not null default now(),
  status_updated_at timestamptz not null default now()
);
create index if not exists action_history_user_created_idx
  on public.action_history(user_id, status_updated_at desc);

-- 6. Atomic per-user daily AI quota ledger (server-managed via consume_ai_daily_quota RPC)
create table if not exists public.ai_usage_daily (
  user_id uuid not null references auth.users(id) on delete cascade,
  usage_date date not null default ((now() at time zone 'utc')::date),
  request_count integer not null default 0 check (request_count >= 0),
  updated_at timestamptz not null default now(),
  primary key (user_id, usage_date)
);

-- Profile bootstrap trigger on auth.users insert
create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id) values (new.id) on conflict (id) do nothing;
  insert into public.user_preferences (user_id) values (new.id) on conflict (user_id) do nothing;
  return new;
end;
$$;

-- Atomic per-user daily AI quota check-and-increment RPC (race-safe across instances)
create or replace function public.consume_ai_daily_quota(p_daily_limit integer)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := auth.uid();
  v_today date := (now() at time zone 'utc')::date;
  v_reset_at timestamptz := (((now() at time zone 'utc')::date + 1)::timestamp at time zone 'utc');
  v_used integer := 0;
begin
  if v_uid is null then
    raise exception 'Authentication required' using errcode = '42501';
  end if;

  if p_daily_limit is null or p_daily_limit < 1 then
    return jsonb_build_object(
      'allowed', false,
      'used_count', 0,
      'daily_limit', coalesce(p_daily_limit, 0),
      'reset_at', v_reset_at
    );
  end if;

  insert into public.ai_usage_daily (user_id, usage_date, request_count)
  values (v_uid, v_today, 0)
  on conflict (user_id, usage_date) do nothing;

  update public.ai_usage_daily
  set request_count = request_count + 1,
      updated_at = now()
  where user_id = v_uid
    and usage_date = v_today
    and request_count < p_daily_limit
  returning request_count into v_used;

  if found then
    return jsonb_build_object(
      'allowed', true,
      'used_count', v_used,
      'daily_limit', p_daily_limit,
      'reset_at', v_reset_at
    );
  end if;

  select request_count into v_used
  from public.ai_usage_daily
  where user_id = v_uid
    and usage_date = v_today;

  return jsonb_build_object(
    'allowed', false,
    'used_count', coalesce(v_used, p_daily_limit),
    'daily_limit', p_daily_limit,
    'reset_at', v_reset_at
  );
end;
$$;

revoke all on function public.consume_ai_daily_quota(integer) from public, anon;
grant execute on function public.consume_ai_daily_quota(integer) to authenticated, service_role;

drop trigger if exists on_auth_user_created_airwise on auth.users;
create trigger on_auth_user_created_airwise
  after insert on auth.users
  for each row execute procedure public.handle_new_auth_user();

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
  before update on public.profiles
  for each row execute procedure public.set_updated_at();

drop trigger if exists preferences_set_updated_at on public.user_preferences;
create trigger preferences_set_updated_at
  before update on public.user_preferences
  for each row execute procedure public.set_updated_at();

drop trigger if exists action_history_set_status_updated_at on public.action_history;
create trigger action_history_set_status_updated_at
  before update on public.action_history
  for each row execute procedure public.set_status_updated_at();

drop trigger if exists ai_usage_daily_set_updated_at on public.ai_usage_daily;
create trigger ai_usage_daily_set_updated_at
  before update on public.ai_usage_daily
  for each row execute procedure public.set_updated_at();

-- Enable RLS on every table
alter table public.profiles enable row level security;
alter table public.user_preferences enable row level security;
alter table public.air_check_history enable row level security;
alter table public.plan_history enable row level security;
alter table public.action_history enable row level security;
alter table public.ai_usage_daily enable row level security;

-- Least-privilege grants
revoke all on public.profiles, public.user_preferences,
  public.air_check_history, public.plan_history, public.action_history,
  public.ai_usage_daily
  from anon, authenticated;

grant select, insert, update on public.profiles to authenticated;
grant select, insert, update, delete on public.user_preferences to authenticated;
grant select, insert, delete on public.air_check_history to authenticated;
grant select, insert, delete on public.plan_history to authenticated;
grant select, insert, update, delete on public.action_history to authenticated;
grant select on public.ai_usage_daily to authenticated;

grant all on public.profiles, public.user_preferences,
  public.air_check_history, public.plan_history, public.action_history,
  public.ai_usage_daily
  to service_role;

-- Strict auth.uid() ownership policies (separate per operation; prevents cross-user access & forged owner IDs)
drop policy if exists profiles_select_own on public.profiles;
create policy profiles_select_own on public.profiles
  for select to authenticated using (id = (select auth.uid()));

drop policy if exists profiles_insert_own on public.profiles;
create policy profiles_insert_own on public.profiles
  for insert to authenticated with check (id = (select auth.uid()));

drop policy if exists profiles_update_own on public.profiles;
create policy profiles_update_own on public.profiles
  for update to authenticated using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

drop policy if exists preferences_own on public.user_preferences;
drop policy if exists preferences_select_own on public.user_preferences;
create policy preferences_select_own on public.user_preferences
  for select to authenticated using (user_id = (select auth.uid()));

drop policy if exists preferences_insert_own on public.user_preferences;
create policy preferences_insert_own on public.user_preferences
  for insert to authenticated with check (user_id = (select auth.uid()));

drop policy if exists preferences_update_own on public.user_preferences;
create policy preferences_update_own on public.user_preferences
  for update to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

drop policy if exists preferences_delete_own on public.user_preferences;
create policy preferences_delete_own on public.user_preferences
  for delete to authenticated using (user_id = (select auth.uid()));

drop policy if exists air_check_select_own on public.air_check_history;
create policy air_check_select_own on public.air_check_history
  for select to authenticated using (user_id = (select auth.uid()));

drop policy if exists air_check_insert_own on public.air_check_history;
create policy air_check_insert_own on public.air_check_history
  for insert to authenticated with check (user_id = (select auth.uid()));

drop policy if exists air_check_delete_own on public.air_check_history;
create policy air_check_delete_own on public.air_check_history
  for delete to authenticated using (user_id = (select auth.uid()));

drop policy if exists plan_history_select_own on public.plan_history;
create policy plan_history_select_own on public.plan_history
  for select to authenticated using (user_id = (select auth.uid()));

drop policy if exists plan_history_insert_own on public.plan_history;
create policy plan_history_insert_own on public.plan_history
  for insert to authenticated with check (user_id = (select auth.uid()));

drop policy if exists plan_history_delete_own on public.plan_history;
create policy plan_history_delete_own on public.plan_history
  for delete to authenticated using (user_id = (select auth.uid()));

drop policy if exists action_history_own on public.action_history;
drop policy if exists action_history_select_own on public.action_history;
create policy action_history_select_own on public.action_history
  for select to authenticated using (user_id = (select auth.uid()));

drop policy if exists action_history_insert_own on public.action_history;
create policy action_history_insert_own on public.action_history
  for insert to authenticated with check (user_id = (select auth.uid()));

drop policy if exists action_history_update_own on public.action_history;
create policy action_history_update_own on public.action_history
  for update to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

drop policy if exists action_history_delete_own on public.action_history;
create policy action_history_delete_own on public.action_history
  for delete to authenticated using (user_id = (select auth.uid()));

drop policy if exists ai_usage_daily_select_own on public.ai_usage_daily;
create policy ai_usage_daily_select_own on public.ai_usage_daily
  for select to authenticated using (user_id = (select auth.uid()));

commit;
