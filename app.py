import os
import re
import secrets
import sqlite3
import uuid
from datetime import timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from PIL import Image, ImageOps

# כל הנתיבים יחסית לתיקייה של app.py - כך זה עובד גם בשרת באינטרנט
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "places.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 150 * 1024 * 1024        # עד 150MB בשליחה אחת
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)  # נשארים מחוברים 30 יום


def load_secret_key():
    """מפתח סודי שחותם על ה"עוגייה" של ההתחברות. נוצר פעם אחת ונשמר בקובץ (שלא עולה ל-GitHub)"""
    path = os.path.join(BASE_DIR, "secret_key.txt")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()

app.secret_key = load_secret_key()

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v"}
MAX_IMAGE_MB = 15
MAX_VIDEO_MB = 30

TYPES = ["מעיין", "תצפית", "חוף ים", "מסלול", "נחל", "אחר"]
LOCATION_ERROR = "לא הצלחתי למצוא קואורדינטות. נסי להדביק את המספרים מגוגל מפות (קליק ימני על המקום), או להשאיר ריק ולהשלים אחר כך."

# שני סוגים של קבצים לכל מקום:
#   "place"      - הגלריה של המקום (בחלון במפה). התמונה הראשונה בה מופיעה בסיכה.
#   "directions" - תמונות וסרטונים של הדרך (בדף הוראות הגעה)
SECTIONS = {"place": "media_place", "directions": "media_directions"}   # סוג -> שם השדה בטופס


# ---------- מסד נתונים ----------

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# תת-שאילתות שמוסיפות לכל מקום: התמונה הראשית, וכמה קבצים יש בהוראות ההגעה
EXTRA_COLUMNS = """
    (SELECT filename FROM media
     WHERE media.place_id = places.id AND section = 'place' AND kind = 'image'
     ORDER BY id LIMIT 1) AS cover,
    (SELECT COUNT(*) FROM media
     WHERE media.place_id = places.id AND section = 'directions') AS media_count
"""

def get_places():
    """כל המקומות שיש להם מיקום, כל אחד עם התמונה הראשית והגלריה שלו"""
    conn = get_db()
    places = [dict(row) for row in conn.execute(
        f"SELECT places.*, {EXTRA_COLUMNS} FROM places WHERE lat IS NOT NULL AND lng IS NOT NULL")]
    gallery = {}
    for row in conn.execute("SELECT place_id, filename, kind FROM media WHERE section = 'place' ORDER BY id"):
        gallery.setdefault(row["place_id"], []).append({"filename": row["filename"], "kind": row["kind"]})
    conn.close()
    for p in places:
        p["gallery"] = gallery.get(p["id"], [])
    return places

def get_pending():
    """מקומות ששמרתי בלי מיקום - מחכים שאשלים להם מיקום"""
    conn = get_db()
    rows = conn.execute(f"SELECT places.*, {EXTRA_COLUMNS} FROM places "
                        "WHERE lat IS NULL OR lng IS NULL ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_place(place_id):
    conn = get_db()
    row = conn.execute(f"SELECT places.*, {EXTRA_COLUMNS} FROM places WHERE id = ?", (place_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def get_media(place_id, section):
    """הקבצים של מקום מסוים, מסוג מסוים ("place" או "directions")"""
    conn = get_db()
    rows = conn.execute("SELECT * FROM media WHERE place_id = ? AND section = ? ORDER BY id",
                        (place_id, section)).fetchall()
    conn.close()
    return [dict(row) for row in rows]


# ---------- התחברות ----------

def current_user():
    """המשתמש שמחובר עכשיו (מילון), או None"""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    conn = get_db()
    row = conn.execute("SELECT id, username, is_admin FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

@app.context_processor
def add_user_to_templates():
    """כל דף (template) מקבל אוטומטית את user - כדי לדעת אם להציג כפתורי עריכה"""
    return {"user": current_user()}

def login_required(view):
    """דקורטור: דף שרק מי שמחובר יכול להיכנס אליו"""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper

def admin_required(view):
    """דקורטור: דף שרק המנהלת יכולה להיכנס אליו"""
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return redirect(url_for("login", next=request.path))
        if not user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)
    return wrapper


# ---------- פונקציות עזר ----------

def delete_file(filename):
    if filename:
        path = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.exists(path):
            os.remove(path)

def parse_location(text):
    """מקבלת קואורדינטות או קישור של גוגל מפות ומחזירה (lat, lng), או None"""
    patterns = [
        r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)",   # המיקום המדויק של מקום בקישור
        r"@(-?\d+\.\d+),(-?\d+\.\d+)",       # מרכז המפה בקישור
        r"(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)",  # "32.123, 35.456"
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return float(match.group(1)), float(match.group(2))
    return None

def file_kind(filename):
    """מחזירה "image", "video" או None לפי סיומת הקובץ"""
    ext = os.path.splitext(filename)[1].lower()
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    return None

def file_size_mb(file):
    """הגודל של קובץ שהועלה, במגה-בייט"""
    file.stream.seek(0, os.SEEK_END)   # קופצים לסוף הקובץ
    size = file.stream.tell()          # המיקום בסוף = הגודל
    file.stream.seek(0)                # חוזרים להתחלה כדי שאפשר יהיה לשמור אותו
    return size / (1024 * 1024)

# תמונות נשמרות מכווצות: הצד הארוך עד 1600 פיקסלים, JPEG באיכות 82.
# במסך אין הבדל נראה, והקובץ קטן בערך פי 10 - חשוב כי בשרת יש רק 512MB
MAX_IMAGE_SIDE = 1600
JPEG_QUALITY = 82

def compress_image(file, path):
    """מכווצת תמונה ושומרת אותה כ-JPEG בנתיב שקיבלה"""
    image = Image.open(file.stream)
    image = ImageOps.exif_transpose(image)          # מסובבת לפי איך שהטלפון צילם
    if image.mode in ("RGBA", "LA", "P"):            # שקיפות - מניחים על רקע לבן
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.split()[-1])
        image = background
    else:
        image = image.convert("RGB")
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))  # מקטינה, ושומרת על היחס בין הצלעות
    image.save(path, "JPEG", quality=JPEG_QUALITY, optimize=True)

