from sqlcipher3 import dbapi2 as sqlite

from config import DATABASE_PASSWORD

source_db = "database_unsec.db"
target_db = "database_encr.db"
password = DATABASE_PASSWORD

conn = sqlite.connect(source_db)
cur = conn.cursor()

# Neue verschlüsselte DB anhängen
cur.execute(f"ATTACH DATABASE '{target_db}' AS encrypted KEY '{password}';")

# Alles rüberkopieren
cur.execute("SELECT sqlcipher_export('encrypted');")

# Optional: User-Version etc. übernehmen
cur.execute("DETACH DATABASE encrypted;")
conn.close()