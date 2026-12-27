#!/usr/bin/env python3
"""Copy application and LangGraph chat data from SQLite into the configured PostgreSQL database.

The destination must be selected with DB_BACKEND=postgres and PostgreSQL connection
environment variables. Run only after stopping the local application.
"""
import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SEQUENCE_TABLES = ("users", "fridge_inventory", "shopping_lists", "events", "operation_log")


def _ensure_postgres_schema() -> None:
    from app.core.auth import init_db

    init_db()
    from app.core.analytics import _ensure_tables
    from app.agent.chat_memory import _ensure_table as ensure_summaries
    from app.agent.chat_threads import _ensure_table as ensure_threads
    from app.kitchen.history import _ensure_table as ensure_history

    _ensure_tables()
    ensure_summaries()
    ensure_threads()
    ensure_history()


def _copy_app_tables(source_path: Path) -> dict[str, int]:
    from app.core.auth import _connect, _lock
    from app.recommend.recipes import load_recipes

    source = sqlite3.connect(f"file:{source_path.resolve()}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    copied: dict[str, int] = {}
    try:
        tables = [r[0] for r in source.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ) if r[0] != "recipes"]
        with _lock, _connect() as destination:
            for table in tables:
                source_columns = [r[1] for r in source.execute(f'PRAGMA table_info("{table}")')]
                target_columns = {r[0] for r in destination.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema=current_schema() AND table_name=?", (table,))}
                if not source_columns or not set(source_columns).issubset(target_columns):
                    missing = sorted(set(source_columns) - target_columns)
                    raise RuntimeError(f"Destination schema for {table} is missing columns: {missing}")
                columns = ", ".join(f'"{column}"' for column in source_columns)
                placeholders = ", ".join("?" for _ in source_columns)
                rows = source.execute(f'SELECT {columns} FROM "{table}"').fetchall()
                for row in rows:
                    values = list(row)
                    if "verified" in source_columns:
                        values[source_columns.index("verified")] = bool(
                            values[source_columns.index("verified")])
                    destination.execute(
                        f'INSERT INTO "{table}" ({columns}) VALUES ({placeholders}) ON CONFLICT DO NOTHING',
                        values)
                copied[table] = len(rows)

            for table in SEQUENCE_TABLES:
                if table not in tables:
                    continue
                maximum = destination.execute(f'SELECT MAX(id) FROM "{table}"').fetchone()[0]
                if maximum is not None:
                    destination.execute("SELECT setval(pg_get_serial_sequence(?, 'id'), ?, true)",
                                        (table, maximum))
                else:
                    destination.execute("SELECT setval(pg_get_serial_sequence(?, 'id'), 1, false)", (table,))

        load_recipes()
        return copied
    finally:
        source.close()


def _copy_chat_checkpoints(source_path: Path) -> int:
    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.checkpoint.sqlite import SqliteSaver
    from app.core.auth import _postgres_conninfo

    with tempfile.NamedTemporaryFile(prefix="chat-memory-migration-", suffix=".db") as snapshot:
        with sqlite3.connect(f"file:{source_path.resolve()}?mode=ro", uri=True) as original:
            with sqlite3.connect(snapshot.name) as copy:
                original.backup(copy)
        sqlite_conn = sqlite3.connect(snapshot.name, check_same_thread=False)
        try:
            source = SqliteSaver(sqlite_conn)
            checkpoints = list(source.list(None))
            with PostgresSaver.from_conn_string(_postgres_conninfo()) as destination:
                destination.setup()
                for item in reversed(checkpoints):
                    destination.put(
                        item.config,
                        item.checkpoint,
                        item.metadata,
                        item.checkpoint.get("channel_versions", {}),
                    )
                    pending = {}
                    for task_id, channel, value in item.pending_writes or ():
                        pending.setdefault(task_id, []).append((channel, value))
                    for task_id, writes in pending.items():
                        destination.put_writes(item.config, writes, task_id)
            return len(checkpoints)
        finally:
            sqlite_conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-db", type=Path, default=ROOT / "data" / "app.db")
    parser.add_argument("--chat-db", type=Path, default=ROOT / "data" / "chat_memory.db")
    parser.add_argument("--apply", action="store_true", help="perform the migration; otherwise only verify inputs")
    args = parser.parse_args()
    if not args.app_db.is_file() or not args.chat_db.is_file():
        parser.error("Both SQLite database files must exist.")
    if not args.apply:
        print(f"SQLite inputs found: {args.app_db} and {args.chat_db}")
        print("No data copied. Re-run with --apply after stopping the application and configuring PostgreSQL.")
        return

    _ensure_postgres_schema()
    copied = _copy_app_tables(args.app_db)
    checkpoint_count = _copy_chat_checkpoints(args.chat_db)
    print("Application rows copied:")
    for table, count in sorted(copied.items()):
        print(f"  {table}: {count}")
    print(f"LangGraph checkpoints copied: {checkpoint_count}")


if __name__ == "__main__":
    main()
