"""Store tasks and notes in SQLite, a database contained in a local file.

Read this after tools.py. The tools call these db_* functions; the model
never writes SQL itself. This file outlives /reset, but its data can still
be lost when free cloud hosting replaces the application filesystem.
"""
import sqlite3
from contextlib import closing
from pathlib import Path

# __file__ points to this Python file. Resolve its directory so the database
# location does not depend on which directory you ran the command from.
DB_PATH = Path(__file__).resolve().parent / "agent_data.db"


def get_connection() -> sqlite3.Connection:
    # Open a connection to the database file, creating it if it is absent.
    conn = sqlite3.connect(DB_PATH)
    # Named columns (row["title"]) are easier to follow than tuple positions.
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    # IF NOT EXISTS makes this safe to call before each operation. closing()
    # releases the connection at the end of the block, even if an error occurs.
    with closing(get_connection()) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'default_user',
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'default_user',
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def db_add_task(title: str, user_id: str = "default_user") -> dict:
    """Insert a task and return the new database-assigned ID."""
    init_db()
    with closing(get_connection()) as conn:
        # ? placeholders bind values separately from SQL. Do not build SQL by
        # inserting user-supplied text into the query string.
        cursor = conn.execute(
            "INSERT INTO tasks (user_id, title, done) VALUES (?, ?, 0)",
            (user_id, title),
        )
        conn.commit()
        # Commit saves the insert; lastrowid identifies this particular task.
        task_id = cursor.lastrowid
    return {"id": task_id, "user_id": user_id, "title": title, "done": False}


def db_list_tasks(user_id: str = "default_user") -> list[dict]:
    """Return this user’s tasks, including completed ones, in creation order."""
    init_db()
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT id, user_id, title, done FROM tasks WHERE user_id = ? ORDER BY id ASC",
            (user_id,),
        ).fetchall()
    # SQLite stores done as 0/1; convert it to a Python bool for JSON replies.
    return [
        {
            "id": row["id"],
            "user_id": row["user_id"],
            "title": row["title"],
            "done": bool(row["done"]),
        }
        for row in rows
    ]


def db_complete_task(task_id: int, user_id: str = "default_user") -> dict | None:
    """Find a task for this user, then mark it done; return None if absent."""
    init_db()
    with closing(get_connection()) as conn:
        row = conn.execute(
            "SELECT id, user_id, title, done FROM tasks WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        ).fetchone()
        # Both ID and user_id must match. An ID alone would allow changing
        # another user’s record. This scoping is not a replacement for login.
        if not row:
            return None
        conn.execute(
            "UPDATE tasks SET done = 1 WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        )
        conn.commit()
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "title": row["title"],
        "done": True,
    }


def db_save_note(content: str, user_id: str = "default_user") -> dict:
    """Save a note separately from the short-term conversation transcript."""
    init_db()
    with closing(get_connection()) as conn:
        cursor = conn.execute(
            "INSERT INTO notes (user_id, content) VALUES (?, ?)",
            (user_id, content),
        )
        conn.commit()
        note_id = cursor.lastrowid
    return {"id": note_id, "user_id": user_id, "content": content}


def db_search_notes(query: str = "", user_id: str = "default_user") -> list[dict]:
    """Find notes using SQLite LIKE, or return all this user’s notes if empty."""
    init_db()
    query_clean = (query or "").strip().lower()
    with closing(get_connection()) as conn:
        # lower() ignores capitalization for typical English text. Wrapping
        # the query with % matches it anywhere; SQL LIKE also treats user-typed
        # % and _ as wildcard characters. This is not semantic/vector search.
        if not query_clean:
            rows = conn.execute(
                "SELECT id, user_id, content FROM notes WHERE user_id = ? ORDER BY id ASC",
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, user_id, content FROM notes WHERE user_id = ? AND LOWER(content) LIKE ? ORDER BY id ASC",
                (user_id, f"%{query_clean}%"),
            ).fetchall()
    return [
        {"id": row["id"], "user_id": row["user_id"], "content": row["content"]}
        for row in rows
    ]
