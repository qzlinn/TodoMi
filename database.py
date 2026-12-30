import os
from datetime import datetime
import psycopg2

DATABASE_URL = os.environ.get("DATABASE_URL")

def get_conn():
  return psycopg2.connect(DATABASE_URL)

def init_db():
  conn = get_conn()
  c = conn.cursor()

  c.execute("""CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    reminder_time TEXT DEFAULT '21:00',
                    journal_q_index INTEGER DEFAULT 0,
                    joined_at TEXT
                )""")

  c.execute("""CREATE TABLE IF NOT EXISTS gratitude_items (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    date TEXT,
                    content TEXT,
                    note TEXT,
                    created_at TEXT
                )""")

  c.execute("""CREATE TABLE IF NOT EXISTS learnings (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    date TEXT,
                    content TEXT,
                    category TEXT,
                    tags TEXT,
                    source TEXT,
                    created_at TEXT
                )""")

  c.execute("""CREATE TABLE IF NOT EXISTS priorities (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    date TEXT,
                    title TEXT,
                    description TEXT,
                    priority_order INTEGER,
                    status TEXT DEFAULT 'pending',
                    task_id INTEGER
                )""")

  c.execute("""CREATE TABLE IF NOT EXISTS tasks (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    date TEXT,
                    title TEXT,
                    status TEXT DEFAULT 'pending'
                )""")

  c.execute("""CREATE TABLE IF NOT EXISTS journal_entries (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    date TEXT,
                    title TEXT,
                    content TEXT,
                    tags TEXT,
                    created_at TEXT
                )""")

  c.execute("""CREATE TABLE IF NOT EXISTS challenge_75 (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    goal TEXT,
                    topic TEXT,
                    start_date TEXT,
                    end_date TEXT,
                    reminder_time TEXT,
                    active INTEGER DEFAULT 1
                )""")

  conn.commit()
  conn.close()

def ensure_user(user_id):
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT user_id FROM users WHERE user_id = %s", (user_id,))
  if not c.fetchone():
    c.execute(
        "INSERT INTO users (user_id, joined_at) VALUES (%s, %s)",
        (user_id, datetime.now().strftime("%Y-%m-%d %H:%M")),
    )
    conn.commit()
  conn.close()
