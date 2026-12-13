# Study Room Reservation System

Students on campus waste time walking between buildings to find a free study room, and rooms that are booked often sit empty because nobody shows up. This is a web app for **students and campus administrators** built for CS 5200 (Database Management Systems). Students search for free rooms, book them for a group, change or cancel the booking, and check in when they arrive. Administrators manage buildings, rooms and amenities, and can close a room for repairs. The data lives in MySQL, and the rules that keep it consistent (no double booking, room capacity, status history) are enforced by the database and by transactions in the app.

**Live app:** https://db-group2-513800.uc.r.appspot.com (Flask on Google App Engine, MySQL on a Compute Engine VM, project `DB-GROUP2`)

## Team

| Member | GitHub Username | Role |
|---|---|---|
| Ziyue Wang | [@ziywang50](https://github.com/ziywang50) | Database schema (`dbDDL.sql`), MySQL server on the VM, shared app structure, administrator pages for rooms and amenities |
| Meixuan Li | [@qwe1001](https://github.com/qwe1001) | Sample data (`dbDML.sql`), room search, creating and viewing reservations |
| Shivani Radhakrishnan | [@Shivani-Radhakrishnan](https://github.com/Shivani-Radhakrishnan) | App Engine deployment, trigger/procedure/function/view, `dbDROP.sql`, changing, cancelling and checking in to reservations, this repository |
| Yuqing Lei | [@weather2026](https://github.com/weather2026) | Relational algebra, SQL queries (`dbSQL.sql`), query and report pages, final report and slides |

## Architecture

```mermaid
flowchart LR
    user([Student or admin<br/>in a browser]) --> gae
    subgraph gcp[Google Cloud project DB-GROUP2]
        gae["Flask app<br/>App Engine standard<br/>us-central"] -- "Serverless VPC connector<br/>10.8.0.0/28" --> vm
        gae -. DB password .-> sm[(Secret Manager)]
        subgraph vm[Compute Engine VM group2phase3sql]
            mysql[("MySQL 8.4<br/>database study_room")]
        end
    end
```

App Engine reaches the VM's private IP (`10.138.0.2`) through the VPC connector. A firewall rule allows port 3306 only from the connector's range, so MySQL is not open to the internet. The app reads the database password from Secret Manager, so it is never in the code.

**Changing a reservation** (one transaction):

```mermaid
flowchart TB
    A[Student submits new room, time or group size] --> B{"Start before end?<br/>Not in the past?"}
    B -- no --> E[Show error, keep what was typed]
    B -- yes --> C["Lock the reservation and the rooms<br/>SELECT ... FOR UPDATE"]
    C --> D{"Your reservation and still booked?"}
    D -- no --> R[ROLLBACK and show error]
    D -- yes --> F{"Fits the room?<br/>No other booking?<br/>Room not closed?"}
    F -- no --> S["ROLLBACK, show error and<br/>free rooms from room_is_available()"]
    F -- yes --> U["UPDATE RESERVATION<br/>INSERT NOTIFICATION<br/>COMMIT"]
```

## Repository Structure

```
study-room-reservation/
  main.py                 Flask app: homepage, /health, registers the feature blueprints
  db.py                   MySQL connection (reads DB_* settings; password from Secret Manager on App Engine)
  reservations.py         Change, cancel and check in to reservations (rules + routes)
  templates/
    index.html            Homepage with the live database check
    reservations/         Pages for choosing a student, listing reservations and managing one
  sql/
    dbDDL.sql             12 tables, indexes, view, function, trigger and procedure
    dbDROP.sql            Drops every object in dependency order
  tests/                  pytest tests (need a MySQL server you can wipe)
  app.yaml                App Engine config (VM IP, VPC connector, secret name)
  app.yaml.example        Same with placeholders
  SETUP.md                How the GCP side was set up (connector, firewall, secret, deploy)
  .github/                CI workflow and pull request template
```

## Setup and Run

**Prerequisites:** Python 3.10+, MySQL 8.x (local, or access to the VM), Git. For deploying: a Google account with access to `DB-GROUP2`.

```bash
# Clone
git clone https://github.com/Shivani-Radhakrishnan/study-room-reservation.git
cd study-room-reservation

# Install
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt

# Create the database on a local MySQL
mysql -u root -e "CREATE DATABASE study_room"
mysql -u root study_room < sql/dbDDL.sql
mysql -u root study_room < sql/dbDML.sql      # once it is added

# Run the app on http://127.0.0.1:8080
DB_HOST=127.0.0.1 DB_USER=root DB_PASSWORD= DB_NAME=study_room .venv/bin/python main.py
```

**Deploy to App Engine** (from Cloud Shell in `DB-GROUP2`, after merging to `main`):

```bash
git pull
gcloud app deploy app.yaml
```

The database on the VM is changed by hand: SSH into `group2phase3sql`, then `sudo mysql study_room < dbDROP.sql`, `< dbDDL.sql` and `< dbDML.sql`.

## Feature Status

**Complete / Partial / Not started** describe `main`.

| Requirement (Phase 5) | Status | Where to Find It |
|---|---|---|
| Search for available rooms | Not started | Meixuan |
| Create a reservation | Not started | Meixuan |
| View a student's reservations | Complete | `reservations.py` (`/reservations/mine`, `/reservations/<id>`) |
| Update a reservation (room, time, group size) | Complete | `update_reservation()`, `/reservations/<id>/update` |
| Cancel a reservation | Complete | `cancel_reservation()` calls the `cancel_reservation` procedure |
| Check in | Complete | `check_in()`, open for the first 15 minutes |
| Administrator CRUD for rooms and amenities, including a real DELETE | Not started | Ziyue |
| Run the Phase 3/4 queries from the web page and show the results | Not started | Yuqing |
| Error handling: bad time range | Complete | `update_reservation()` |
| Error handling: room capacity | Complete | `update_reservation()`, suggests a bigger free room |
| Error handling: booking conflicts and room closures | Complete | `update_reservation()`, suggests free rooms |
| Only the owner can change a reservation | Complete | `_load_owned()`, 403 on someone else's page |
| Login | Not started | A "pick a student" page stands in for login (see Known Issues) |
| Database objects: trigger, procedure, function, view | Complete | `sql/dbDDL.sql` |

## Testing

- **Reservation rules and pages (pytest), 29 tests** in `tests/test_reservations.py`, run against a real MySQL so the trigger and procedure run too:
  - update: valid change, end before start, start in the past, zero people, over capacity, double booking, room closed, unknown room, back-to-back booking allowed, someone else's reservation, not booked anymore
  - cancel: status and history, cancelling twice, someone else's reservation, missing reservation
  - check-in: inside the window, too early, too late, twice, someone else's reservation, short bookings
  - free-room suggestions, the SQL log with `START TRANSACTION` / `COMMIT` / `ROLLBACK`, date display past midnight
  - pages: typed values kept after an error, notifications shown, forms hidden after cancelling, 403 for another student
- **CI:** GitHub Actions starts MySQL 8.4 and runs the tests on every push and pull request (`.github/workflows/tests.yml`).

```bash
# Tests build and drop a database called study_room_test on this server
TEST_DB_HOST=127.0.0.1 TEST_DB_PORT=3306 TEST_DB_USER=root TEST_DB_PASSWORD= .venv/bin/python -m pytest tests
```

## Known Issues

- There is no login. Students pick who they are on `/reservations/act-as`, so anyone can act as any student. Ownership is still checked on every change.
- Times are stored in campus time (`America/Los_Angeles`, set by `CAMPUS_TZ`), not UTC.
- Changing a reservation's time does not add a status-history row, because the status stays `booked`. The change is recorded as a `reservation_update` notification instead.
- The database on the VM is updated by hand, not by the deploy.
- Running `dbDDL.sql` on its own drops and recreates the tables, so it deletes all data.

## How We Work

1. Pull `main`, then make a branch: `git checkout -b yourname/feature`.
2. Commit, push the branch and open a pull request into `main`. Fill in the template.
3. CI runs the tests. When they pass and your part works, merge your own PR.
4. After merging, redeploy from Cloud Shell (see above).

Never commit passwords or `.env` files.

## Team Contributions (Phase 5)

> Each member checks their own row before submission and adds anything missing.

| Member | Contributions This Phase |
|---|---|
| Ziyue Wang | |
| Meixuan Li | |
| Shivani Radhakrishnan | **Reservation changes (#1, #2):** `reservations.py` with update, cancel and check-in, each in one transaction with row locks; ownership checks; errors for bad times, capacity, conflicts and closures, with free-room suggestions from `room_is_available()`; notifications and status history on the page; a "Show SQL" view of the last action; 29 tests and the CI workflow.<br>**Repository:** set up this repo, README, PR template and CI. |
| Yuqing Lei | **Reports:** Added `/reports` with Q7, Q9, Q12–Q15, date and threshold validation, result tables and SQL previews. Added Phase 4 queries in `sql/dbSQL.sql`. |

<details>
<summary>Earlier phases</summary>

| Phase | Work |
|---|---|
| Phase 3 | Ziyue installed MySQL on the VM and created the database and users. Shivani deployed the Flask app on App Engine and connected it to MySQL through the VPC connector, firewall rule and Secret Manager. Yuqing wrote the relational algebra. Meixuan set up the GCP project, billing and the report. |
| Phase 4 | Ziyue wrote the tables in `dbDDL.sql`. Shivani wrote the trigger, procedure, function, view and indexes, and `dbDROP.sql`. Meixuan wrote `dbDML.sql`. Yuqing wrote `dbSQL.sql`. |

</details>
