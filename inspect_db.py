import sqlite3
conn = sqlite3.connect(r'C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat\data\entrochat_chat.db')
cursor = conn.cursor()
cursor.execute('SELECT name FROM sqlite_master WHERE type="table"')
tables = cursor.fetchall()
print('Tables:', tables)
for table in tables:
    t = table[0]
    cursor.execute(f'PRAGMA table_info({t})')
    cols = cursor.fetchall()
    print(f'\n{t} columns:')
    for col in cols:
        print(f'  {col}')
    cursor.execute(f'SELECT * FROM {t}')
    rows = cursor.fetchall()
    print(f'  Rows: {len(rows)}')
    for row in rows[:3]:
        print(f'    {row}')
conn.close()
