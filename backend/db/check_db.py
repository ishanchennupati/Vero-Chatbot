import sqlite3

conn = sqlite3.connect("chatbot.db")
cursor = conn.cursor()

cursor.execute("SELECT * FROM qa LIMIT 1;")
print(cursor.fetchone())

cursor.execute("PRAGMA table_info(qa);")
columns = cursor.fetchall()

print("Columns in qa table:\n")

for col in columns:
    print(col)

conn.close()