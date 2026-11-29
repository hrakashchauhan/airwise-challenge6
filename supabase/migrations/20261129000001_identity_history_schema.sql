-- AIRWISE minimal identity and persistent history schema for Supabase project xvwmvolauhtfslylvfmc.
-- Mapped 1:1 to implemented frontend/backend features (5 user-owned tables only).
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
  history_enabled boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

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

-- Enable RLS on every table
alter table public.profiles enable row level security;
alter table public.user_preferences enable row level security;
alter table public.air_check_history enable row level security;
alter table public.plan_history enable row level security;
alter table public.action_history enable row level security;

-- Least-privilege grants
revoke all on public.profiles, public.user_preferences,
  public.air_check_history, public.plan_history, public.action_history
  from anon, authenticated;

grant select, update on public.profiles to authenticated;
grant select, insert, update, delete on public.user_preferences to authenticated;
grant select, insert, delete on public.air_check_history to authenticated;
grant select, insert, delete on public.plan_history to authenticated;
grant select, insert, update, delete on public.action_history to authenticated;

grant all on public.profiles, public.user_preferences,
  public.air_check_history, public.plan_history, public.action_history
  to service_role;

-- Strict auth.uid() ownership policies (prevents cross-user access & forged owner IDs)
drop policy if exists profiles_select_own on public.profiles;
create policy profiles_select_own on public.profiles
  for select to authenticated using (id = (select auth.uid()));

drop policy if exists profiles_update_own on public.profiles;
create policy profiles_update_own on public.profiles
  for update to authenticated using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

drop policy if exists preferences_own on public.user_preferences;
create policy preferences_own on public.user_preferences
  for all to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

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
create policy action_history_own on public.action_history
  for all to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

commit;
