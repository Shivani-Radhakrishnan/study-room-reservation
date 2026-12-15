# Study Room Reservation System

Students on campus waste time walking between buildings to find a free study room, and rooms that are booked often sit empty because nobody shows up. This is a web app for **students and campus administrators** built for CS 5200 (Database Management Systems). Students search for free rooms, book them for a group, change or cancel the booking, and check in when they arrive. Administrators manage buildings, rooms and amenities, and can close a room for repairs. When a room is taken, students can join a waitlist, and the database gives a freed room to whoever waited longest. The data lives in MySQL, and the rules that keep it consistent (no double booking, room capacity, status history, waitlist order) are enforced by the database and by transactions in the app.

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
    F -- no --> S["ROLLBACK, show error and 3 ways out:<br/>another room · another time that day · join the waitlist"]
    F -- yes --> U["UPDATE RESERVATION<br/>INSERT NOTIFICATION"]
    U --> W["Old slot freed:<br/>CALL promote_waitlist(...)"] --> K[COMMIT]
```

**Cancelling, and the waitlist** (one transaction inside MySQL):

```mermaid
flowchart LR
    A["CALL cancel_reservation"] --> B["status = cancelled<br/>history row · notification"]
    B --> C["CALL promote_waitlist(room, start, end)"]
    C --> D{"Oldest waiting student<br/>who fits and is free?"}
    D -- no --> K[COMMIT]
    D -- yes --> E["Move their booking there,<br/>or INSERT a new one"]
    E --> T["Trigger writes the new<br/>booking's history row 1"]
    T --> N["Notification:<br/>'A spot opened up'"] --> D
```

A trigger can't do the promotion: MySQL doesn't let a trigger on `RESERVATION` insert into `RESERVATION` (error 1442), so `cancel_reservation` calls the `promote_waitlist` procedure before its `COMMIT`.

**No double booking.** Booking, changing and promoting all lock the room row (`SELECT ... FOR UPDATE`) before checking `room_is_available()`. The **Race test** page (`/race`) shows it live: 20 bookings for the same room and hour at the same instant give 1 saved and 19 refused; the same check without the lock saves all 20.

## Repository Structure

```
study-room-reservation/
  main.py                 Flask app: status page (/), start page (/home), /health, registers the feature blueprints
  db.py                   MySQL connection (DB_* settings, secrets from Secret Manager, campus time zone)
  reservations.py         Search, book, change, cancel, check in, waitlist (rules + routes)
  reports.py              Reports page: the Phase 3/4 queries with filters and their SQL
  race.py                 Race test page: 20 bookings at once, with and without the lock
  admin.py                Administrator pages: pick an admin, create/list/edit/delete rooms and amenities
  templates/
    index.html            Status page with the live database check
    home.html             Start page with links to every feature (/home)
    admin/                Pick an admin, rooms and amenities lists and forms
    reservations/         Shared layout, find a room, my reservations, reservation page
    reports.html          Reports page
    race.html             Race test page
  sql/
    dbDDL.sql             13 tables, indexes, view, function, trigger and 2 procedures
    dbDML.sql             Sample data (7-15 rows per table)
    dbSQL.sql             The Phase 3/4 queries with expected output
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
mysql -u root study_room < sql/dbDML.sql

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
| Search for available rooms | Complete | `search_rooms()`, `/reservations/search` |
| Create a reservation | Complete | `create_reservation()`, locks the room before checking it |
| View a student's reservations | Complete | `reservations.py` (`/reservations/mine`, `/reservations/<id>`) |
| Update a reservation (room, time, group size) | Complete | `update_reservation()`, `/reservations/<id>/update` |
| Cancel a reservation | Complete | `cancel_reservation()` calls the `cancel_reservation` procedure |
| Check in | Complete | `check_in()`, open for the first 15 minutes |
| Administrator CRUD for rooms and amenities, including a real DELETE | Complete | `admin.py`: `/admin/rooms` and `/admin/amenities` (create, list, edit, delete). A room with reservations, closures or waitlist entries can't be deleted (FK, error 1451); deleting an amenity removes it from every room (`ON DELETE CASCADE`) |
| Run the Phase 3/4 queries from the web page and show the results | Complete | `reports.py`, `/reports` (Q7, Q9, Q12-Q15) |
| Error handling: bad time range | Complete | `update_reservation()` |
| Error handling: room capacity | Complete | `update_reservation()`, suggests a bigger free room |
| Error handling: booking conflicts and room closures | Complete | `update_reservation()`, offers another room, another time that day, or the waitlist |
| Waitlist with automatic promotion | Complete | `WAITLIST` table, `promote_waitlist` procedure, `join_waitlist()` |
| No double booking under concurrent requests | Complete | Row locks in every write path; `tests/test_concurrency.py`, live on `/race` |
| Only the owner can change a reservation | Complete | `_load_owned()`, 403 on someone else's page |
| Login | Not started | A "pick a student" page stands in for login (see Known Issues) |
| Database objects: trigger, procedures, function, view | Complete | `sql/dbDDL.sql`: `trg_reservation_initial_history`, `cancel_reservation`, `promote_waitlist`, `room_is_available`, `reservation_details` |

