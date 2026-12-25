import sqlite3
conn = sqlite3.connect('data/entrochat_chat.db')
c = conn.cursor()
c.execute('SELECT name FROM sqlite_master WHERE type="table"')
tables = c.fetchall()
print("Tables:", tables)
for table in tables:
    t = table[0]
    c.execute(f'SELECT * FROM {t}')
    rows = c.fetchall()
    print(f"\n{t} ({len(rows)} rows):")
    for row in rows:
        print(f"  {row}")
conn.close()