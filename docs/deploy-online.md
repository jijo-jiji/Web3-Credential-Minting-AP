# Putting the app online

The app runs online as three parts, apart from the landing page and the prototype's own backend:

| Part | Where | Set up from |
|---|---|---|
| Database | Neon, project `immutal-app` (any Postgres that keeps its data works) | its direct connection address |
| Backend | Render: https://immutal-app-api.onrender.com | `render.yaml` |
| Web app | Vercel: https://immutal-app.vercel.app | `frontend/`, with `frontend/vercel.json` |

Render's own free Postgres is deleted about a month after it's made, and its free servers lose their
local files at every restart. That's why the database is separate and `DATABASE_URL` is needed.

## Steps

1. Database: create a project in Singapore. Copy the **direct** address, not the pooled one.
2. Render: New > Blueprint > this repository > the branch in `render.yaml`. Fill in:
   - `DATABASE_URL`: the database's address
   - `ALLOWED_HOSTS`: the backend's host, without `https://`
   - `CSRF_TRUSTED_ORIGINS`: the web app's address, then the backend's (for `/admin/`), with a comma between
   - `DJANGO_SUPERUSER_USERNAME` and `DJANGO_SUPERUSER_PASSWORD`: the admin login. Remove the password after the first deploy.
3. Vercel, in `frontend/`: set `DJANGO_API_URL` to the backend's address **before** building (the
   address goes into the build), then run `npx vercel deploy --prod`. The project isn't linked to
   GitHub, because `main` has no `frontend/` yet: deploy again by hand after a change.
4. Logins: add users in `/admin/` with their company and role. `seed_demo` refuses to run online,
   because its password is public.

## Only one server may seal

The contract takes one seal per date, for ever. `SEALER_PRIVATE_KEY` is left out online so that the
demo laptop stays the only sealer. Online, a new import stays Pending Seal.

## Showing the laptop's sealed data online

Copies the records and seals, without any logins, into an empty online database:

```
python manage.py dumpdata coldchain.company coldchain.product coldchain.datalogger coldchain.seal coldchain.record -o sealed.json
python manage.py loaddata sealed.json       # with DATABASE_URL set to the online database
python manage.py check_day --date 2026-12-27 # should say Complete
```

`sealed.json` holds the records' salts: don't commit it, and delete it afterwards.

A free Render server sleeps after 15 minutes and takes about a minute to wake up. Changes on the
branch go live only when you press Manual Deploy.
