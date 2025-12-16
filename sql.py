import sqlite3
from crewai.utilities.paths import db_storage_path
import os

db_path = os.path.join(db_storage_path(), "long_term_memory_storage.db")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# See what tables exist
cursor.execute("SELECT * FROM long_term_memories")
print(cursor.fetchall())

conn.close()