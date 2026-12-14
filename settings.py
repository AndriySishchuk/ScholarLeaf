import os

DB_CONFIG = {
    "user": os.getenv("PGUSER", "postgres"),
    "password": os.environ["PGPASSWORD"],
    "host": os.getenv("PGHOST", "localhost"),
    "port": int(os.getenv("PGPORT", "5433")),
    "database": os.getenv("PGDATABASE", "postgres"),
}
