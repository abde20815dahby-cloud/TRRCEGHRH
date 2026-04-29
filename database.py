"""
Database operations for the Quantum OCR application.
"""
import sqlite3
from datetime import datetime
from config import DATABASE_PATH

# ==========================================
# 💾 الذاكرة الفولاذية (قاعدة البيانات)
# ==========================================

def init_db():
    """Initialize the SQLite database with required tables."""
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS archives
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, cin TEXT, parcelle TEXT, doc_type TEXT, filename TEXT, date_time TEXT)''')
    conn.commit()
    return conn

def log_to_db(cin, parcelle, doc_type, filename):
    """Log an archive entry to the database."""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        c = conn.cursor()
        c.execute("INSERT INTO archives (cin, parcelle, doc_type, filename, date_time) VALUES (?, ?, ?, ?, ?)",
                  (cin, parcelle, doc_type, filename, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
    except:
        pass

def get_known_cadastral_data():
    """استرجاع جميع البيانات العقارية المعروفة من قاعدة البيانات"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        c = conn.cursor()
        # استرجاع CIN فريدة و Parcelle فريدة
        c.execute("SELECT DISTINCT cin FROM archives WHERE cin IS NOT NULL AND cin != '' AND cin != 'SANS_CIN'")
        known_cins = [row[0] for row in c.fetchall()]
        
        c.execute("SELECT DISTINCT parcelle FROM archives WHERE parcelle IS NOT NULL AND parcelle != '' AND parcelle != 'N/A'")
        known_parcelles = [row[0] for row in c.fetchall()]
        
        conn.close()
        return known_cins, known_parcelles
    except Exception as e:
        return [], []
