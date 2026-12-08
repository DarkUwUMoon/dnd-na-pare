import os
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()


class Database:
    def __init__(self):
        self.host = os.getenv("DB_HOST", "localhost")
        self.port = os.getenv("DB_PORT", "5432")
        self.dbname = os.getenv("DB_NAME", "dnd_game")
        self.user = os.getenv("DB_USER", "postgres")
        self.password = os.getenv("DB_PASSWORD", "TiredDuck")

    def get_connection(self):
        return psycopg2.connect(
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            user=self.user,
            password=self.password
        )

    def init_db(self):
        """Создает таблицы в PostgreSQL, если их еще нет."""
        queries = [
            """
            CREATE TABLE IF NOT EXISTS saves (
                id INTEGER PRIMARY KEY DEFAULT 1,
                character_id VARCHAR(50) NOT NULL,
                character_name VARCHAR(50) NOT NULL,
                weapon_name VARCHAR(100) NOT NULL,
                current_node VARCHAR(50) NOT NULL,
                step_number INTEGER NOT NULL,
                hp INTEGER NOT NULL,
                max_hp INTEGER NOT NULL,
                mp INTEGER NOT NULL,
                luck INTEGER NOT NULL,
                potions_count INTEGER DEFAULT 0,
                inventory_items JSONB DEFAULT '[]'::jsonb,
                choices_history JSONB DEFAULT '[]'::jsonb,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS achievements (
                code VARCHAR(50) PRIMARY KEY,
                title VARCHAR(100) NOT NULL,
                description TEXT NOT NULL,
                unlocked_at TIMESTAMP NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS history (
                id SERIAL PRIMARY KEY,
                character_name VARCHAR(50) NOT NULL,
                ending_title VARCHAR(100) NOT NULL,
                max_clicks INTEGER NOT NULL,
                played_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        ]
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                for q in queries:
                    cur.execute(q)

    def sync_achievements(self, achievements_list):
        """Добавляет новые ачивки из кода в БД, не перезаписывая уже открытые."""
        query = """
            INSERT INTO achievements (code, title, description)
            VALUES (%s, %s, %s)
            ON CONFLICT (code) DO NOTHING;
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                for ach in achievements_list:
                    cur.execute(query, (ach["code"], ach["title"], ach["description"]))

    def unlock_achievement(self, code):
        """Разблокирует ачивку и возвращает True, если она открыта впервые."""
        query = """
            UPDATE achievements
            SET unlocked_at = CURRENT_TIMESTAMP
            WHERE code = %s AND unlocked_at IS NULL
            RETURNING title, description;
        """
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, (code,))
                return cur.fetchone()

    def get_all_achievements(self):
        """Возвращает список всех достижений."""
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM achievements ORDER BY unlocked_at NULLS LAST, title;")
                return cur.fetchall()

    def save_game(self, state: dict):
        """Сохраняет текущую партию в единственный слот (id=1)."""
        query = """
            INSERT INTO saves (
                id, character_id, character_name, weapon_name, current_node,
                step_number, hp, max_hp, mp, luck, potions_count,
                inventory_items, choices_history, updated_at
            )
            VALUES (1, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, CURRENT_TIMESTAMP)
            ON CONFLICT (id) DO UPDATE SET
                character_id = EXCLUDED.character_id,
                character_name = EXCLUDED.character_name,
                weapon_name = EXCLUDED.weapon_name,
                current_node = EXCLUDED.current_node,
                step_number = EXCLUDED.step_number,
                hp = EXCLUDED.hp,
                max_hp = EXCLUDED.max_hp,
                mp = EXCLUDED.mp,
                luck = EXCLUDED.luck,
                potions_count = EXCLUDED.potions_count,
                inventory_items = EXCLUDED.inventory_items,
                choices_history = EXCLUDED.choices_history,
                updated_at = CURRENT_TIMESTAMP;
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (
                    state["character_id"],
                    state["character_name"],
                    state["weapon_name"],
                    state["current_node"],
                    state["step_number"],
                    state["hp"],
                    state["max_hp"],
                    state["mp"],
                    state["luck"],
                    state["potions_count"],
                    json.dumps(state["inventory_items"], ensure_ascii=False),
                    json.dumps(state["choices_history"], ensure_ascii=False),
                ))

    def load_game(self):
        """Загружает активное сохранение, если оно есть."""
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM saves WHERE id = 1;")
                return cur.fetchone()

    def delete_save(self):
        """Удаляет сохранение после смерти или завершения игры."""
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM saves WHERE id = 1;")

    def add_history(self, character_name: str, ending_title: str, max_clicks: int):
        """Записывает завершенную игру в зал славы."""
        query = """
            INSERT INTO history (character_name, ending_title, max_clicks)
            VALUES (%s, %s, %s);
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (character_name, ending_title, max_clicks))


if __name__ == "__main__":
    # Быстрая проверка подключения 
    db = Database()
    db.init_db()
    print("✅ База данных PostgreSQL успешно подключена и таблицы созданы!")

