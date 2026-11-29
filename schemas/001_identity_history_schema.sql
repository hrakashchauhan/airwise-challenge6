-- AIRWISE identity and user-history schema for Supabase Postgres.
-- Apply through the single migration tool selected by the repository.
-- Test against a disposable Supabase project before hosted rollout.
-- No secret values are stored in this migration.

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

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text null check (display_name is null or char_length(display_name) <= 80),
  locale text not null default 'en' check (locale in ('en', 'hi')),
  onboarding_completed boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.user_preferences (
  user_id uuid primary key references auth.users(id) on delete cascade,
  persona text not null default 'other'
    check (persona in ('home', 'commuter', 'outdoor_worker', 'student', 'caregiver', 'other')),
  schedule_context text null check (schedule_context is null or char_length(schedule_context) <= 80),
  budget_preference text not null default 'not_set'
    check (budget_preference in ('free_only', 'low_cost', 'flexible', 'not_set')),
  accessibility_preferences jsonb not null default '{}'::jsonb
    check (jsonb_typeof(accessibility_preferences) = 'object'),
  history_enabled boolean not null default false,
  chat_history_enabled boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.saved_locations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  label text not null check (char_length(label) between 1 and 80),
  country_code char(2) not null default 'IN',
  region_name text null check (region_name is null or char_length(region_name) <= 100),
  city_name text not null check (char_length(city_name) between 1 and 100),
  locality_name text null check (locality_name is null or char_length(locality_name) <= 100),
  provider_place_id text null check (provider_place_id is null or char_length(provider_place_id) <= 160),
  latitude_rounded numeric(4,1) null check (latitude_rounded between -90 and 90),
  longitude_rounded numeric(4,1) null check (longitude_rounded between -180 and 180),
  is_default boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, label)
);

create unique index if not exists saved_locations_one_default_per_user
  on public.saved_locations(user_id) where is_default = true;
create index if not exists saved_locations_user_created_idx
  on public.saved_locations(user_id, created_at desc);

-- Append-only purpose-specific consent events. A revocation is a new row;
-- do not overwrite the historical grant event.
create table if not exists public.consent_records (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  purpose_code text not null
    check (purpose_code in ('privacy_notice', 'profile_personalization', 'location', 'history_storage', 'chat_history', 'research_contact')),
  decision text not null check (decision in ('granted', 'revoked')),
  policy_version text not null check (char_length(policy_version) between 1 and 40),
  recorded_at timestamptz not null default now(),
  source text not null default 'app_ui' check (source in ('app_ui', 'account_settings', 'support_workflow'))
);
create index if not exists consent_records_user_time_idx
  on public.consent_records(user_id, recorded_at desc);

create table if not exists public.air_check_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  saved_location_id uuid null, -- API validates this belongs to the same user; no cross-tenant FK side effects.
  location_snapshot jsonb not null check (jsonb_typeof(location_snapshot) = 'object'),
  data_snapshot jsonb not null check (jsonb_typeof(data_snapshot) = 'object'),
  snapshot_schema_version text not null default '1',
  saved_at timestamptz not null default now()
);
create index if not exists air_check_history_user_saved_idx
  on public.air_check_history(user_id, saved_at desc);

-- User-saved, immutable daily-plan snapshots. A saved plan records what the app
-- actually displayed at that time; it is not recalculated when current data changes.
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
  on public.action_history(user_id, created_at desc);

create table if not exists public.user_feedback (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  target_type text not null check (target_type in ('recommendation', 'data_quality', 'assistant', 'general')),
  target_id text null check (target_id is null or char_length(target_id) <= 120),
  rating text not null check (rating in ('helpful', 'not_helpful', 'feasible', 'not_feasible')),
  reason_code text null check (reason_code is null or reason_code in ('time', 'cost', 'access', 'work_constraint', 'not_relevant', 'data_issue', 'other')),
  created_at timestamptz not null default now()
);
create index if not exists user_feedback_user_created_idx
  on public.user_feedback(user_id, created_at desc);

