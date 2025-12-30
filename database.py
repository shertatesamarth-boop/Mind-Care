import sqlite3
from flask import g, current_app

DATABASE = "database.db"

# -------------------- GET DB CONNECTION --------------------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")  # enable foreign key support
    return g.db

# -------------------- CLOSE DB --------------------
def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

# -------------------- INITIALIZE DATABASE --------------------
def init_db():
    """Create tables if they do not exist."""
    if current_app:
        # Running inside Flask app
        conn = get_db()
        c = conn.cursor()
        _create_tables(c)
        conn.commit()
    else:
        # Running outside Flask (manual run)
        with sqlite3.connect(DATABASE) as conn:
            c = conn.cursor()
            _create_tables(c)
            conn.commit()

# -------------------- HELPER TO CREATE TABLES --------------------
def _create_tables(cursor):
    # Users table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

   
    # Appointments table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT,
            email TEXT,
            doctor TEXT,
            date TEXT,
            time TEXT,
            reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # Emotions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS emotions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            image_filename TEXT,
            emotion TEXT,
            confidence REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # Doctors table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            specialty TEXT,
            phone TEXT,
            latitude REAL,
            longitude REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

     # Risk Predictions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS risk_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            risk_score REAL,
            prediction TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            message TEXT,
            sender TEXT,   -- 'user' or 'bot'
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                   )
""")


# -------------------- RESET DATABASE (Optional) --------------------
def reset_db():
    """Deletes old database tables and creates new ones (use carefully)."""
    with sqlite3.connect(DATABASE) as conn:
        c = conn.cursor()
        c.execute("DROP TABLE IF EXISTS risk_predictions")
        c.execute("DROP TABLE IF EXISTS emotions")
        c.execute("DROP TABLE IF EXISTS appointments")
        c.execute("DROP TABLE IF EXISTS doctors")
        c.execute("DROP TABLE IF EXISTS users")
        conn.commit()
        _create_tables(c)
        conn.commit()
