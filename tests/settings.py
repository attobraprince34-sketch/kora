"""Settings for Kora's test suite. The database is selected with ``KORA_TEST_DB``."""

import os
from pathlib import Path
from typing import Any

SECRET_KEY = "kora-test-suite-not-a-secret"  # noqa: S105 - test-only value, never deployed
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

INSTALLED_APPS = [
    "kora",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "tests.testapp",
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

ROOT_URLCONF = "tests.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


def _database(engine: str) -> dict[str, Any]:
    if engine == "postgres":
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("KORA_PG_NAME", "kora"),
            "USER": os.environ.get("KORA_PG_USER", "kora"),
            "PASSWORD": os.environ.get("KORA_PG_PASSWORD", "kora"),
            "HOST": os.environ.get("KORA_PG_HOST", "127.0.0.1"),
            "PORT": os.environ.get("KORA_PG_PORT", "54329"),
        }
    if engine == "mysql":
        return {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("KORA_MYSQL_NAME", "kora"),
            "USER": os.environ.get("KORA_MYSQL_USER", "root"),
            "PASSWORD": os.environ.get("KORA_MYSQL_PASSWORD", "kora"),
            "HOST": os.environ.get("KORA_MYSQL_HOST", "127.0.0.1"),
            "PORT": os.environ.get("KORA_MYSQL_PORT", "33069"),
            "OPTIONS": {"charset": "utf8mb4"},
            "TEST": {"CHARSET": "utf8mb4", "COLLATION": "utf8mb4_unicode_ci"},
        }
    if engine == "sqlite":
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    if engine == "sqlite-file":
        # The live server of the end-to-end tests answers from several threads: an
        # in-memory database is shared by all of them and serialises (or blocks) requests.
        name = str(Path(__file__).parent / ".e2e.sqlite3")
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": name, "TEST": {"NAME": name}}
    message = (
        f"Unsupported KORA_TEST_DB value: {engine!r} (sqlite, sqlite-file, postgres or mysql)."
    )
    raise ValueError(message)


DATABASES = {"default": _database(os.environ.get("KORA_TEST_DB", "sqlite"))}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "en"
STATIC_URL = "/static/"
MEDIA_URL = "/media/"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
