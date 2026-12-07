# Surface

*Never dive alone.* Surface is a social app for freedivers to find dive buddies. It has profiles with certifications, a dive log, a feed, buddy requests, events, direct messages and email notifications.

- **Backend:** Django 6.0 (`surface/` project, `api/` app). It uses its own `User` model and HMAC bearer tokens, not `django.contrib.auth`.
- **Frontend:** static HTML and JS in `public/`, served by Django (`api.views.serve_public`).
- **Database:** SQLite (`db.sqlite3`) in local development. MySQL in production, read from the file `DB_CREDENTIALS_FILE` points to.

## Local development

Requires Python 3.12 or newer.

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt   # mysqlclient needs MySQL client headers; skip it locally if it fails
export DJANGO_DEBUG=true          # required locally: with DEBUG off the app demands secrets and MySQL
python manage.py migrate
python manage.py seed             # optional demo data, local only
python manage.py test api
python manage.py runserver
```

Open http://127.0.0.1:8000.

## Configuration

All settings come from environment variables. See `.env.example` for the full list.

| Variable | Purpose |
|---|---|
| `DJANGO_DEBUG` | `true` only for local development. Defaults to off. |
| `DJANGO_SECRET_KEY` | Django secret key. Required when DEBUG is off. |
| `SURFACE_TOKEN_SECRET` | Signs login tokens. Required when DEBUG is off. Changing it logs everyone out. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated. Defaults to `surface.pythonanywhere.com,www.surfacedive.app`. |
| `DB_CREDENTIALS_FILE` | Path to the MySQL credentials JSON (format in `db_credentials.json.example`). |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` | SMTP for notification emails. Without `EMAIL_HOST`, emails print to the console. |

With DEBUG off, the app refuses to start if a secret or the MySQL credentials are missing. That is intended.

## Deploying to PythonAnywhere

### 0. Check before you start

- **MySQL needs a paid account.** Free accounts created after 15 January 2026 (8 January on the EU system) have no MySQL.
- **MySQL version.** Django is pinned to 6.0, which needs MySQL 8.0.11 or newer. Check the server version on the Databases tab. Moving to Django 6.1 later needs MySQL 8.4, which PythonAnywhere offers on its US system if you email support@pythonanywhere.com.

### 1. Get the code onto PythonAnywhere

In a PythonAnywhere Bash console:

```bash
git clone <your-repo-url> ~/surface
cd ~/surface
```

### 2. Create a virtualenv

```bash
mkvirtualenv surface --python=python3.13
pip install -r requirements.txt
```

### 3. Create the MySQL database

1. On the **Databases** tab, set a MySQL password and create a database called `surface`. PythonAnywhere names it `<username>$surface`.
2. Put the credentials **outside** the project folder, so they can never be served or committed. Copy `HOST` from the Databases tab.

```bash
cp ~/surface/db_credentials.json.example ~/db_credentials.json
nano ~/db_credentials.json
chmod 600 ~/db_credentials.json
```

### 4. Create the secrets file

Also outside the project folder:

```bash
cp ~/surface/.env.example ~/.surface.env
nano ~/.surface.env    # fill in both secrets and DB_CREDENTIALS_FILE=/home/<username>/db_credentials.json
chmod 600 ~/.surface.env
```

Generate each secret with `python -c "import secrets; print(secrets.token_urlsafe(50))"`. Use new values: the old fallback keys were in the source code and are public.

### 5. Migrate and collect static files

```bash
set -a; source ~/.surface.env; set +a
python manage.py migrate
python manage.py seed_spots
python manage.py collectstatic --noinput
```

`seed_spots` adds the public dive spots for Nearby. Do not run `seed` or `seed_spots --demo` in production. They create demo accounts whose password is `password`.

### 6. Create the web app

1. On the **Web** tab, click **Add a new web app** and choose **Manual configuration** (not "Django") with the same Python version as the virtualenv.
2. Set **Virtualenv** to `/home/<username>/.virtualenvs/surface`.
3. Set **Source code** to `/home/<username>/surface`.
4. Under **Static files**, add URL `/static/` → `/home/<username>/surface/staticfiles` (Django admin assets).
5. Turn on **Force HTTPS**. Production cookies are marked secure.

### 7. Edit the WSGI file

Open the WSGI configuration file linked on the Web tab and replace its contents with:

```python
import os
import sys

path = '/home/<username>/surface'
if path not in sys.path:
    sys.path.insert(0, path)

# Load secrets from ~/.surface.env (web apps don't read .bashrc)
with open('/home/<username>/.surface.env') as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip())

os.environ['DJANGO_SETTINGS_MODULE'] = 'surface.settings'

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

### 8. Hosts and reload

- If your PythonAnywhere username isn't `surface`, set `DJANGO_ALLOWED_HOSTS=<username>.pythonanywhere.com,...` in `~/.surface.env`.
- A custom domain needs a paid account and a CNAME from `www.surfacedive.app` to the value shown on the Web tab.
- Click **Reload**. If it fails, check the error log linked on the Web tab. Request errors are logged there too.

### Updating

Uploaded avatars live in `public/avatars/`, which git ignores and the database doesn't hold. Back that folder up now and then (for example `cp -r ~/surface/public/avatars ~/avatars-backup`).

```bash
cd ~/surface && workon surface
set -a; source ~/.surface.env; set +a
git pull
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
```

Then click **Reload** on the Web tab.
