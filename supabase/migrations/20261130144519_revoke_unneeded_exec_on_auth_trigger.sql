-- This helper is invoked only by the auth.users insert trigger. It must not
-- be exposed as an RPC callable by anon or authenticated API clients.
REVOKE EXECUTE ON FUNCTION public.handle_new_auth_user()
  FROM PUBLIC, anon, authenticated;
