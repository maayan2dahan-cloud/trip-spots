"""
מכין את מסד הנתונים לעלייה לאינטרנט:
  1. מאפשר לשמור מקום בלי מיקום (lat / lng יכולים להיות ריקים)
  2. יוצר טבלת users - מי מותר לו להיכנס ולערוך
  3. אם אין עדיין אף משתמש - יוצר אותך כמנהלת (שם משתמש + סיסמה)
אפשר להריץ כמה פעמים - הסקריפט בודק מה כבר קיים.
"""
import os
import sqlite3
from getpass import getpass
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
conn = sqlite3.connect(os.path.join(BASE_DIR, "places.db"))

# ---------- 1. מיקום לא חובה ----------
# ב-SQLite אי אפשר לשנות עמודה קיימת, אז בונים את הטבלה מחדש:
# טבלה חדשה בלי NOT NULL על lat/lng -> מעתיקים את כל השורות -> מחליפים
columns = conn.execute("PRAGMA table_info(places)").fetchall()   # (מספר, שם, סוג, notnull, ברירת מחדל, מפתח)
lat_required = any(col[1] == "lat" and col[3] == 1 for col in columns)

if lat_required:
    parts = []
    for _, name, col_type, notnull, default, pk in columns:
        if pk:
            parts.append(f"{name} INTEGER PRIMARY KEY AUTOINCREMENT")
        elif name == "name":
            parts.append(f"{name} {col_type} NOT NULL")
        else:
            parts.append(f"{name} {col_type}")
    names = ", ".join(col[1] for col in columns)

    conn.execute(f"CREATE TABLE places_new ({', '.join(parts)})")
    conn.execute(f"INSERT INTO places_new ({names}) SELECT {names} FROM places")
    conn.execute("DROP TABLE places")
    conn.execute("ALTER TABLE places_new RENAME TO places")
    print("✓ עכשיו אפשר לשמור מקום בלי מיקום")

# ---------- 2. טבלת משתמשים ----------
conn.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,     -- הסיסמה עצמה לא נשמרת, רק "טביעת אצבע" שלה
        is_admin INTEGER NOT NULL DEFAULT 0
    )
""")
conn.commit()

# ---------- 3. המנהלת הראשונה ----------
if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
    print("\nיוצרים את המשתמש שלך (המנהלת):")
    username = input("שם משתמש: ").strip()
    password = getpass("סיסמה (לא תופיע כשמקלידים): ")
    while len(password) < 6:
        password = getpass("הסיסמה צריכה לפחות 6 תווים. סיסמה: ")
    conn.execute("INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 1)",
                 (username, generate_password_hash(password)))
    conn.commit()
    print(f"✓ המשתמש {username} נוצר")

conn.close()
print("\nמסד הנתונים מוכן לאינטרנט!")