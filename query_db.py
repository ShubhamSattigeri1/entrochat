import sqlite3
c = sqlite3.connect('data/phase11j.db')
r = c.execute('select id, display_name from participants where display_name in ("Alice","Bob") order by rowid desc limit 2')
for row in r:
    print(row)
    uid = row[0]
    devs = list(c.execute('select user_id, device_id, registration_id, length(identity_key_b64) from devices where user_id=?', (uid,)))
    print('  devices:', devs)
    pks = list(c.execute('select user_id, device_id, key_type, key_id, length(public_key_b64), length(signature_b64), consumed from prekeys where user_id=?', (uid,)))
    print('  prekeys:', pks)