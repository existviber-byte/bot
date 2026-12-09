import os
import aiosqlite
from pathlib import Path

# Путь к БД можно переопределить переменной окружения DB_PATH,
# чтобы при деплое указать путь к постоянному хранилищу (volume).
DB_PATH = Path(os.getenv("DB_PATH", str(Path(os.getenv("DATA_DIR", "data")) / "bot.db")))

class Database:
    def __init__(self, path=DB_PATH):
        self.path = Path(path)

    async def init(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    telegram_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_promo TIMESTAMP
                )
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS promo_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER,
                    promo_code TEXT,
                    issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER,
                    username TEXT,
                    first_name TEXT,
                    text TEXT,
                    status TEXT DEFAULT 'open',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    answered_at TIMESTAMP
                )
            """)

            await db.commit()

    # ===== USERS =====
    async def add_user(self, telegram_id, username, first_name):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                INSERT OR IGNORE INTO users (telegram_id, username, first_name)
                VALUES (?, ?, ?)
            """, (telegram_id, username, first_name))
            await db.commit()

    # Добавьте после существующих методов, перед последней скобкой класса

    async def save_ingame_message(self, player_name, steam_id, message, server_ip, server_port):
        """Сохранить сообщение от игрока с сервера"""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute('''
                INSERT INTO ingame_messages 
                (player_name, player_steam_id, message, server_ip, server_port)
                VALUES (?, ?, ?, ?, ?)
            ''', (player_name, steam_id, message, server_ip, server_port))
            await db.commit()
            return cursor.lastrowid

    async def get_pending_messages(self):
        """Получить все неотвеченные сообщения"""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute('''
                SELECT * FROM ingame_messages 
                WHERE status = 'pending' 
                ORDER BY created_at DESC
            ''')
            return await cursor.fetchall()

    # Добавьте этот метод в класс Database в файле database.py
    async def get_undelivered_messages(self):
        """Получить все недоставленные сообщения"""
        async with aiosqlite.connect(self.path) as conn:
            cursor = await conn.execute('''
                SELECT * FROM ingame_messages 
                WHERE reply LIKE '%[НЕ ДОСТАВЛЕНО%' 
                ORDER BY created_at DESC
            ''')
            return await cursor.fetchall()

    async def update_message_reply(self, message_id, reply_text):
        """Обновить сообщение с ответом админа"""
        async with aiosqlite.connect(self.path) as db:
            await db.execute('''
                UPDATE ingame_messages 
                SET reply = ?, status = 'answered', reply_sent_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (reply_text, message_id))
            await db.commit()

    async def get_message_by_id(self, message_id):
        """Получить сообщение по ID"""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT * FROM ingame_messages WHERE id = ?", 
                (message_id,)
            )
            return await cursor.fetchone()
    # В database.py
    async def get_last_ticket(self, telegram_id):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("""
                SELECT created_at FROM tickets
                WHERE telegram_id = ?
                ORDER BY created_at DESC
                LIMIT 1
            """, (telegram_id,))
            row = await cursor.fetchone()
            return row[0] if row else None
    
    async def update_last_promo(self, telegram_id):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                UPDATE users
                SET last_promo = CURRENT_TIMESTAMP
                WHERE telegram_id = ?
            """, (telegram_id,))
            await db.commit()

    async def get_last_promo(self, telegram_id):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("""
                SELECT last_promo FROM users
                WHERE telegram_id = ?
            """, (telegram_id,))
            row = await cursor.fetchone()
            return row[0] if row else None

    async def count_users(self):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM users")
            return (await cursor.fetchone())[0]

    async def get_all_user_ids(self):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT telegram_id FROM users")
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

    async def get_users_without_promos(self):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("""
                SELECT u.telegram_id
                FROM users u
                LEFT JOIN promo_history p ON u.telegram_id = p.telegram_id
                WHERE p.telegram_id IS NULL
            """)
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

    # ===== PROMO =====
    async def add_promo_history(self, telegram_id, code):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                INSERT INTO promo_history (telegram_id, promo_code)
                VALUES (?, ?)
            """, (telegram_id, code))
            await db.commit()

    async def get_user_history(self, telegram_id):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("""
                SELECT promo_code, issued_at
                FROM promo_history
                WHERE telegram_id = ?
                ORDER BY issued_at DESC
            """, (telegram_id,))
            return await cursor.fetchall()

    async def count_total_promos(self):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM promo_history")
            return (await cursor.fetchone())[0]

    # ===== TICKETS =====
    async def add_ticket(self, telegram_id, username, first_name, text):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                INSERT INTO tickets (telegram_id, username, first_name, text)
                VALUES (?, ?, ?, ?)
            """, (telegram_id, username, first_name, text))
            await db.commit()

    async def get_open_tickets(self):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("""
                SELECT id, telegram_id, username, first_name, text
                FROM tickets
                WHERE status='open'
                ORDER BY created_at ASC
            """)
            return await cursor.fetchall()

    async def answer_ticket(self, ticket_id):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                UPDATE tickets
                SET status='closed', answered_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (ticket_id,))
            await db.commit()
