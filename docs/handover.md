# Handover

**What this is.** A Django app (`accounts`, `assets`, `tickets`, `audit`, `core`) on MySQL or TiDB. Start
with the README, then `tickets/services.py`, which holds the workflow.

| To | Do |
| --- | --- |
| Add a person | Settings > Accounts. Interns need the date their access ends |
| Someone leaves | Clear "Active" or let the end date pass. Accounts are never deleted |
| Add a category, room or asset type | Settings |
| Forgotten password | Settings > Accounts > New password |
| No officer can sign in | `USE_ADMIN_DB=1 python manage.py createsuperuser` |
| Change the database | Edit models, `makemigrations`, then `migrate` and `secure_database` as administrator |
| Change who may do what | `docs/permissions.csv` **and** `accounts/policy.py`; the tests fail if they differ |
| Back up MySQL | `docker compose exec db mysqldump -uroot -p ict > backup.sql` |

**Before real use:** it holds sample data only. You would need backups that are tested by restoring them,
a limit on sign-in attempts, a decision on how long reporter details are kept, and permission from whoever
owns the data.

**Moving to a campus computer:** replace the `web` command in `compose.yaml` with a production server such
as gunicorn, set `DEBUG=0`, `ALLOWED_HOSTS`, new passwords and HTTPS, and leave out `seed_demo`.

**Known limits.** Past fixes are found by words, not meaning. Names typed into free text are not removed.
The secrets filter catches common patterns only. The database administrator can still alter history.
