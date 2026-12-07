import json
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def _env_list(name, default):
    raw = os.environ.get(name)
    return [x.strip() for x in raw.split(',') if x.strip()] if raw else default


# Off unless explicitly turned on. Local dev: export DJANGO_DEBUG=true
DEBUG = _env_bool('DJANGO_DEBUG')


def _secret(name, dev_fallback):
    value = os.environ.get(name, '')
    if value:
        return value
    if DEBUG:
        return dev_fallback
    raise ImproperlyConfigured(f'{name} must be set when DJANGO_DEBUG is off.')


SECRET_KEY = _secret('DJANGO_SECRET_KEY', 'insecure-dev-only-django-key')
# Signs the app's bearer tokens (api/auth.py). Changing it logs everyone out.
SURFACE_TOKEN_SECRET = _secret('SURFACE_TOKEN_SECRET', 'insecure-dev-only-token-key')

ALLOWED_HOSTS = _env_list(
    'DJANGO_ALLOWED_HOSTS',
    ['127.0.0.1', 'localhost'] if DEBUG else ['surface.pythonanywhere.com', 'www.surfacedive.app'],
)
CSRF_TRUSTED_ORIGINS = [f'https://{h}' for h in ALLOWED_HOSTS if h not in ('127.0.0.1', 'localhost')]
APPEND_SLASH = False

if not DEBUG:
    # Enable "Force HTTPS" on the PythonAnywhere Web tab; these keep cookies off plain HTTP.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'

EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
if EMAIL_HOST:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
    EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
    EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
    EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'true').lower() != 'false'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'Surface <noreply@surface.app>')
# Where new user reports are emailed (optional; they're always in the admin).
SURFACE_REPORTS_EMAIL = os.environ.get('SURFACE_REPORTS_EMAIL', '')

# Request header that holds the visitor's real IP address when the app runs
# behind a proxy, in request.META form (e.g. HTTP_X_REAL_IP). Empty means
# REMOTE_ADDR. Only set it if the proxy always sets that header, or visitors
# could fake their address. Used to rate-limit password reset requests.
SURFACE_CLIENT_IP_HEADER = os.environ.get('SURFACE_CLIENT_IP_HEADER', '')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'api',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',  # protects /admin; API views are csrf_exempt
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

ROOT_URLCONF = 'surface.urls'
WSGI_APPLICATION = 'surface.wsgi.application'

# Database: MySQL when the credentials file is present (production),
# sqlite otherwise (local development only). See db_credentials.json.example.
# Keep the real file outside the project folder and point DB_CREDENTIALS_FILE at it.
DB_CREDENTIALS_FILE = Path(os.environ.get('DB_CREDENTIALS_FILE', BASE_DIR / 'db_credentials.json'))

if DB_CREDENTIALS_FILE.exists():
    with open(DB_CREDENTIALS_FILE) as f:
        _db_credentials = json.load(f)
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': _db_credentials['NAME'],
            'USER': _db_credentials['USER'],
            'PASSWORD': _db_credentials['PASSWORD'],
            'HOST': _db_credentials['HOST'],
            'PORT': _db_credentials.get('PORT', ''),
            'OPTIONS': {
                'charset': 'utf8mb4',
                'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
elif not DEBUG:
    raise ImproperlyConfigured(f'No database credentials at {DB_CREDENTIALS_FILE}; refusing to fall back to sqlite in production.')
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            'OPTIONS': {'init_command': 'PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;'},
        }
    }

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# With DEBUG off, Django drops request tracebacks unless ADMINS is set.
# Send them to stderr, which PythonAnywhere writes to the web app's error log.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'loggers': {'django.request': {'handlers': ['console'], 'level': 'ERROR', 'propagate': False}},
}
