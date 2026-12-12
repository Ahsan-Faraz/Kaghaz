-- Least-privilege roles (STANDARDS.md section 5, DECISIONS.md D-007, D-013).
-- Run once as superuser. psql variables: owner_pw, app_pw, ingest_pw.
-- Also executed by the integration-test fixtures, so keep it idempotent-free and plain.
CREATE EXTENSION IF NOT EXISTS vector;

-- kaghaz_owner : owns the schema, runs migrations. Not superuser; subject to FORCE RLS.
-- kaghaz_app   : API runtime. Not owner, NOBYPASSRLS, so RLS always applies.
-- kaghaz_ingest: writes the shared public law corpus (tenant_id IS NULL).
-- kaghaz_auth  : NOLOGIN. Owns the few SECURITY DEFINER auth lookups that must run
--                before a tenant is known (login by email). Only that role bypasses RLS.
CREATE ROLE kaghaz_owner  LOGIN PASSWORD :'owner_pw'  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE kaghaz_app    LOGIN PASSWORD :'app_pw'    NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE kaghaz_ingest LOGIN PASSWORD :'ingest_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE kaghaz_auth   NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;

-- Owner may hand functions to kaghaz_auth (SET) without inheriting its BYPASSRLS (INHERIT FALSE).
GRANT kaghaz_auth TO kaghaz_owner WITH INHERIT FALSE, SET TRUE;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO kaghaz_owner;
GRANT USAGE ON SCHEMA public TO kaghaz_app, kaghaz_ingest, kaghaz_auth;
-- Required so migrations can transfer function ownership to kaghaz_auth (NOLOGIN: unreachable directly).
GRANT CREATE ON SCHEMA public TO kaghaz_auth;

ALTER ROLE kaghaz_app SET statement_timeout = '30s';
ALTER ROLE kaghaz_app SET idle_in_transaction_session_timeout = '60s';
ALTER ROLE kaghaz_app SET lock_timeout = '5s';
