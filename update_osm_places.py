"""
מוריד מ-OpenStreetMap את כל המעיינות, התצפיות, החופים והמפלים בישראל (שיש להם שם),
ושומר אותם בקובץ static/osm_places.json. מהקובץ הזה האתר לוקח את "הצעות חדשות באזור".

מריצים פעם אחת (ואפשר שוב מדי פעם, כדי לקבל מקומות שנוספו למאגר):
    python update_osm_places.py
ואז עושים commit ו-push לקובץ static/osm_places.json, ו-git pull בשרת.
"""
import json
import os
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
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]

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


def download():
    query = "[out:json][timeout:180];(" + "".join(
        f'{f}["name"]({BBOX});' for f in QUERIES.values()) + ");out center tags;"
    body = urllib.parse.urlencode({"data": query}).encode()
    for server in SERVERS:
        print(f"מנסה את {server} ...")
        try:
            request = urllib.request.Request(server, data=body, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=200) as response:
                return json.load(response)["elements"]
        except Exception as err:
            print(f"   לא הצליח: {err}")
    raise SystemExit("אף שרת לא ענה. נסי שוב בעוד כמה דקות.")


def main():
    elements = download()
    places = []
    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name:he") or tags.get("name")
        lat = el.get("lat") or el.get("center", {}).get("lat")    # שטח (כמו חוף) - לוקחים את המרכז
        lng = el.get("lon") or el.get("center", {}).get("lon")
        if name and lat and lng:
            places.append([name, osm_type(tags), round(lat, 5), round(lng, 5)])

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"source": "© OpenStreetMap contributors (ODbL)", "places": places},
                  f, ensure_ascii=False, separators=(",", ":"))

    counts = {t: sum(1 for p in places if p[1] == t) for t in QUERIES}
    print(f"נשמרו {len(places)} מקומות: {counts}")


if __name__ == "__main__":
    main()
