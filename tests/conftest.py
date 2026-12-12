"""
הכנות משותפות לכל הבדיקות.
כל בדיקה מקבלת מסד נתונים ריק משלה ותיקיית תמונות משלה (בתיקייה זמנית),
כך שהבדיקות לא נוגעות ב-places.db האמיתי ולא משפיעות אחת על השנייה.
"""
import os
import sqlite3
import sys

import pytest
from werkzeug.security import generate_password_hash

# כדי ש-"import app" ימצא את app.py שבתיקייה הראשית
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as app_module  # noqa: E402

SCHEMA = """
CREATE TABLE places (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, type TEXT, lat REAL, lng REAL,
    description TEXT, instagram TEXT, parking TEXT, crowded TEXT, walk_minutes INTEGER,
    image TEXT, visited TEXT, directions TEXT
);
CREATE TABLE media (
    id INTEGER PRIMARY KEY AUTOINCREMENT, place_id INTEGER NOT NULL, filename TEXT NOT NULL,
    kind TEXT NOT NULL, section TEXT NOT NULL DEFAULT 'directions'
);
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0
);
"""

ADMIN = ("maayan", "admin-pass-123")
EDITOR = ("dana", "editor-pass-123")


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """מסד נתונים זמני עם מנהלת, עורכת ומקום אחד"""
    path = str(tmp_path / "test.db")
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 1)",
                 (ADMIN[0], generate_password_hash(ADMIN[1])))
    conn.execute("INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 0)",
                 (EDITOR[0], generate_password_hash(EDITOR[1])))
    conn.execute("INSERT INTO places (name, type, lat, lng, visited) VALUES ('עין ימקא', 'מעיין', 32.8, 35.5, 'ביקרתי')")
    conn.commit()
    conn.close()

    uploads = tmp_path / "uploads"
    uploads.mkdir()
    monkeypatch.setattr(app_module, "DB_PATH", path)
    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(uploads))
    return path


@pytest.fixture
def client(db_path):
    """דפדפן מדומה: שולח בקשות לאתר בלי להפעיל שרת אמיתי"""
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def login(client, user):
    return client.post("/login", data={"username": user[0], "password": user[1]})


@pytest.fixture
def admin(client):
    login(client, ADMIN)
    return client


@pytest.fixture
def editor(client):
    login(client, EDITOR)
    return client


def query(db_path, sql, *args):
    conn = sqlite3.connect(db_path)
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    return rows


def place_form(**changes):
    """שדות של טופס הוספה/עריכה תקין. אפשר לשנות שדה, למשל place_form(location="")"""
    form = {"name": "מקום חדש", "type": "מעיין", "visited": "ביקרתי", "location": "32.1, 35.1",
            "description": "", "instagram": "", "parking": "", "crowded": "",
            "walk_minutes": "", "directions": ""}
    form.update(changes)
    return form