def save_upload(file):
    """שומרת קובץ שהועלה בשם אקראי ומחזירה את השם החדש.
    תמונות (חוץ מ-GIF, שיכול לזוז) מכווצות. סרטונים נשמרים כמו שהם"""
    ext = os.path.splitext(file.filename)[1].lower()
    if file_kind(file.filename) == "image" and ext != ".gif":
        name = uuid.uuid4().hex + ".jpg"
        try:
            compress_image(file, os.path.join(UPLOAD_FOLDER, name))
            return name
        except Exception:
            file.stream.seek(0)                      # לא הצלחנו לכווץ - שומרים את המקור
    name = uuid.uuid4().hex + ext
    file.save(os.path.join(UPLOAD_FOLDER, name))
    return name

def check_uploads():
    """בודקת את כל הקבצים שהועלו לפני ששומרים משהו. מחזירה שגיאה או None"""
    for field in SECTIONS.values():
        for f in request.files.getlist(field):
            if not (f and f.filename):
                continue
            kind = file_kind(f.filename)
            if kind is None:
                return f"הקובץ {f.filename} לא נתמך. אפשר להעלות תמונות או סרטונים (mp4, mov, webm)."
            limit = MAX_VIDEO_MB if kind == "video" else MAX_IMAGE_MB
            size = file_size_mb(f)
            if size > limit:
                what = "לסרטון" if kind == "video" else "לתמונה"
                return f"הקובץ {f.filename} גדול מדי ({size:.0f}MB). המקסימום {what} הוא {limit}MB."
    return None

def save_media_files(conn, place_id):
    """שומרת את כל הקבצים שהועלו (של המקום ושל הדרך) ומקשרת אותם למקום"""
    for section, field in SECTIONS.items():
        for f in request.files.getlist(field):
            if f and f.filename:
                conn.execute("INSERT INTO media (place_id, filename, kind, section) VALUES (?, ?, ?, ?)",
                             (place_id, save_upload(f), file_kind(f.filename), section))

def read_form():
    """קוראת את שדות הטופס. מחזירה (מילון עם הנתונים, שגיאה)"""
    location_text = request.form["location"].strip()
    if location_text:
        location = parse_location(location_text)
        if location is None:
            return None, LOCATION_ERROR
    else:
        location = (None, None)        # בלי מיקום - המקום יחכה ברשימה "מחכים למיקום"
    error = check_uploads()
    if error:
        return None, error
    walk = request.form["walk_minutes"]
    data = {
        "name": request.form["name"],
        "type": request.form["type"],
        "lat": location[0],
        "lng": location[1],
        "description": request.form["description"],
        "instagram": request.form["instagram"],
        "parking": request.form["parking"],
        "crowded": request.form["crowded"],
        "walk_minutes": int(walk) if walk else None,
        "visited": request.form["visited"],
        "directions": request.form["directions"],
    }
    return data, None

def form_page(place, error=None, editing=False, place_id=None):
    """מציגה את טופס ההוספה/העריכה"""
    return render_template("add.html", place=place, types=TYPES, error=error, editing=editing,
                           place_media=get_media(place_id, "place") if place_id else [],
                           dir_media=get_media(place_id, "directions") if place_id else [])


# ---------- דפים ----------

