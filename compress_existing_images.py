"""
מכווץ את התמונות שכבר הועלו לאתר (בתיקייה static/uploads), כדי לפנות מקום בשרת.
תמונות חדשות מתכווצות לבד בזמן ההעלאה - את הסקריפט הזה מריצים פעם אחת בלבד:
    python compress_existing_images.py

כל קובץ נשאר עם אותו שם ואותו סוג, אז אין צורך לשנות כלום במסד הנתונים.
"""
import os
from PIL import Image, ImageOps

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
MAX_IMAGE_SIDE = 1600
JPEG_QUALITY = 82

before_total = after_total = count = 0
for name in sorted(os.listdir(UPLOAD_FOLDER)):
    path = os.path.join(UPLOAD_FOLDER, name)
    ext = os.path.splitext(name)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        continue                                      # סרטונים ו-GIF - לא נוגעים
    before = os.path.getsize(path)
    try:
        image = ImageOps.exif_transpose(Image.open(path))
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        temp = path + ".tmp"
        if ext in (".jpg", ".jpeg"):
            image.convert("RGB").save(temp, "JPEG", quality=JPEG_QUALITY, optimize=True)
        elif ext == ".png":
            image.save(temp, "PNG", optimize=True)
        else:
            image.save(temp, "WEBP", quality=JPEG_QUALITY)
        if os.path.getsize(temp) < before:
            os.replace(temp, path)                    # הקובץ החדש קטן יותר - מחליפים
        else:
            os.remove(temp)                           # כבר היה קטן - משאירים את המקור
    except Exception as err:
        print(f"דילגתי על {name}: {err}")
        continue
    after = os.path.getsize(path)
    before_total += before
    after_total += after
    count += 1

mb = 1024 * 1024
print(f"עברתי על {count} תמונות: {before_total / mb:.1f}MB ← {after_total / mb:.1f}MB "
      f"(התפנו {(before_total - after_total) / mb:.1f}MB)")
