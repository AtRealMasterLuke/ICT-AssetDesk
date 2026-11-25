# ICT Service Log

An ICT asset register and service log for a university campus, built around one outcome:

> **When a fault comes back, someone who wasn't there finds what fixed it in under 60 seconds.**

It is a personal learning project. It is not an official University of Nairobi system, and every
person, asset and ticket in it is invented.

![Searching for a fault shows the cause and the fix that worked](docs/screenshots/home.png)

## What it does

| Requirement | Where to see it | Who can use it |
| --- | --- | --- |
| Asset register: tag, serial, type, faculty, floor, room, status, entered by and when | **Assets** | ICT officer edits, everyone views |
| Assets are never deleted: retire with a reason, keep every room move | An asset's **Retire** and **Move** | ICT officer |
| Log requests from students, teaching and non-teaching staff | **Log a ticket** | ICT officer, interns |
| Who reported it, who captured it and when, when and how it was resolved | Any ticket's **Record** panel | Reporter details hidden from viewers |
| Incidents, service requests, changes, preventive maintenance, event support | The ticket **Category** list | Categories edited in **Settings** by the ICT officer |
| A fault needs its spread, evidence, cause, fix, test and kind before it is resolved | An open incident's **Diagnosis and fix** | ICT officer, interns |
| Past faults and fixes appear while typing a symptom | **Home**, **Log a ticket**, any open incident | Everyone can search |
| One form for AD and school email password resets, with an identity check | **Password reset** | ICT officer, interns |
| Escalation to main ICT, with people on site and waiting time counted apart | **Escalate to Chiromo** on an open ticket | ICT officer, interns |
| Reports of one outage linked to a main incident; repeats linked to the earlier fault | **Another report of**, **It has come back** | ICT officer, interns |
| Roles enforced on the server; intern accounts end on a date | **Settings > Accounts** | ICT officer |
| Reporter details removed after a set period | **Settings > Reporter details** | ICT officer |

**Extras:** QR labels that open an asset's fault history, a history the app's own database user
cannot alter, refusal of passwords and router configuration pasted into notes, CSV export without
personal details, dark mode and a phone layout.

| | |
| --- | --- |
| ![Logging a ticket with past fixes beside it](docs/screenshots/log-ticket.png) | ![A resolved ticket with its diagnosis and escalation](docs/screenshots/ticket.png) |
| ![The audit page](docs/screenshots/audit.png) | ![The asset register](docs/screenshots/assets.png) |

## Run it

You need [Docker](https://docs.docker.com/get-docker/). Then:

```bash
git clone https://github.com/AtRealMasterLuke/ICT-Service-Log.git
cd ICT-Service-Log
cp .env.example .env
docker compose up --build
```

Open <http://localhost:8000>. The sample logins are `officer`, `intern`, `intern2` and `viewer`; their
password is `DEMO_PASSWORD` in your `.env`. MySQL is on port **3307**, so it does not clash with one
you already run.

| To do this | Run |
| --- | --- |
| Run the tests on MySQL 8.4 | `docker compose run --rm test` |
| Run the tests on TiDB 8.5 | `docker compose run --rm test-tidb` |
| Check style | `docker compose run --rm --no-deps web ruff check .` |
| Restore the sample data | `docker compose run --rm setup python manage.py seed_demo --reset` |

Putting it online is described in [docs/deploy.md](docs/deploy.md).

## How it is built

Django 5.2 LTS, MySQL 8.4 (TiDB when hosted), server-rendered pages with HTMX, and no build step.

| Folder | Holds |
| --- | --- |
| `accounts` | People, roles, and `policy.py`, the only place permissions are decided |
| `assets` | Rooms, asset types, assets and their moves |
| `tickets` | Tickets, resets, escalations; `services.py` is the workflow, `similar.py` finds past fixes |
| `audit` | Reads the history tables |
| `core` | Home, settings, the text filter, database lockdown and sample data |
| `config` | Settings, and a small database backend so one set of migrations runs on MySQL and TiDB |
| `tests` | Permissions, database rules, workflow, privacy and retrieval |

Views check permission, validate a form and call a service. Services hold the rules. The database
repeats the rules that matter most, so a mistake in the code cannot store a bad record.

```mermaid
erDiagram
    ROOM ||--o{ ASSET : holds
    ASSET_TYPE ||--o{ ASSET : describes
    ASSET ||--o{ ASSET_MOVE : "moved in"
    ASSET |o--o{ TICKET : "is about"
    ROOM |o--o{ TICKET : "happened in"
    CATEGORY ||--o{ TICKET : classifies
    TICKET ||--|| REPORTER : "reported by"
    TICKET ||--o| PASSWORD_RESET : "may be"
    TICKET ||--o{ ESCALATION : "sent to Chiromo"
    TICKET |o--o{ TICKET : "another report of"
    TICKET |o--o{ TICKET : "recurrence of"
    USER ||--o{ TICKET : "captures, handles"
    USER }o--o{ ESCALATION : "on site"
```

## More

- [Decisions and what was checked](docs/decisions.md)
- [Evidence: what has and has not been shown to work](docs/evidence.md)
- [Who may do what](docs/permissions.csv), which the tests read
- [Deploying](docs/deploy.md), [handover](docs/handover.md) and [reviewer notes](docs/reviewer-notes.md)

Licensed under the [GPL v3](LICENSE).
