"""Small, fixed-schema repository. Credentials stay in the process environment."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3


class StorageError(RuntimeError):
    pass


class Storage:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        metadata = json.loads((self.folder / "storage.json").read_text(encoding="utf-8"))
        self.backend = metadata["backend"]
        self.schema = metadata.get("schema")
        if self.backend not in ("sqlite", "postgres"):
            raise StorageError("Unsupported storage backend")
        if self.backend == "postgres" and not re.fullmatch(r"run_[0-9a-f]{32}", self.schema or ""):
            raise StorageError("Invalid isolated schema")

    @classmethod
    def initialize(cls, folder: Path, run_id: str):
        if not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise StorageError("Invalid run identifier")
        postgres = bool(os.environ.get("GBW_POSTGRES_DSN"))
        metadata = {"backend": "postgres" if postgres else "sqlite"}
        if postgres:
            metadata["schema"] = "run_" + run_id
        (folder / "storage.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        storage = cls(folder)
        with storage.connection() as db:
            if postgres:
                # Identifier is generated from a validated UUID, never model input.
                db.execute(f'CREATE SCHEMA "{storage.schema}"')
                db.execute(f'SET search_path TO "{storage.schema}"')
                db.execute("CREATE TABLE orders (storage_id BIGSERIAL PRIMARY KEY, "
                           "order_id TEXT NOT NULL, business_date TEXT NOT NULL, amount_cents BIGINT NOT NULL)")
            else:
                db.execute("CREATE TABLE orders (storage_id INTEGER PRIMARY KEY AUTOINCREMENT, "
                           "order_id TEXT NOT NULL, business_date TEXT NOT NULL, amount_cents INTEGER NOT NULL)")
            db.execute("CREATE INDEX orders_partition ON orders(business_date)")
        return storage

    @contextmanager
    def connection(self):
        if self.backend == "sqlite":
            db = sqlite3.connect(self.folder / "orders.sqlite3", timeout=15)
        else:
            dsn = os.environ.get("GBW_POSTGRES_DSN")
            if not dsn:
                raise StorageError("GBW_POSTGRES_DSN is required for this PostgreSQL run")
            try:
                import psycopg
            except ImportError:
                raise StorageError("PostgreSQL mode requires psycopg[binary]") from None
            try:
                db = psycopg.connect(dsn, connect_timeout=10)
                db.execute(f'SET search_path TO "{self.schema}"')
            except Exception:
                raise StorageError("Unable to connect to the configured PostgreSQL sandbox") from None
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def rows(self, include_storage_id=False):
        fields = "storage_id, order_id, business_date, amount_cents" if include_storage_id else "order_id, business_date, amount_cents"
        with self.connection() as db:
            result = db.execute("SELECT " + fields + " FROM orders ORDER BY storage_id").fetchall()
        return [tuple(row) for row in result]

    def write(self, rows, target_date: str, strategy: str):
        if strategy not in ("append", "replace_partition"):
            raise StorageError("Unsupported load strategy")
        placeholder = "?" if self.backend == "sqlite" else "%s"
        with self.connection() as db:
            if strategy == "replace_partition":
                db.execute("DELETE FROM orders WHERE business_date = " + placeholder, (target_date,))
            with db.cursor() if self.backend == "postgres" else _sqlite_cursor(db) as cursor:
                cursor.executemany("INSERT INTO orders(order_id, business_date, amount_cents) VALUES ("
                                   + ", ".join([placeholder] * 3) + ")", rows)

    def fingerprint(self):
        with self.connection() as db:
            if self.backend == "sqlite":
                definitions = db.execute("SELECT name, type, sql FROM sqlite_master ORDER BY name").fetchall()
            else:
                definitions = db.execute("SELECT table_name, column_name, data_type, is_nullable "
                                         "FROM information_schema.columns WHERE table_schema = %s "
                                         "ORDER BY table_name, ordinal_position", (self.schema,)).fetchall()
        payload = {"definitions": definitions, "rows": self.rows(include_storage_id=True)}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def identity_digest(self):
        """Bind approvals to the chosen backend/connection without storing its credentials."""
        if self.backend == "postgres":
            identity = {"backend": self.backend, "schema": self.schema, "dsn": os.environ.get("GBW_POSTGRES_DSN", "")}
        else:
            identity = {"backend": self.backend, "database": str((self.folder / "orders.sqlite3").resolve())}
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


@contextmanager
def _sqlite_cursor(db):
    cursor = db.cursor()
    try:
        yield cursor
    finally:
        cursor.close()
