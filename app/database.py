import os

import psycopg
from psycopg.rows import dict_row

# Read the connection string from the environment so no password lives in the code.
# The fallback matches the demo database started by docker-compose on this machine.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wiremit_user:wiremit_password@localhost:5432/wiremit_db",
)


def get_connection():
    """Open a new connection. Use it in a 'with' block: it commits on success,
    rolls back on error, and always closes."""
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=3)
