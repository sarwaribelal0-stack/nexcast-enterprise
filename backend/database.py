import sqlite3
import uuid
from datetime import datetime

DB_NAME = "nexcast_global.db"

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_database():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            balance_usdt REAL DEFAULT 10.0,
            referral_code TEXT UNIQUE NOT NULL,
            referred_by TEXT,
            total_earned_referral REAL DEFAULT 0.0,
            created_at TEXT NOT NULL
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS connected_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT NOT NULL,
            platform TEXT NOT NULL,
            target_identifier TEXT NOT NULL,
            access_token TEXT,
            status TEXT DEFAULT 'ACTIVE',
            UNIQUE(user_email, platform)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT NOT NULL,
            tx_type TEXT NOT NULL,
            amount_usdt REAL NOT NULL,
            description TEXT,
            created_at TEXT NOT NULL
        )
    ''')

    conn.commit()
    conn.close()

def register_or_get_user(email: str, referred_by: str = None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = cursor.fetchone()

    if not user:
        ref_code = f"NEX-{uuid.uuid4().hex[:6].upper()}"
        now = datetime.utcnow().isoformat()
        cursor.execute(
            "INSERT INTO users (email, balance_usdt, referral_code, referred_by, created_at) VALUES (?, ?, ?, ?, ?)",
            (email, 10.0, ref_code, referred_by, now)
        )
        cursor.execute(
            "INSERT INTO transactions (user_email, tx_type, amount_usdt, description, created_at) VALUES (?, ?, ?, ?, ?)",
            (email, "WELCOME_BONUS", 10.0, "Free Enterprise Trial Credits", now)
        )
        conn.commit()
        cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = cursor.fetchone()

    conn.close()
    return dict(user)

def add_usdt_balance(email: str, amount: float, description: str = "USDT Deposit"):
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat()

    cursor.execute("UPDATE users SET balance_usdt = balance_usdt + ? WHERE email = ?", (amount, email))
    cursor.execute(
        "INSERT INTO transactions (user_email, tx_type, amount_usdt, description, created_at) VALUES (?, ?, ?, ?, ?)",
        (email, "DEPOSIT", amount, description, now)
    )

    cursor.execute("SELECT referred_by FROM users WHERE email = ?", (email,))
    row = cursor.fetchone()
    if row and row["referred_by"]:
        commission = round(amount * 0.30, 2)
        cursor.execute(
            "UPDATE users SET balance_usdt = balance_usdt + ?, total_earned_referral = total_earned_referral + ? WHERE referral_code = ?",
            (commission, commission, row["referred_by"])
        )

    conn.commit()
    conn.close()

def deduct_usdt_balance(email: str, amount: float, description: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT balance_usdt FROM users WHERE email = ?", (email,))
    row = cursor.fetchone()

    if not row or row["balance_usdt"] < amount:
        conn.close()
        return False

    now = datetime.utcnow().isoformat()
    cursor.execute("UPDATE users SET balance_usdt = balance_usdt - ? WHERE email = ?", (amount, email))
    cursor.execute(
        "INSERT INTO transactions (user_email, tx_type, amount_usdt, description, created_at) VALUES (?, ?, ?, ?, ?)",
        (email, "BROADCAST_FEE", -amount, description, now)
    )
    conn.commit()
    conn.close()
    return True

def save_user_channel(email: str, platform: str, target_identifier: str, access_token: str = ""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO connected_channels (user_email, platform, target_identifier, access_token, status)
        VALUES (?, ?, ?, ?, 'ACTIVE')
        ON CONFLICT(user_email, platform) DO UPDATE SET
            target_identifier = excluded.target_identifier,
            access_token = excluded.access_token
    ''', (email, platform, target_identifier, access_token))
    conn.commit()
    conn.close()

def get_user_channels(email: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT platform, target_identifier, access_token FROM connected_channels WHERE user_email = ?", (email,))
    rows = cursor.fetchall()
    conn.close()
    return {r["platform"]: {"target": r["target_identifier"], "token": r["access_token"]} for r in rows}

init_database()
