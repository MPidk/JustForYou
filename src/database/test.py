from sqlcipher3 import dbapi2 as sqlite

DB_PATH = "database_encr.db"
PASSWORD = "12345678"

conn = sqlite.connect(DB_PATH)
cur = conn.cursor()

# Wichtig: direkt nach connect den Key setzen
cur.execute(f"PRAGMA key = '{PASSWORD}';")

# Optional: prüfen, ob Key korrekt ist
cur.execute("SELECT count(*) FROM sqlite_master;")
print("DB geöffnet, Tabellen:", cur.fetchone()[0])

conn.commit()
conn.close()