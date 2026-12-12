"""
בדיקות אוטומטיות לאתר. מריצים עם:
    pytest
כל פונקציה שמתחילה ב-test_ היא בדיקה אחת. assert = "זה חייב להיות נכון, אחרת הבדיקה נכשלת".
"""
import io
import os

from PIL import Image

import app as app_module
from conftest import ADMIN, EDITOR, login, place_form, query


# ---------- פונקציות עזר ----------

def test_parse_location_plain_numbers():
    assert app_module.parse_location("32.123, 35.456") == (32.123, 35.456)


def test_parse_location_google_maps_link():
    link = "https://www.google.com/maps/place/x/@32.80,35.50,15z/data=!3d32.8059!4d35.5283"
    # המיקום המדויק (!3d...!4d) קודם למרכז המפה (@)
    assert app_module.parse_location(link) == (32.8059, 35.5283)


def test_parse_location_invalid_text():
    assert app_module.parse_location("בלי מספרים בכלל") is None


def test_file_kind():
    assert app_module.file_kind("IMG_001.JPG") == "image"
    assert app_module.file_kind("trip.mp4") == "video"
    assert app_module.file_kind("virus.exe") is None


# ---------- אורחת (לא מחוברת) ----------

def test_guest_sees_map_without_edit_buttons(client):
    page = client.get("/").get_data(as_text=True)
    assert "כניסה" in page
    assert 'href="/add"' not in page


def test_guest_cannot_open_add_form(client):
    response = client.get("/add")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_guest_cannot_delete_place(client, db_path):
    client.post("/delete/1")
    assert query(db_path, "SELECT COUNT(*) FROM places")[0][0] == 1


# ---------- התחברות ----------

def test_wrong_password_is_rejected(client):
    page = login(client, (ADMIN[0], "wrong")).get_data(as_text=True)
    assert "לא נכונים" in page
    assert client.get("/add").status_code == 302          # עדיין לא מחוברת


def test_sql_injection_in_login_does_not_work(client):
    page = login(client, ("' OR 1=1 --", "x")).get_data(as_text=True)
    assert "לא נכונים" in page


def test_login_redirect_stays_on_this_site(client):
    response = client.post("/login?next=//evil.com",
                           data={"username": ADMIN[0], "password": ADMIN[1]})
    assert response.headers["Location"] == "/"


# ---------- הוספת מקומות ----------

def test_add_place(admin, db_path):
    admin.post("/add", data=place_form(name="תצפית חדשה"))
    assert query(db_path, "SELECT lat, lng FROM places WHERE name = 'תצפית חדשה'") == [(32.1, 35.1)]


def test_add_place_without_location_waits_for_location(admin, db_path):
    admin.post("/add", data=place_form(name="מאינסטגרם", location=""))
    assert query(db_path, "SELECT lat FROM places WHERE name = 'מאינסטגרם'") == [(None,)]
    assert "מחכים למיקום" in admin.get("/").get_data(as_text=True)


def test_add_place_with_bad_location_shows_error(admin, db_path):
    page = admin.post("/add", data=place_form(location="לא מיקום")).get_data(as_text=True)
    assert "לא הצלחתי למצוא קואורדינטות" in page
    assert query(db_path, "SELECT COUNT(*) FROM places")[0][0] == 1   # לא נשמר


def test_add_form_prefilled_from_suggestion(admin):
    page = admin.get("/add?name=עין טבחה&type=מעיין&location=32.87, 35.54").get_data(as_text=True)
    assert 'value="עין טבחה"' in page
    assert 'value="32.87, 35.54"' in page


# ---------- הרשאות ----------

def test_editor_cannot_manage_editors(editor):
    assert editor.get("/users").status_code == 403


def test_admin_can_add_editor(admin, db_path):
    admin.post("/users", data={"username": "noa", "password": "123456"})
    assert query(db_path, "SELECT is_admin FROM users WHERE username = 'noa'") == [(0,)]


def test_admin_cannot_be_deleted(admin, db_path):
    admin.post("/users/delete/1")
    assert query(db_path, "SELECT COUNT(*) FROM users WHERE is_admin = 1")[0][0] == 1


# ---------- תמונות וסרטונים ----------

def make_photo(width, height):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "skyblue").save(buffer, "JPEG")
    buffer.seek(0)
    return buffer


def test_uploaded_photo_is_compressed(admin, db_path):
    data = place_form(media_place=[(make_photo(4000, 3000), "IMG_001.JPG")])
    admin.post("/add", data=data, content_type="multipart/form-data")

    filename = query(db_path, "SELECT filename FROM media")[0][0]
    image = Image.open(os.path.join(app_module.UPLOAD_FOLDER, filename))
    assert max(image.size) == 1600
    assert filename.endswith(".jpg")


def test_unsupported_file_is_rejected(admin, db_path):
    data = place_form(media_place=[(io.BytesIO(b"x"), "virus.exe")])
    page = admin.post("/add", data=data, content_type="multipart/form-data").get_data(as_text=True)
    assert "לא נתמך" in page
    assert query(db_path, "SELECT COUNT(*) FROM media")[0][0] == 0


def test_too_big_video_is_rejected(admin, db_path):
    big = io.BytesIO(b"0" * (31 * 1024 * 1024))           # 31MB, המקסימום הוא 30MB
    data = place_form(media_place=[(big, "clip.mp4")])
    page = admin.post("/add", data=data, content_type="multipart/form-data").get_data(as_text=True)
    assert "גדול מדי" in page


def test_deleting_place_deletes_its_files(admin, db_path):
    data = place_form(name="למחיקה", media_place=[(make_photo(100, 100), "a.jpg")])
    admin.post("/add", data=data, content_type="multipart/form-data")
    place_id = query(db_path, "SELECT id FROM places WHERE name = 'למחיקה'")[0][0]
    filename = query(db_path, "SELECT filename FROM media")[0][0]

    admin.post(f"/delete/{place_id}")
    assert not os.path.exists(os.path.join(app_module.UPLOAD_FOLDER, filename))
    assert query(db_path, "SELECT COUNT(*) FROM media")[0][0] == 0


def test_parse_location_at_link():
    link = "https://www.google.com/maps/@32.9012,35.6543,15z"
    assert app_module.parse_location(link) == (32.9012, 35.6543)
