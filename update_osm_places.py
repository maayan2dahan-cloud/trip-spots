"""
מוריד מ-OpenStreetMap את כל המעיינות, התצפיות, החופים והמפלים בישראל (שיש להם שם),
ושומר אותם בקובץ static/osm_places.json. מהקובץ הזה האתר לוקח את "הצעות חדשות באזור".

מריצים פעם אחת (ואפשר שוב מדי פעם, כדי לקבל מקומות שנוספו למאגר):
    python update_osm_places.py
ואז עושים commit ו-push לקובץ static/osm_places.json, ו-git pull בשרת.
"""
import json
import os
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT = os.path.join(BASE_DIR, "static", "osm_places.json")

# מלבן שמקיף את ישראל: דרום, מערב, צפון, מזרח
BBOX = "29.45,34.2,33.35,35.95"

# כל סוג אצלנו = תגית מסוימת במאגר
QUERIES = {
    "מעיין":  'nwr["natural"="spring"]',
    "תצפית":  'nwr["tourism"="viewpoint"]',
    "חוף ים": 'nwr["natural"="beach"]',
    "נחל":    'nwr["waterway"="waterfall"]',
}

# כמה שרתים של אותו מאגר. אם אחד עמוס או מסרב - עוברים לבא
SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
ROUNDS = 3            # כמה סבבים לנסות את כל השרתים
WAIT_SECONDS = 20     # כמה לחכות בין סבב לסבב

# השרתים מסרבים לבקשות שלא אומרות מי שולח אותן (שגיאה 406), אז מציגים את עצמנו
HEADERS = {"User-Agent": "MaayansMap/1.0 (personal trip map; https://maayan.pythonanywhere.com)"}


def osm_type(tags):
    if tags.get("natural") == "spring":
        return "מעיין"
    if tags.get("tourism") == "viewpoint":
        return "תצפית"
    if tags.get("natural") == "beach":
        return "חוף ים"
    if tags.get("waterway") == "waterfall":
        return "נחל"
    return "אחר"


def ask(server, query):
    """שולחת שאילתה לשרת אחד ומחזירה את המקומות. אם התשובה לא תקינה - זורקת שגיאה עם ההסבר"""
    body = urllib.parse.urlencode({"data": query}).encode()
    request = urllib.request.Request(server, data=body, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=120) as response:
        text = response.read().decode("utf-8", errors="replace")
    try:
        return json.loads(text)["elements"]
    except ValueError:
        # השרת החזיר משהו שהוא לא JSON (בדרך כלל דף שגיאה) - מראים את ההתחלה שלו
        raise RuntimeError("תשובה לא תקינה: " + " ".join(text.split())[:150])


def download_type(type_name, osm_filter):
    """מורידה סוג אחד (למשל כל המעיינות). שאילתה קטנה לכל סוג = פחות עומס על השרת"""
    query = f'[out:json][timeout:90];{osm_filter}["name"]({BBOX});out center tags;'
    for round_number in range(1, ROUNDS + 1):
        for server in SERVERS:
            try:
                elements = ask(server, query)
                print(f"   {type_name}: {len(elements)} ✓  ({server.split('/')[2]})")
                return elements
            except Exception as err:
                print(f"   {type_name}: {server.split('/')[2]} לא הצליח - {err}")
        if round_number < ROUNDS:
            print(f"   מחכה {WAIT_SECONDS} שניות ומנסה שוב...")
            time.sleep(WAIT_SECONDS)
    return None


def download():
    elements, failed = [], []
    for type_name, osm_filter in QUERIES.items():
        print(f"מוריד {type_name}...")
        result = download_type(type_name, osm_filter)
        if result is None:
            failed.append(type_name)
        else:
            elements += result
    if failed and not elements:
        raise SystemExit("אף שרת לא ענה. נסי שוב בעוד כמה דקות.")
    if failed:
        print(f"⚠ לא הצלחתי להוריד: {', '.join(failed)}. אפשר להריץ שוב אחר כך.")
    return elements, failed


def main():
    elements, failed = download()
    places = []
    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name:he") or tags.get("name")
        lat = el.get("lat") or el.get("center", {}).get("lat")    # שטח (כמו חוף) - לוקחים את המרכז
        lng = el.get("lon") or el.get("center", {}).get("lon")
        if name and lat and lng:
            places.append([name, osm_type(tags), round(lat, 5), round(lng, 5)])

    # סוג שלא הצליח לרדת הפעם - שומרים את מה שכבר היה לו בקובץ הקודם
    if failed and os.path.exists(OUTPUT):
        with open(OUTPUT, encoding="utf-8") as f:
            places += [p for p in json.load(f)["places"] if p[1] in failed]

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"source": "© OpenStreetMap contributors (ODbL)", "places": places},
                  f, ensure_ascii=False, separators=(",", ":"))

    counts = {t: sum(1 for p in places if p[1] == t) for t in QUERIES}
    print(f"נשמרו {len(places)} מקומות: {counts}")


if __name__ == "__main__":
    main()