## Testing

**64 tests (pytest)**, run against a real MySQL so the trigger and procedures run too:

- **`tests/test_reservations.py` (33):**
  - update: valid change, end before start, start in the past, zero people, over capacity, double booking, room closed, unknown room, back-to-back booking allowed, someone else's reservation, not booked anymore
  - cancel: status and history, cancelling twice, someone else's reservation, missing reservation
  - check-in: inside the window, too early, too late, twice, someone else's reservation, short bookings
  - free-room suggestions, the SQL log with `START TRANSACTION` / `COMMIT` / `ROLLBACK`, date display past midnight
  - pages: typed values kept after an error, notifications shown, forms hidden after cancelling, 403 for another student
  - other times the same day, nothing fits at all, one-click "Use this"
- **`tests/test_booking.py` (12):** search and create, and every way a new booking is refused
- **`tests/test_waitlist.py` (14):** the first in line gets the slot, groups too big are skipped, several short waits, moving an existing booking, freeing a slot by moving away, joining rules, place in line, pages
- **`tests/test_concurrency.py` (2):** 20 bookings at the same instant on 20 connections: with the lock 1 saved and 19 refused; without it all 20 saved
- **`tests/test_race.py` (3):** the race page gives the same results and deletes its own rows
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
- Promotion doesn't chain: when a waitlisted booking moves, its old slot is not offered to the waitlist again in the same step.
- The race test page can be opened by anyone; it only uses an empty slot (Jan 20, 2027) and deletes its own rows.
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
| Ziyue Wang | **Administrator pages:** pick-an-admin page; create, list, edit and delete for rooms and amenities, with a real DELETE. Errors for duplicate room numbers and amenity names, unknown building, capacity below an active booking, and rooms that still have reservations, closures or waitlist entries.<br>**Navigation:** `/home` start page with links to every feature, and the Admin link in the nav bar. |
| Meixuan Li | **Room search and reservation creation:** Implemented room availability search with time and capacity filters, reservation creation, input validation, conflict prevention using transactions and row-level locking, and booking confirmation notifications. Added 12 automated tests for search and booking.<br>**Sample data and demo preparation:** Updated dbDML.sql with demonstration data, updated check-in reservations on the VM, verified them on the live website, and packaged the final SQL scripts. |
| Shivani Radhakrishnan | **Reservation changes (#1, #2, #10):** update, cancel and check-in, each in one transaction with row locks; ownership checks; errors for bad times, capacity, conflicts and closures, with three ways out (another room, another time that day, the waitlist) and one-click "Use this"; notifications, status history and "Show SQL" on the page.<br>**Waitlist (#11):** `WAITLIST` table, `promote_waitlist` procedure called from `cancel_reservation`, join/leave, place in line, campus time zone on every connection.<br>**No double booking (#9, #12):** `tests/test_concurrency.py` (20 at once) and the live Race test page.<br>**Design and deployment (#3, #7):** page design for all pages, Flask key in Secret Manager, App Engine deploys, VM database fixes.<br>**Repository:** set up this repo, README, PR template and CI. |
| Yuqing Lei | **Reports:** Added `/reports` with Q7, Q9, Q12–Q15, date and threshold validation, result tables and SQL previews. Added Phase 4 queries in `sql/dbSQL.sql`. |

<details>
<summary>Earlier phases</summary>

| Phase | Work |
|---|---|
| Phase 3 | Ziyue installed MySQL on the VM and created the database and users. Shivani deployed the Flask app on App Engine and connected it to MySQL through the VPC connector, firewall rule and Secret Manager. Yuqing wrote the relational algebra. Meixuan set up the GCP project, billing and the report. |
| Phase 4 | Ziyue wrote the tables in `dbDDL.sql`. Shivani wrote the trigger, procedure, function, view and indexes, and `dbDROP.sql`. Meixuan wrote `dbDML.sql`. Yuqing wrote `dbSQL.sql`. |

</details>
