"""Free instances run migrations on startup. Only use a private Stefab database role."""
import os
import subprocess
import sys

from sqlalchemy.engine import make_url


def main():
    for key in ("SECRET_KEY", "SEED_ADMIN_PASSWORD", "SEED_PRODUCTION_MANAGER_PASSWORD"):
        if len(os.environ.get(key, "")) < 24:
            raise RuntimeError(f"Set a fresh generated value for {key}")
    url = make_url(os.environ["DATABASE_URL"])
    if not (url.host and url.host.endswith(".pooler.supabase.com") and url.port == 5432
            and (url.username or "").startswith("stefab_hosted.") and url.database == "postgres"):
        raise RuntimeError("Use the stefab_hosted Supabase session pooler URL on port 5432")
    os.environ.pop("MIGRATION_DATABASE_URL", None)
    os.environ["CHRONOS_ENABLED"] = "true"
    os.environ["CHRONOS_RUNTIME"] = "onnx"
    os.environ["DATABASE_URL"] = url.update_query_dict({"sslmode": "require"}).render_as_string(hide_password=False)
    from app.database import engine
    from sqlalchemy import text
    with engine.connect() as db:
        if db.scalar(text("select current_schema()")) != "stefab_hosted":
            raise RuntimeError("Private stefab_hosted schema required")
    engine.dispose()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "scripts/seed.py"], check=True)
    for key in ("SEED_ADMIN_PASSWORD", "SEED_PRODUCTION_MANAGER_PASSWORD"):
        del os.environ[key]
    # Verify inference under the actual free instance memory limit. Keep the
    # dashboard available if inference fails, and release test memory on exit.
    try:
        subprocess.run(
            [sys.executable, "-m", "scripts.check_hosted_models"],
            env={**os.environ, "DATABASE_URL": "sqlite://"},
            check=True, timeout=30,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"Chronos runtime check failed: {exc}", flush=True)
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "render_site:app",
                             "--host", "0.0.0.0", "--port", os.getenv("PORT", "10000")])


if __name__ == "__main__":
    main()
