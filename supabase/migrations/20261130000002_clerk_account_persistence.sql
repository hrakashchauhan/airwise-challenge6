-- Keep Clerk text subjects separate from the existing Supabase Auth UUID data.
BEGIN;

ALTER TABLE public.app_profiles
    ADD COLUMN IF NOT EXISTS onboarding_completed boolean NOT NULL DEFAULT false;

-- Copy the column constraints and indexes, but not legacy auth.users foreign keys.
CREATE TABLE public.clerk_user_preferences (LIKE public.user_preferences INCLUDING ALL);
CREATE TABLE public.clerk_air_check_history (LIKE public.air_check_history INCLUDING ALL);
CREATE TABLE public.clerk_plan_history (LIKE public.plan_history INCLUDING ALL);
CREATE TABLE public.clerk_action_history (LIKE public.action_history INCLUDING ALL);
CREATE TABLE public.clerk_ai_usage_daily (LIKE public.ai_usage_daily INCLUDING ALL);

DO $$
DECLARE
    account_table text;
BEGIN
    FOREACH account_table IN ARRAY ARRAY[
        'clerk_user_preferences', 'clerk_air_check_history', 'clerk_plan_history',
        'clerk_action_history', 'clerk_ai_usage_daily'
    ]
    LOOP
        EXECUTE format('ALTER TABLE public.%I ALTER COLUMN user_id TYPE text USING user_id::text', account_table);
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', account_table);
        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC, anon, authenticated', account_table);
        EXECUTE format('GRANT SELECT ON TABLE public.%I TO authenticated', account_table);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO service_role', account_table);
        EXECUTE format(
            'CREATE POLICY own_read ON public.%I FOR SELECT TO authenticated USING (user_id = (select auth.jwt() ->> ''sub''))',
            account_table
        );

        IF account_table <> 'clerk_ai_usage_daily' THEN
            EXECUTE format('GRANT INSERT, UPDATE, DELETE ON TABLE public.%I TO authenticated', account_table);
            EXECUTE format(
                'CREATE POLICY own_insert ON public.%I FOR INSERT TO authenticated WITH CHECK (user_id = (select auth.jwt() ->> ''sub''))',
                account_table
            );
            EXECUTE format(
                'CREATE POLICY own_update ON public.%I FOR UPDATE TO authenticated USING (user_id = (select auth.jwt() ->> ''sub'')) WITH CHECK (user_id = (select auth.jwt() ->> ''sub''))',
                account_table
            );
            EXECUTE format(
                'CREATE POLICY own_delete ON public.%I FOR DELETE TO authenticated USING (user_id = (select auth.jwt() ->> ''sub''))',
                account_table
            );
        END IF;
    END LOOP;
END;
$$;

CREATE TRIGGER trg_clerk_user_preferences_updated_at
BEFORE UPDATE ON public.clerk_user_preferences
FOR EACH ROW EXECUTE FUNCTION public.v7_set_updated_at();

REVOKE ALL ON public.app_profiles, public.saved_places FROM PUBLIC, anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.app_profiles, public.saved_places TO authenticated, service_role;
REVOKE ALL ON public.auth_identity_map, public.webhook_events FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.auth_identity_map, public.webhook_events TO service_role;

CREATE FUNCTION public.consume_clerk_ai_daily_quota(p_daily_limit integer)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    owner_id text := auth.jwt() ->> 'sub';
    today date := (now() at time zone 'utc')::date;
    reset_at timestamptz := ((today + 1)::timestamp at time zone 'utc');
    used_count integer := 0;
    allowed boolean := false;
BEGIN
    IF owner_id IS NULL OR left(owner_id, 5) <> 'user_' THEN
        RAISE EXCEPTION 'Clerk authentication required' USING errcode = '42501';
    END IF;

    IF p_daily_limit > 0 THEN
        INSERT INTO public.clerk_ai_usage_daily (user_id, usage_date, request_count)
        VALUES (owner_id, today, 0)
        ON CONFLICT (user_id, usage_date) DO NOTHING;

        UPDATE public.clerk_ai_usage_daily
        SET request_count = request_count + 1, updated_at = now()
        WHERE user_id = owner_id AND usage_date = today AND request_count < p_daily_limit
        RETURNING request_count INTO used_count;
        allowed := FOUND;

        IF NOT allowed THEN
            SELECT request_count INTO used_count
            FROM public.clerk_ai_usage_daily WHERE user_id = owner_id AND usage_date = today;
        END IF;
    END IF;

    RETURN jsonb_build_object(
        'allowed', allowed,
        'used_count', coalesce(used_count, 0),
        'daily_limit', coalesce(p_daily_limit, 0),
        'reset_at', reset_at
    );
END;
$$;

REVOKE ALL ON FUNCTION public.consume_clerk_ai_daily_quota(integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.consume_clerk_ai_daily_quota(integer) TO authenticated, service_role;

NOTIFY pgrst, 'reload schema';
COMMIT;
