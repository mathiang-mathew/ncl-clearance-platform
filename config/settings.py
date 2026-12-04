"""
Settings for the clearance platform.

Anything that changes between my laptop and the live server
(secret key, database, email) is read from the .env file.
"""

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Read the values in .env into the app
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("SECRET_KEY", "only-for-local-development")
DEBUG = os.getenv("DEBUG", "False") == "True"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# Branding. To rebrand the platform:
#   1. change these two values here (or set them in .env)
#   2. replace the six image files in static/img/brand/
#   3. change the colours in static/css/brand.css
PLATFORM_NAME = os.getenv("PLATFORM_NAME", "NCL Clearance")      # page titles and emails
PLATFORM_OWNER = os.getenv("PLATFORM_OWNER", "National Carrier Logistics Ltd")


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Our own apps
    "accounts",
    "workspace",
    "billing",
    "team",
    "book",
    "money",
    "documents",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.platform",
            ],
            # Filters every page can use without {% load %}, like {{ amount|money }}
            "builtins": ["accounts.templatetags.money"],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Database
# On a laptop, leave DATABASE_URL empty and we use a simple SQLite file.
# On the server, DATABASE_URL points to PostgreSQL, for example:
# postgres://ncl_user:password@localhost:5432/ncl_clearance
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}"

DATABASES = {
    "default": dj_database_url.parse(DATABASE_URL, conn_max_age=600),
}


# Users log in with their email address (see accounts/models.py)
AUTH_USER_MODEL = "accounts.User"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "workspace:home"
LOGOUT_REDIRECT_URL = "accounts:login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# Language and time. The agencies work on Juba time.
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Juba"
USE_I18N = True
USE_TZ = True


# CSS, JavaScript and icons
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded files like company logos
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Truck documents (scans and photos) are private. They are kept outside the media
# folder, so the web server never hands them out. They only open through the
# Documents pages, after checking the person's company and role.
PRIVATE_FILES_ROOT = Path(os.getenv("PRIVATE_FILES_ROOT") or BASE_DIR / "private_files")
DOCUMENT_MAX_MB = 20     # biggest file allowed
DOCUMENT_MAX_FILES = 20  # most files in one upload

# Edit as grid can send many boxes at once (50 trucks with all their charges).
# The page's JavaScript only sends changed rows, but without it every row is sent.
DATA_UPLOAD_MAX_NUMBER_FIELDS = 10000

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Email
# Locally, emails are printed in the terminal instead of being sent.
# On the server, set EMAIL_HOST and the rest in .env to send real emails.
if os.getenv("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.getenv("EMAIL_HOST")
    EMAIL_PORT = int(os.getenv("EMAIL_PORT", 587))
    EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = True
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", f"{PLATFORM_NAME} <no-reply@localhost>")

# Staff invitation links stop working after this many days
INVITE_DAYS = 7

# Monthly fee. Each agency pays one fee for its whole team (see billing/).
# Agencies pay by bank transfer or mobile money and the platform admin records it.
MONTHLY_FEE_USD = int(os.getenv("MONTHLY_FEE_USD", "20"))
FREE_DAYS_FOR_NEW_AGENCIES = int(os.getenv("FREE_DAYS_FOR_NEW_AGENCIES", "30"))
FEE_REMINDER_DAYS = 3  # we email a reminder this many days before the fee is due
FEE_GRACE_DAYS = 7  # days a late agency keeps access before the admin should pause it
# How agencies should pay, for example the bank account and mobile money number.
# Shown on the monthly fee page and in reminder emails.
FEE_PAYMENT_DETAILS = os.getenv("FEE_PAYMENT_DETAILS", "")


# Extra protection when the site runs on HTTPS
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
