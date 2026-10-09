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

# --- LESEN ---
cur.execute("INSERT INTO CALCULATIONS (calculation, branches_id, result) VALUES ('2+4', 1, 6);")
cur.execute("SELECT * FROM CALCULATIONS;")
rows = cur.fetchall()
print("Daten:", rows)

conn.commit()
conn.close()