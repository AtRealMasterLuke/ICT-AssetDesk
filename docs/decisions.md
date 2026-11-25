# Decisions

## What was checked, and what it changed

Checked in November 2026 against official pages unless marked.

| Claim | Finding | Effect |
| --- | --- | --- |
| Django 5.2 is a long-term release | [Supported to April 2028](https://www.djangoproject.com/download/) on Python 3.10 to 3.14 | Used |
| Vercel runs Django | [Detected from `manage.py`](https://vercel.com/docs/frameworks/full-stack/django); it runs `collectstatic` | No `vercel.json` needed |
| Vercel runs our Python | [3.12 to 3.14 only](https://vercel.com/docs/functions/runtimes/python) | Built and tested on 3.12 |
| MySQL 8.0 is current | [Ended April 2026](https://endoflife.date/mysql) (third-party page) | MySQL 8.4 LTS |
| TiDB Starter is free | [No card; charged only if a spending limit is set](https://docs.pingcap.com/tidbcloud/select-cluster-tier/) | Used for hosting |
| TiDB enforces CHECK constraints | [Off by default](https://docs.pingcap.com/tidb/stable/constraints/) | Switched on before migrating, then proven |
| `mysqlclient` installs on Vercel | [No Linux wheels](https://pypi.org/project/mysqlclient/#files) | PyMySQL |

## What testing on TiDB found

A small trial passed. The full schema did not, and each failure was silent or misleading:

1. **Foreign keys.** TiDB cannot add a column and its foreign key in one statement.
2. **Missing rules.** TiDB reports itself as MySQL 8.0.11, so Django assumed it had no CHECK
   constraints and left most of them out without a warning.
3. **Letter case.** TiDB compares text case-sensitively by default, which breaks searching.

`config/mysql_tidb` fixes all three in a few lines. `secure_database` now refuses to finish if any
rule the code declares is missing from the database. The `django-tidb` package was not needed.

**Not proven:** a live TiDB Cloud Starter database. The tests run on TiDB 8.5 in a container.

## Choices

- **History the app cannot change.** The web app signs in to the database as a user that may only add
  to history, move and audit tables. Someone with the administrator password still could change them.
- **Reporter details have no history.** An append-only history would keep names for ever, so they live
  in their own table and only the fact of a change is audited. Names typed into free text are not
  found or removed.
- **Word matching for past fixes.** Rare words count for more, and common synonyms are merged. It needs
  no search service and works the same on both databases. It does not understand meaning.
- **Fault fields on the ticket.** One wide table lets the database itself refuse a resolved incident
  with no cause or fix.
- **Ideas from other tools.** From Snipe-IT, assets with statuses instead of deletion; from GLPI, linking
  tickets, problems and changes to assets. Based on general knowledge of both, not a full comparison.

## Threats to the password reset flow (STRIDE)

The log never touches AD or Google. It records that a reset happened.

| Threat | Example | What is done | What remains |
| --- | --- | --- | --- |
| Spoofing | Someone claims another student's account | Identity check required; a registration number alone needs a note | Staff must really look at the card |
| Tampering | A log entry is edited afterwards | History is append-only | Database administrator |
| Repudiation | "I did not do that reset" | Individual logins; captured by and time set by the server | Shared logins elsewhere |
| Information disclosure | A password or name leaks | Passwords refused in notes; viewers see no reporter; details expire | Unusual wording can pass the filter |
| Denial of service | The log is unreachable in an outage | Reported time can be entered later | A hosted copy needs the internet |
| Elevation of privilege | An intern acts as the officer, or after leaving | Server-side roles; accounts end on a date | Weak passwords; there is no sign-in rate limit |
