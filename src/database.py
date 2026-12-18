import os
import sys
import json
import sqlite3
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

def get_resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)

def get_app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

env_path = get_resource_path(".env")
if os.path.exists(env_path):
    load_dotenv(env_path)
else:
    load_dotenv()

class Database:
    def __init__(self):
        self.database_url = os.getenv("DATABASE_URL")
        self.host = os.getenv("DB_HOST", "localhost")
        self.port = os.getenv("DB_PORT", "5432")
        self.dbname = os.getenv("DB_NAME", "dnd_game")
        self.user = os.getenv("DB_USER", "postgres")
        self.password = os.getenv("DB_PASSWORD", "TiredDuck")
        self.use_sqlite = False
        self.sqlite_path = os.path.join(get_app_dir(), "dnd_game_local.db")

    def _pg_connect(self):
        if self.database_url:
            return psycopg2.connect(self.database_url, connect_timeout=3)
        return psycopg2.connect(
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            user=self.user,
            password=self.password,
            connect_timeout=3
        )

    def _sqlite_connect(self):
        conn = sqlite3.connect(self.sqlite_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        """Пытается подключиться к PostgreSQL; если недоступен — переключается на локальный SQLite."""
        try:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS game_saves (
                            id SERIAL PRIMARY KEY,
                            character_id VARCHAR(50) NOT NULL,
                            character_name VARCHAR(100) NOT NULL,
                            weapon_name VARCHAR(100) NOT NULL,
                            current_node VARCHAR(50) NOT NULL,
                            step_number INT NOT NULL DEFAULT 1,
                            hp INT NOT NULL,
                            max_hp INT NOT NULL,
                            mp INT NOT NULL,
                            luck INT NOT NULL,
                            potions_count INT NOT NULL DEFAULT 0,
                            inventory_items JSONB NOT NULL DEFAULT '[]'::jsonb,
                            choices_history JSONB NOT NULL DEFAULT '[]'::jsonb,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS achievements (
                            code VARCHAR(60) PRIMARY KEY,
                            title VARCHAR(120) NOT NULL,
                            description TEXT NOT NULL,
                            unlocked_at TIMESTAMP NULL
                        );
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS game_history (
                            id SERIAL PRIMARY KEY,
                            character_name VARCHAR(100) NOT NULL,
                            ending_title VARCHAR(150) NOT NULL,
                            max_clicks_record INT NOT NULL DEFAULT 0,
                            finished_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                    """)
                conn.commit()
            self.use_sqlite = False
        except Exception:
            # Фолбэк на встроенную локальную БД SQLite, чтобы .exe работал без интернета и сервера
            self.use_sqlite = True
            with self._sqlite_connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS game_saves (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        character_id TEXT NOT NULL,
                        character_name TEXT NOT NULL,
                        weapon_name TEXT NOT NULL,
                        current_node TEXT NOT NULL,
                        step_number INTEGER NOT NULL DEFAULT 1,
                        hp INTEGER NOT NULL,
                        max_hp INTEGER NOT NULL,
                        mp INTEGER NOT NULL,
                        luck INTEGER NOT NULL,
                        potions_count INTEGER NOT NULL DEFAULT 0,
                        inventory_items TEXT NOT NULL DEFAULT '[]',
                        choices_history TEXT NOT NULL DEFAULT '[]',
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS achievements (
                        code TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        description TEXT NOT NULL,
                        unlocked_at TIMESTAMP NULL
                    );
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS game_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        character_name TEXT NOT NULL,
                        ending_title TEXT NOT NULL,
                        max_clicks_record INTEGER NOT NULL DEFAULT 0,
                        finished_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                conn.commit()
    def sync_achievements(self, ach_list: list):
        if not self.use_sqlite:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    for ach in ach_list:
                        cur.execute("""
                            INSERT INTO achievements (code, title, description)
                            VALUES (%s, %s, %s)
                            ON CONFLICT (code) DO UPDATE
                            SET title = EXCLUDED.title, description = EXCLUDED.description;
                        """, (ach["code"], ach["title"], ach["description"]))
                conn.commit()
        else:
            with self._sqlite_connect() as conn:
                for ach in ach_list:
                    conn.execute("""
                        INSERT INTO achievements (code, title, description)
                        VALUES (?, ?, ?)
                        ON CONFLICT(code) DO UPDATE
                        SET title = excluded.title, description = excluded.description;
                    """, (ach["code"], ach["title"], ach["description"]))
                conn.commit()

    def unlock_achievement(self, code: str) -> dict | None:
        if not self.use_sqlite:
            with self._pg_connect() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("SELECT * FROM achievements WHERE code = %s;", (code,))
                    row = cur.fetchone()
                    if row and row["unlocked_at"] is None:
                        cur.execute("UPDATE achievements SET unlocked_at = CURRENT_TIMESTAMP WHERE code = %s;", (code,))
                        conn.commit()
                        return dict(row)
        else:
            with self._sqlite_connect() as conn:
                cur = conn.execute("SELECT * FROM achievements WHERE code = ?;", (code,))
                row = cur.fetchone()
                if row and row["unlocked_at"] is None:
                    conn.execute("UPDATE achievements SET unlocked_at = CURRENT_TIMESTAMP WHERE code = ?;", (code,))
                    conn.commit()
                    return dict(row)
        return None

    def get_all_achievements(self) -> list:
        if not self.use_sqlite:
            with self._pg_connect() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("SELECT * FROM achievements ORDER BY unlocked_at DESC NULLS LAST, code ASC;")
                    return [dict(r) for r in cur.fetchall()]
        else:
            with self._sqlite_connect() as conn:
                cur = conn.execute("SELECT * FROM achievements ORDER BY (unlocked_at IS NULL), unlocked_at DESC, code ASC;")
                return [dict(r) for r in cur.fetchall()]

    def save_game(self, state: dict):
        inv_json = json.dumps(state["inventory_items"], ensure_ascii=False)
        hist_json = json.dumps(state["choices_history"], ensure_ascii=False)
        if not self.use_sqlite:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM game_saves;")
                    cur.execute("""
                        INSERT INTO game_saves (
                            character_id, character_name, weapon_name, current_node, step_number,
                            hp, max_hp, mp, luck, potions_count, inventory_items, choices_history
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb);
                    """, (
                        state["character_id"], state["character_name"], state["weapon_name"],
                        state["current_node"], state["step_number"], state["hp"], state["max_hp"],
                        state["mp"], state["luck"], state["potions_count"], inv_json, hist_json
                    ))
                conn.commit()
        else:
            with self._sqlite_connect() as conn:
                conn.execute("DELETE FROM game_saves;")
                conn.execute("""
                    INSERT INTO game_saves (
                        character_id, character_name, weapon_name, current_node, step_number,
                        hp, max_hp, mp, luck, potions_count, inventory_items, choices_history
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    state["character_id"], state["character_name"], state["weapon_name"],
                    state["current_node"], state["step_number"], state["hp"], state["max_hp"],
                    state["mp"], state["luck"], state["potions_count"], inv_json, hist_json
                ))
                conn.commit()

    def load_game(self) -> dict | None:
        if not self.use_sqlite:
            with self._pg_connect() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("SELECT * FROM game_saves ORDER BY updated_at DESC LIMIT 1;")
                    row = cur.fetchone()
                    return dict(row) if row else None
        else:
            with self._sqlite_connect() as conn:
                cur = conn.execute("SELECT * FROM game_saves ORDER BY updated_at DESC LIMIT 1;")
                row = cur.fetchone()
                if not row:
                    return None
                data = dict(row)
                data["inventory_items"] = json.loads(data["inventory_items"])
                data["choices_history"] = json.loads(data["choices_history"])
                return data

    def delete_save(self):
        if not self.use_sqlite:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM game_saves;")
                conn.commit()
        else:
            with self._sqlite_connect() as conn:
                conn.execute("DELETE FROM game_saves;")
                conn.commit()

    def add_history(self, char_name: str, ending_title: str, max_clicks: int):
        if not self.use_sqlite:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO game_history (character_name, ending_title, max_clicks_record) VALUES (%s, %s, %s);",
                        (char_name, ending_title, max_clicks)
                    )
                conn.commit()
        else:
            with self._sqlite_connect() as conn:
                conn.execute(
                    "INSERT INTO game_history (character_name, ending_title, max_clicks_record) VALUES (?, ?, ?);",
                    (char_name, ending_title, max_clicks)
                )
                conn.commit()

if __name__ == "__main__":
    db = Database()
    db.init_db()
    mode = "SQLite (локальный файл)" if db.use_sqlite else "PostgreSQL (сервер)"
    print(f"✅ База данных успешно подключена! Активный режим: {mode}")
