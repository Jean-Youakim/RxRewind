"""Run one or more .sql files against MySQL using the credentials in .env.

Usage (from the project folder):
    .venv\\Scripts\\python scripts\\run_sql.py                 # rebuild: 01_schema, 02_views, 04_seed
    .venv\\Scripts\\python scripts\\run_sql.py sql/05_queries.sql --force

sql/03_users.sql (GRANT / REVOKE) is not part of the rebuild: it creates MySQL
users, which needs an admin account, and it only has to be run once.

The password is handed to the mysql client through the MYSQL_PWD variable of the
child process only, so it never appears on the command line or in output.
"""
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILES = [
    "sql/01_schema.sql",
    "sql/02_views.sql",
    "sql/04_seed.sql",
]


def run_file(path, cfg, force=False):
    env = dict(os.environ)
    env["MYSQL_PWD"] = cfg["DB_PASSWORD"]
    cmd = [
        "mysql",
        "--host=" + cfg.get("DB_HOST", "127.0.0.1"),
        "--user=" + cfg["DB_USER"],
        "--default-character-set=utf8mb4",
        "--table",
        "--comments",
    ]
    if force:
        cmd.append("--force")
    with open(ROOT / path, "rb") as f:
        result = subprocess.run(cmd, stdin=f, env=env, capture_output=True)
    out = result.stdout.decode("utf-8", errors="replace")
    err = result.stderr.decode("utf-8", errors="replace")
    return result.returncode, out, err


def main():
    cfg = dotenv_values(ROOT / ".env")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    files = args or DEFAULT_FILES
    ok = True
    for path in files:
        code, out, err = run_file(path, cfg, force)
        print(f"=== {path} (exit {code}) ===")
        if out.strip():
            print(out)
        if err.strip():
            print(err)
        if code != 0:
            ok = False
            if not force:
                break
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
