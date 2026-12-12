
import sqlite3
from pathlib import Path

# Database location
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "everrecall.db"


def get_connection():
    """Create a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database():
    """Create all required EverRecall tables."""

    conn = get_connection()
    cursor = conn.cursor()

    # Store user conversations
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            conversation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            user_message TEXT,
            ai_response TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Store extracted memories
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            memory_id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            topic TEXT,
            importance INTEGER DEFAULT 1,
            source TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active INTEGER DEFAULT 1
        )
    """)

    # Store memory versions
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS memory_versions (
            version_id INTEGER PRIMARY KEY AUTOINCREMENT,
            version_number INTEGER NOT NULL,
            parent_version_id INTEGER,
            branch_name TEXT DEFAULT 'main',
            snapshot TEXT NOT NULL,
            change_summary TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (parent_version_id)
                REFERENCES memory_versions(version_id)
        )
    """)

    # Store branches
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS branches (
            branch_id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_name TEXT UNIQUE NOT NULL,
            base_version_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (base_version_id)
                REFERENCES memory_versions(version_id)
        )
    """)

    # Explain memory decisions
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS memory_decisions (
            decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_content TEXT NOT NULL,
            decision TEXT NOT NULL,
            reason TEXT,
            topic TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()

    print("EverRecall database initialized successfully!")


if __name__ == "__main__":
    initialize_database()