-- P1 only: these tables must remain unused while chat-history saving is disabled.
-- If enabled, provide explicit opt-in, 30-day scheduled deletion, export and per-item delete.
create table if not exists public.chat_conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text null check (title is null or char_length(title) <= 120),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists chat_conversations_user_updated_idx
  on public.chat_conversations(user_id, updated_at desc);

create table if not exists public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.chat_conversations(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null check (char_length(content) <= 12000),
  created_at timestamptz not null default now()
);
create index if not exists chat_messages_conversation_created_idx
  on public.chat_messages(conversation_id, created_at asc);
create index if not exists chat_messages_user_created_idx
  on public.chat_messages(user_id, created_at desc);

-- System/security events are not user history. No browser role receives access.
create table if not exists public.security_audit_events (
  id uuid primary key default gen_random_uuid(),
  actor_user_id uuid null references auth.users(id) on delete set null,
  event_name text not null check (char_length(event_name) <= 80),
  request_id text null check (request_id is null or char_length(request_id) <= 80),
  outcome text not null check (outcome in ('success', 'failure', 'denied')),
  safe_metadata jsonb not null default '{}'::jsonb
    check (jsonb_typeof(safe_metadata) = 'object'),
  created_at timestamptz not null default now()
);
create index if not exists security_audit_events_created_idx
  on public.security_audit_events(created_at desc);

create table if not exists public.source_ingestion_events (
  id uuid primary key default gen_random_uuid(),
  source_id text not null check (char_length(source_id) <= 100),
  adapter_version text null check (adapter_version is null or char_length(adapter_version) <= 40),
  event_name text not null check (char_length(event_name) <= 80),
  record_count integer not null default 0 check (record_count >= 0),
  safe_error_code text null check (safe_error_code is null or char_length(safe_error_code) <= 100),
  created_at timestamptz not null default now()
);
create index if not exists source_ingestion_events_source_created_idx
  on public.source_ingestion_events(source_id, created_at desc);

-- Admin assignments are created/managed only by a trusted operator/server.
-- Never allow a browser user to insert or update their own role.
create table if not exists public.app_admins (
  user_id uuid primary key references auth.users(id) on delete cascade,
  role text not null check (role in ('source_reviewer', 'content_reviewer', 'operator', 'owner')),
  granted_at timestamptz not null default now(),
  granted_by uuid null
);

-- Profile bootstrap: Auth owns credentials; this creates only the AIRWISE profile shell.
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

create trigger profiles_set_updated_at
  before update on public.profiles
  for each row execute procedure public.set_updated_at();
create trigger preferences_set_updated_at
  before update on public.user_preferences
  for each row execute procedure public.set_updated_at();
create trigger saved_locations_set_updated_at
  before update on public.saved_locations
  for each row execute procedure public.set_updated_at();
create trigger chat_conversations_set_updated_at
  before update on public.chat_conversations
  for each row execute procedure public.set_updated_at();

-- Enable RLS on every table exposed in the public schema.
alter table public.profiles enable row level security;
alter table public.user_preferences enable row level security;
alter table public.saved_locations enable row level security;
alter table public.consent_records enable row level security;
alter table public.air_check_history enable row level security;
alter table public.plan_history enable row level security;
alter table public.action_history enable row level security;
alter table public.user_feedback enable row level security;
alter table public.chat_conversations enable row level security;
alter table public.chat_messages enable row level security;
alter table public.security_audit_events enable row level security;
alter table public.source_ingestion_events enable row level security;
alter table public.app_admins enable row level security;

-- Remove default browser access, then grant only the operations covered by RLS.
revoke all on public.profiles, public.user_preferences, public.saved_locations,
  public.consent_records, public.air_check_history, public.plan_history, public.action_history,
  public.user_feedback, public.chat_conversations, public.chat_messages,
  public.security_audit_events, public.source_ingestion_events, public.app_admins
  from anon, authenticated;

