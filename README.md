# ICT Service Log

An ICT asset register and support log for a university campus, built around one outcome:

> **When a fault comes back, someone who wasn't there finds what fixed it in under 60 seconds.**

[![CI](https://github.com/AtRealMasterLuke/ICT-Service-Log/actions/workflows/ci.yml/badge.svg)](https://github.com/AtRealMasterLuke/ICT-Service-Log/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django 5.2 LTS](https://img.shields.io/badge/Django-5.2_LTS-0C4B33?logo=django&logoColor=white)
![MySQL 8.4](https://img.shields.io/badge/MySQL-8.4-4479A1?logo=mysql&logoColor=white)
![License GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-blue)

[About](#-about) • [Screenshots](#-screenshots) • [Features](#-features) • [Quickstart](#-quickstart-with-docker) • [Usage](#-usage) • [Documentation](#-documentation)

## 🌱 About

In a campus ICT office, the same faults keep coming back: a lab's machines stop getting IP addresses,
a printer jams, the internet drops across a floor. Requests arrive at the counter, by phone or on
WhatsApp, and the fix lives in someone's memory. When an intern's attachment ends, it leaves with them.
Equipment moves between rooms with no record of where it went.

ICT Service Log keeps one shared record instead:

- **Every asset**, with its tag, serial number, faculty, floor and room, and every move it makes
- **Every request and fault**, with who reported it, who captured it and when, and how it was resolved
- **Every fix**, written so the next person can use it: what was seen, the cause, the fix, and how it
  was tested
- **Every change**, kept in a history that the app itself cannot edit or delete

When someone types a symptom, past faults that match appear with their cause and fix, before a new
ticket is even logged.

## 📸 Screenshots

**Home:** search past fixes, and see what is open and what is with main ICT.

![Home page with past fixes](docs/screenshots/desktop-home.png)

| Tickets | Audit history |
| --- | --- |
| ![The ticket list](docs/screenshots/desktop-tickets.png) | ![The audit page](docs/screenshots/desktop-audit.png) |

**On a phone**

| Past fixes | A resolved fault | Password reset | A set of equipment |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/phone-home.png" alt="Past fixes on a phone" width="200"> | <img src="docs/screenshots/phone-ticket.png" alt="A resolved ticket on a phone" width="200"> | <img src="docs/screenshots/phone-reset.png" alt="The password reset form on a phone" width="200"> | <img src="docs/screenshots/phone-asset-set.png" alt="A microphone set on a phone" width="200"> |

## ✨ Features

| Requirement | Where to see it | Who can use it |
| --- | --- | --- |
| Asset register: tag, serial, type, faculty, floor, room, status, entered by and when | **Assets** | ICT officer edits, everyone views |
| Floors from Ground and Mezzanine up to Floor 8 | Any room or asset | ICT officer adds rooms |
| Equipment kept as a set, such as a microphone kit or a network cabinet | An asset's **Set** panel | ICT officer |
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

### Roles

| Role | Can do |
| --- | --- |
| **ICT Officer** | Everything: assets, tickets, accounts, categories, rooms and the audit history |
| **ICT Intern** | Log, update, resolve and escalate tickets and password resets; view assets |
| **Viewer** | Search and read tickets and assets, without reporters' names or contacts |

The full table is in [docs/permissions.csv](docs/permissions.csv), and the tests check the app against it.

## 🧰 Technology stack

| Part | Uses |
| --- | --- |
| Web app | Django 5.2 LTS on Python 3.12, with django-simple-history for the audit trail |
| Pages | Server-rendered HTML with HTMX for live search; no build step |
| Database | MySQL 8.4 on your computer, TiDB Cloud Starter when hosted |
| Hosting | Vercel |
| Quality | pytest, Hypothesis, Ruff and gitleaks, run by GitHub Actions on MySQL and TiDB |

## 🛠 Quickstart with Docker

You need [Docker](https://docs.docker.com/get-docker/). Then:

```bash
git clone https://github.com/AtRealMasterLuke/ICT-Service-Log.git
cd ICT-Service-Log
cp .env.example .env
docker compose up --build
```

Open <http://localhost:8000>. The sample logins are `officer`, `intern1`, `intern2` and `viewer`; their
password is `DEMO_PASSWORD` in your `.env`.

This starts:

| Service | What it does | Port |
| --- | --- | --- |
| `db` | MySQL 8.4, with its data kept in a Docker volume | 3307 |
| `setup` | Creates the tables, restricts the app's database user and adds sample data, then stops | |
| `web` | The app, reloading when the code changes | 8000 |

MySQL uses port **3307**, so it does not clash with one you already run.

### Settings

Copy `.env.example` to `.env`. These values only suit your own computer.

| Variable | What it is |
| --- | --- |
| `SECRET_KEY` | Django's secret key. Use a long random value anywhere other than your computer |
| `DEBUG` | `1` shows detailed errors; leave it out when hosted |
| `MYSQL_ROOT_PASSWORD` | The database administrator's password, used only for setup |
| `APP_DB_PASSWORD` | The password of the app's restricted database user |
| `DEMO_PASSWORD` | The password of every sample login |

When hosted, the app reads `DATABASE_URL` instead, as described in [docs/deploy.md](docs/deploy.md).

### Stopping and resetting

```bash
docker compose down        # stop, keep the data
docker compose down -v     # stop and delete the database
```

## 🚀 Usage

1. Sign in as `intern1`, and type a symptom under **What has gone wrong?**
2. If a past fix matches, open it, or press **It has come back** to log a repeat.
3. Otherwise press **Log a ticket**, and add the asset tag if a campus asset is involved.
4. Fill in **Diagnosis and fix** as you work. The ticket resolves only once it is complete.
5. If main ICT is needed, press **Escalate to Chiromo**, then **Back from Chiromo** when they are done.
6. For a password reset, use **Log a password reset**. It opens and resolves in one step.
7. Sign in as `officer` to add assets, move or retire them, manage accounts and read the **Audit** page.

## 👨‍💻 Development

| To do this | Run |
| --- | --- |
| Run the tests on MySQL 8.4 | `docker compose run --rm test` |
| Run the tests on TiDB 8.5 | `docker compose run --rm test-tidb` |
| Check style | `docker compose run --rm --no-deps web ruff check .` |
| Restore the sample data | `docker compose run --rm setup python manage.py seed_demo --reset` |

GitHub Actions runs the tests on both databases, the style check and a secrets scan on every push to
`main` and every pull request.

## 🏗 System design

| Folder | Holds |
| --- | --- |
| `accounts` | People, roles, and `policy.py`, the only place permissions are decided |
| `assets` | Rooms, asset types, assets, sets and their moves |
| `tickets` | Tickets, resets, escalations; `services.py` is the workflow, `similar.py` finds past fixes |
| `audit` | Reads the history tables |
| `core` | Home, settings, the text filter, database lockdown and sample data |
| `config` | Settings, and a small database backend so one set of migrations runs on MySQL and TiDB |
| `tests` | Permissions, database rules, workflow, privacy and retrieval |

Views check permission, validate a form and call a service. Services hold the rules. The database
repeats the rules that matter most, so a mistake in the code cannot store a bad record.

```mermaid
flowchart LR
    Room -->|holds| Asset
    Asset -.->|may have| Ticket
    Category -->|groups| Ticket
    Ticket -->|comes from| Reporter
    Ticket -.->|may be a| Reset[Password reset]
    Ticket -.->|may need| Escalation
```

A dotted line is optional. Also recorded, but not drawn:

- **Assets** have a type, a history of moves between rooms, and may be part of a set.
- **Tickets** can name a room directly, and link to each other: another report of the same outage, or a
  fault that has come back.
- **People** enter assets, capture and handle tickets, and are on site for escalations.

## ☁️ Deployment

The hosted version runs on **Vercel** with a **TiDB Cloud Starter** database, both on free plans. The
steps, from creating the database to setting Vercel's variables, are in [docs/deploy.md](docs/deploy.md).

## 📚 Documentation

- [Decisions and what was checked](docs/decisions.md)
- [Evidence: what has and has not been shown to work](docs/evidence.md)
- [Who may do what](docs/permissions.csv)
- [Deploying](docs/deploy.md), [handover](docs/handover.md) and [reviewer notes](docs/reviewer-notes.md)

## 👤 Author

**Master Luke Otieno** · GitHub: [AtRealMasterLuke](https://github.com/AtRealMasterLuke)

## 📝 License

This project is licensed under the [GPL-3.0](LICENSE).
