# Maayan's Map – Trip Planning Web App

A Hebrew web app for discovering and planning day trips in Israel: springs, viewpoints, beaches, trails and streams, all on one interactive map.

**Live site:** https://maayan.pythonanywhere.com

![Maayan's Map](docs/screenshot.jpg)

## Features

- **Interactive map** of saved places, with photo pins, filtering by type (springs, viewpoints, beaches, trails, streams) and by visited / not visited
- **"What's around"** – pick a point on the map or use your GPS location, choose a radius (5–50 km), and see saved places nearby plus new suggestions from OpenStreetMap
- **Trip planner** – add stops to a trip, auto-order them with a nearest-neighbor route, see the total distance, and open the whole route in Google Maps with all stops as waypoints
- **Place pages** – description, parking, crowding, walking time, a photo/video gallery and step-by-step directions with media
- **User accounts with roles** – guests can browse; logged-in editors can add, edit and delete places; an admin manages editors
- **Media uploads** – images are automatically resized and compressed on upload; file type and size are validated
- **WhatsApp import** – a script that parses an exported WhatsApp chat, extracts Google Maps / Waze locations, detects duplicates and imports them after manual review

## Tech Stack

| Layer | Technologies |
|-------|--------------|
| Backend | Python, Flask, SQLite |
| Frontend | HTML, CSS, JavaScript, Leaflet |
| Data | OpenStreetMap (Overpass API), Google Maps links |
| Images | Pillow |
| Testing / CI | pytest, GitHub Actions |
| Hosting | PythonAnywhere |

## Security

- Passwords are stored as salted hashes (Werkzeug), never in plain text
- All SQL queries are parameterized (tested against SQL injection)
- Login redirects are restricted to this site (no open redirects)
- The session secret key is generated on the server and kept out of the repository
- Role checks on every protected route (`login_required` / `admin_required` decorators)

## Project Structure

```
app.py                  # Flask app: routes, auth, uploads, database access
templates/              # Jinja2 HTML pages (map, add/edit place, directions, login, users)
static/                 # CSS and the OpenStreetMap places file
tests/                  # pytest test suite
init_db.py              # Creates the database from places.csv
update_db*.py           # Database migrations (directions, gallery, users)
update_osm_places.py    # Downloads places in Israel from OpenStreetMap
import_whatsapp.py      # Imports places from an exported WhatsApp chat
```

## Running Locally

```bash
pip install -r requirements.txt
python init_db.py
python update_db.py
python update_db_directions.py
python update_db_gallery.py
python update_db_online.py    # creates the admin user
python app.py
```

Then open http://localhost:5000

## Tests

```bash
pip install pytest
pytest -v
```

The test suite covers location parsing, permissions (guest / editor / admin), login security, file uploads and image compression. Tests run automatically on every push via GitHub Actions.

---

Map data © OpenStreetMap contributors (ODbL).
