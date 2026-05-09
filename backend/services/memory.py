import os
import sqlite3

# -------------------------------
# 📁 DB PATH
# -------------------------------
CURRENT_FILE = os.path.abspath(__file__)
BASE_DIR = os.path.dirname(os.path.dirname(CURRENT_FILE))  # backend/
DB_PATH = os.path.join(BASE_DIR, "db", "chatbot.db")

# -------------------------------
# 🧠 MEMORY STORE
# -------------------------------
def get_memory(session_id):
    conn=sqlite3.connect(DB_PATH)
    cursor=conn.cursor()

    cursor.execute("SELECT user, bot FROM memory WHERE session_id=? ORDER BY id DESC LIMIT 3", (session_id,))

    rows=cursor.fetchall()
    conn.close()

    rows=rows[::-1]

    return [{"user":r[0],"bot":r[1]} for r in rows]


def update_memory(session_id, user, bot):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO memory (session_id, user, bot) VALUES (?, ?, ?)",
        (session_id, user, bot)
    )
    conn.commit()
    conn.close()