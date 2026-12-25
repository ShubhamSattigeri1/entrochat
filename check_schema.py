import sqlite3
conn = sqlite3.connect('data/entrochat_chat.db')
c = conn.cursor()
c.execute('SELECT sql FROM sqlite_master WHERE type="table" AND name="devices"')
result = c.fetchone()
if result:
    print(result[0])
else:
    print("Table not found")
conn.close()