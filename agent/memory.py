import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "storage" / "memory.db"

class MemoryManager:
    def __init__(self):
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS agent_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(category, key)
                )
            ''')
            conn.commit()

    def save(self, category: str, key: str, value: str):
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO agent_memory (category, key, value, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(category, key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
            ''', (category, key, value, now, now))
            conn.commit()

    def get(self, category: str, key: str) -> Optional[str]:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT value FROM agent_memory WHERE category = ? AND key = ?', (category, key))
            row = cursor.fetchone()
            return row[0] if row else None

    def list(self, category: str) -> List[Dict[str, Any]]:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT key, value, created_at, updated_at FROM agent_memory WHERE category = ?', (category,))
            return [{"key": row[0], "value": row[1], "created_at": row[2], "updated_at": row[3]} for row in cursor.fetchall()]

    def delete(self, category: str, key: str):
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM agent_memory WHERE category = ? AND key = ?', (category, key))
            conn.commit()

    def search(self, query: str) -> List[Dict[str, Any]]:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            search_query = f"%{query}%"
            cursor.execute('''
                SELECT category, key, value, created_at, updated_at 
                FROM agent_memory 
                WHERE key LIKE ? OR value LIKE ?
            ''', (search_query, search_query))
            return [{"category": row[0], "key": row[1], "value": row[2], "created_at": row[3], "updated_at": row[4]} for row in cursor.fetchall()]

# Singleton instance
memory = MemoryManager()
