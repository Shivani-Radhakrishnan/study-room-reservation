# Study Room Reservation System (CS 5200, Group 2)

Flask app on Google App Engine, connected to MySQL on the Compute Engine VM `group2phase3sql`.

Live: https://db-group2-513800.uc.r.appspot.com

## Files
- `main.py` - Flask app (homepage and `/health` database check)
- `templates/` - HTML pages
- `app.yaml` - App Engine config (project db-group2-513800, VM 10.138.0.2)
- `sql/dbDDL.sql`, `sql/dbDROP.sql` - Phase 4 schema and drop script
- `SETUP.md` - how it was deployed

## Run locally
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DB_HOST=127.0.0.1 DB_USER=you DB_PASSWORD=yourpw .venv/bin/python main.py
```
The DB password is not in the repo. On App Engine it is read from Secret Manager.

## Deploy (from Cloud Shell)
```
gcloud app deploy app.yaml
```

## Working together
Make a branch for your feature, push it, and open a pull request into `main`.
