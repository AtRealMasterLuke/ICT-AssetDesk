# Deploying to Vercel with TiDB Cloud Starter

Both are free for this use. Enter every password yourself; none belongs in the repository.

## 1. Database

1. Create a TiDB Cloud account. Choose **Starter**, MySQL-compatible, in the region nearest the one your
   Vercel functions run in. Do not add a card or set a spending limit.
2. In **Connect**, note the host, the user prefix (such as `abc123`) and generate a password.
3. On your computer, create `.env.tidb` (already ignored by Git):

   ```
   USE_ADMIN_DB=1
   SECRET_KEY=anything-for-these-commands
   ADMIN_DATABASE_URL=mysql://abc123.root:ADMIN_PASSWORD@HOST:4000/ict?ssl=true
   APP_DB_PASSWORD=a-different-long-password
   DEMO_PASSWORD=the-password-reviewers-will-use
   ```

   Passwords with symbols must be URL-encoded inside an address.
4. Create an **empty** database called `ict` in the TiDB SQL editor: `CREATE DATABASE ict;`
5. Create the tables, restrict the app's user and add the sample data:

   ```bash
   docker compose run --rm --no-deps --env-from-file .env.tidb web python manage.py migrate
   docker compose run --rm --no-deps --env-from-file .env.tidb web python manage.py secure_database --app-user abc123.ictapp
   docker compose run --rm --no-deps --env-from-file .env.tidb web python manage.py seed_demo
   ```

   TiDB listens on port 4000. Some networks, such as campus ones, block it: if the commands time out,
   run them over a phone hotspot. Vercel is not affected.

   If `migrate` cannot switch on `tidb_enable_check_constraint`, or `secure_database` says a rule is not
   enforced, stop: that means Starter does not allow it and the database choice needs another look.

## 2. App

1. In Vercel, import the GitHub repository. Django is detected; leave the build settings alone.
2. Add environment variables for Production:

   | Name | Value |
   | --- | --- |
   | `SECRET_KEY` | A new long random value |
   | `DATABASE_URL` | `mysql://abc123.ictapp:APP_DB_PASSWORD@HOST:4000/ict?ssl=true` |

   Do **not** add the administrator address.
3. Deploy, open the `vercel.app` address in a private window, and sign in as each sample user.

## Later changes

Run `migrate` and then `secure_database` again **before** deploying code that needs them. To restore the
demo, run `seed_demo --reset` the same way.
