print("⚠️ INIT_DB IS RUNNING")

import sqlite3
from sentence_transformers import SentenceTransformer
import json
import pandas as pd
import os

print("INIT DB PATH:", os.path.abspath("chatbot.db"))

embedder = SentenceTransformer("all-MiniLM-L6-v2")

# load your existing excel
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
file_path = os.path.join(PROJECT_ROOT, "data.xlsx")

print("EXCEL PATH:", file_path)  # debug

df = pd.read_excel(file_path)

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
db_path = os.path.join(BASE_DIR, "db", "chatbot.db")

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute("DROP TABLE IF EXISTS qa")

# create table
cursor.execute("""
CREATE TABLE IF NOT EXISTS qa (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT,
    answer TEXT,
    embedding TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    user TEXT,
    bot TEXT
)
""")

cursor.execute("DELETE FROM qa")

# insert data
for _, row in df.iterrows():
    question = row["question"]
    answer = row["answer"]

    emb = embedder.encode(question).tolist()

    cursor.execute(
        "INSERT INTO qa (question, answer, embedding) VALUES (?, ?, ?)",
        (question, answer, json.dumps(emb))
    )

conn.commit()
conn.close()

print("✅ Database created and data inserted")