@app.route("/")
def home():
    pending = get_pending() if current_user() else []   # רק מי שמחובר רואה את הרשימה
    return render_template("index.html", places=get_places(), pending=pending)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        conn = get_db()
        row = conn.execute("SELECT * FROM users WHERE username = ?",
                           (request.form["username"].strip(),)).fetchone()
        conn.close()
        if row and check_password_hash(row["password_hash"], request.form["password"]):
            session.clear()
            session["user_id"] = row["id"]
            session.permanent = True                    # לזכור את ההתחברות 30 יום
            next_page = request.args.get("next", "")
            # מפנים רק לדף באתר שלנו (ולא לאתר אחר שמישהו הכניס לקישור)
            return redirect(next_page if next_page.startswith("/") and not next_page.startswith("//") else url_for("home"))
        error = "שם המשתמש או הסיסמה לא נכונים"
    return render_template("login.html", error=error)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_place():
    if request.method == "POST":
        data, error = read_form()
        if error:
            return form_page(request.form, error)   # מחזירים את הטופס עם מה שכבר הוקלד

        conn = get_db()
        cur = conn.execute("""
            INSERT INTO places (name, type, lat, lng, description, instagram,
                                parking, crowded, walk_minutes, visited, directions)
            VALUES (:name, :type, :lat, :lng, :description, :instagram,
                    :parking, :crowded, :walk_minutes, :visited, :directions)
        """, data)
        save_media_files(conn, cur.lastrowid)   # lastrowid = ה-id של המקום החדש
        conn.commit()
        conn.close()
        return redirect(url_for("home"))

    # הוספה מתוך "הצעות באזור": השם, הסוג והמיקום מגיעים מוכנים בכתובת
    prefill = {key: request.args.get(key, "") for key in ("name", "type", "location")}
    return form_page(prefill)


@app.route("/edit/<int:place_id>", methods=["GET", "POST"])
@login_required
def edit_place(place_id):
    place = get_place(place_id)
    if place is None:
        return "המקום לא נמצא", 404

    if request.method == "POST":
        data, error = read_form()
        if error:
            return form_page(request.form, error, editing=True, place_id=place_id)
        data["id"] = place_id

        conn = get_db()
        conn.execute("""
            UPDATE places
            SET name = :name, type = :type, lat = :lat, lng = :lng,
                description = :description, instagram = :instagram,
                parking = :parking, crowded = :crowded,
                walk_minutes = :walk_minutes, visited = :visited,
                directions = :directions
            WHERE id = :id
        """, data)

        # קבצים שסימנו ב-✕ למחיקה
        for media_id in request.form.getlist("remove_media"):
            row = conn.execute("SELECT filename FROM media WHERE id = ? AND place_id = ?",
                               (media_id, place_id)).fetchone()
            if row:
                delete_file(row["filename"])
                conn.execute("DELETE FROM media WHERE id = ?", (media_id,))

        save_media_files(conn, place_id)
        conn.commit()
        conn.close()
        return redirect(url_for("home"))

    place["location"] = f"{place['lat']}, {place['lng']}" if place["lat"] is not None else ""
    return form_page(place, editing=True, place_id=place_id)


@app.route("/directions/<int:place_id>")
def directions(place_id):
    place = get_place(place_id)
    if place is None:
        return "המקום לא נמצא", 404
    return render_template("directions.html", place=place, media=get_media(place_id, "directions"))


@app.route("/delete/<int:place_id>", methods=["POST"])
@login_required
def delete_place(place_id):
    place = get_place(place_id)
    if place is None:
        return "המקום לא נמצא", 404

    conn = get_db()
    # מוחקים את כל הקבצים של המקום (הגלריה + הדרך), ואת התמונה הישנה אם נשארה
    delete_file(place["image"])
    for row in conn.execute("SELECT filename FROM media WHERE place_id = ?", (place_id,)).fetchall():
        delete_file(row["filename"])
    conn.execute("DELETE FROM media WHERE place_id = ?", (place_id,))
    conn.execute("DELETE FROM places WHERE id = ?", (place_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("home"))


# ---------- ניהול עורכים (רק למנהלת) ----------

@app.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    message, error = None, None
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        if not username or len(password) < 6:
            error = "צריך שם משתמש וסיסמה של לפחות 6 תווים"
        else:
            conn = get_db()
            try:
                conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                             (username, generate_password_hash(password)))
                conn.commit()
                message = f"{username} נוסף/ה. שלחי לו/ה את שם המשתמש והסיסמה."
            except sqlite3.IntegrityError:        # UNIQUE - כבר יש משתמש בשם הזה
                error = f"כבר יש משתמש בשם {username}"
            conn.close()

    conn = get_db()
    all_users = [dict(r) for r in conn.execute("SELECT id, username, is_admin FROM users ORDER BY is_admin DESC, id")]
    conn.close()
    return render_template("users.html", users=all_users, message=message, error=error)


@app.route("/users/delete/<int:user_id>", methods=["POST"])
@admin_required
def delete_user(user_id):
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id = ? AND is_admin = 0", (user_id,))   # את המנהלת אי אפשר למחוק
    conn.commit()
    conn.close()
    return redirect(url_for("users"))


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0")