grant select, update on public.profiles to authenticated;
grant select, insert, update, delete on public.user_preferences to authenticated;
grant select, insert, update, delete on public.saved_locations to authenticated;
grant select, insert on public.consent_records to authenticated;
grant select, insert, delete on public.air_check_history to authenticated;
grant select, insert, delete on public.plan_history to authenticated;
grant select, insert, update, delete on public.action_history to authenticated;
grant select, insert, delete on public.user_feedback to authenticated;
grant select, insert, update, delete on public.chat_conversations to authenticated;
grant select, insert, delete on public.chat_messages to authenticated;
-- Intentionally no grants to anon/authenticated for security, source-ingestion or admin tables.
grant all on public.profiles, public.user_preferences, public.saved_locations,
  public.consent_records, public.air_check_history, public.plan_history,
  public.action_history, public.user_feedback, public.chat_conversations,
  public.chat_messages, public.security_audit_events, public.source_ingestion_events,
  public.app_admins to service_role;

-- Profiles: only the matching Auth subject can read or update.
create policy profiles_select_own on public.profiles
  for select to authenticated using (id = (select auth.uid()));
create policy profiles_update_own on public.profiles
  for update to authenticated using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

create policy preferences_own on public.user_preferences
  for all to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

create policy saved_locations_own on public.saved_locations
  for all to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

create policy consent_select_own on public.consent_records
  for select to authenticated using (user_id = (select auth.uid()));
create policy consent_insert_own on public.consent_records
  for insert to authenticated with check (user_id = (select auth.uid()));

create policy air_check_select_own on public.air_check_history
  for select to authenticated using (user_id = (select auth.uid()));
create policy air_check_insert_own on public.air_check_history
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy air_check_delete_own on public.air_check_history
  for delete to authenticated using (user_id = (select auth.uid()));

create policy plan_history_select_own on public.plan_history
  for select to authenticated using (user_id = (select auth.uid()));
create policy plan_history_insert_own on public.plan_history
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy plan_history_delete_own on public.plan_history
  for delete to authenticated using (user_id = (select auth.uid()));

create policy action_history_own on public.action_history
  for all to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

create policy user_feedback_own on public.user_feedback
  for all to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- Chat-history writes require the separate, current chat-history consent. Reads
-- and deletes remain available to the owner so consent withdrawal can be followed
-- by review/export/clear of previously saved conversations.
create policy chat_conversations_select_own on public.chat_conversations
  for select to authenticated using (user_id = (select auth.uid()));
create policy chat_conversations_insert_consented on public.chat_conversations
  for insert to authenticated with check (
    user_id = (select auth.uid())
    and exists (
      select 1 from public.user_preferences p
      where p.user_id = (select auth.uid()) and p.chat_history_enabled = true
    )
    and exists (
      select 1 from public.consent_records c
      where c.user_id = (select auth.uid())
        and c.purpose_code = 'chat_history' and c.decision = 'granted'
        and not exists (
          select 1 from public.consent_records newer
          where newer.user_id = c.user_id and newer.purpose_code = c.purpose_code
            and newer.recorded_at > c.recorded_at
        )
    )
  );
create policy chat_conversations_update_own on public.chat_conversations
  for update to authenticated using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));
create policy chat_conversations_delete_own on public.chat_conversations
  for delete to authenticated using (user_id = (select auth.uid()));

create policy chat_messages_select_own on public.chat_messages
  for select to authenticated using (
    user_id = (select auth.uid())
    and exists (
      select 1 from public.chat_conversations c
      where c.id = conversation_id and c.user_id = (select auth.uid())
    )
  );
create policy chat_messages_insert_consented on public.chat_messages
  for insert to authenticated with check (
    user_id = (select auth.uid())
    and exists (
      select 1 from public.chat_conversations c
      where c.id = conversation_id and c.user_id = (select auth.uid())
    )
    and exists (
      select 1 from public.user_preferences p
      where p.user_id = (select auth.uid()) and p.chat_history_enabled = true
    )
    and exists (
      select 1 from public.consent_records c
      where c.user_id = (select auth.uid())
        and c.purpose_code = 'chat_history' and c.decision = 'granted'
        and not exists (
          select 1 from public.consent_records newer
          where newer.user_id = c.user_id and newer.purpose_code = c.purpose_code
            and newer.recorded_at > c.recorded_at
        )
    )
  );
create policy chat_messages_delete_own on public.chat_messages
  for delete to authenticated using (
    user_id = (select auth.uid())
    and exists (
      select 1 from public.chat_conversations c
      where c.id = conversation_id and c.user_id = (select auth.uid())
    )
  );

commit;
