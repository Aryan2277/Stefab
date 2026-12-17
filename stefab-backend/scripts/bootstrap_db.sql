-- ============================================================================
-- Stefab Smart Planning - PostgreSQL role/database bootstrap
-- ============================================================================
-- Run once as a PostgreSQL superuser (usually "postgres"):
--
--   psql -U postgres -v owner_password='...' -v app_password='...' \
--        -v db_name='stefab_planning' -f scripts/bootstrap_db.sql
--
-- Roles created:
--   stefab_owner : database owner, used ONLY by Alembic migrations
--   stefab_app   : least-privilege runtime role used by the API
--
-- The application role can read/write data but cannot create or alter tables.
-- ============================================================================

\set ON_ERROR_STOP on

\if :{?owner_password}
\else
  \echo 'ERROR: pass -v owner_password=...'
  \quit 1
\endif

\if :{?app_password}
\else
  \echo 'ERROR: pass -v app_password=...'
  \quit 1
\endif

\if :{?db_name}
\else
  \set db_name stefab_planning
\endif

\if :{?owner_role}
\else
  \set owner_role stefab_owner
\endif

\if :{?app_role}
\else
  \set app_role stefab_app
\endif

-- 1. Roles -------------------------------------------------------------------
SELECT format('CREATE ROLE %I LOGIN', :'owner_role')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner_role')
\gexec

SELECT format('CREATE ROLE %I LOGIN', :'app_role')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_role')
\gexec

ALTER ROLE :"owner_role"
    WITH LOGIN PASSWORD :'owner_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE;

ALTER ROLE :"app_role"
    WITH LOGIN PASSWORD :'app_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;

-- 2. Database (owned by the migration role) ----------------------------------
SELECT format('CREATE DATABASE %I OWNER %I', :'db_name', :'owner_role')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db_name')
\gexec

SELECT format('ALTER DATABASE %I OWNER TO %I', :'db_name', :'owner_role')
\gexec

SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db_name', :'app_role')
\gexec

-- 3. Schema privileges inside the new database -------------------------------
\connect :db_name

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO :"owner_role";
GRANT USAGE ON SCHEMA public TO :"app_role";

-- Runtime role: DML only, no DDL.
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO :"app_role";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO :"app_role";

-- Future tables/sequences created by the owner inherit the same grants.
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_role" IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO :"app_role";
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_role" IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO :"app_role";

\echo 'Bootstrap complete.'
\echo 'Runtime DATABASE_URL should use stefab_app; MIGRATION_DATABASE_URL should use stefab_owner.'
