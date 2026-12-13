import os

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

# Render supplies the assigned hostname after provisioning the service.
os.environ.setdefault("DJANGO_ALLOWED_HOSTS", os.environ.get("RENDER_EXTERNAL_HOSTNAME", ""))
os.environ.setdefault("DJANGO_DEBUG", "0")
os.environ.setdefault("SHABDKOSH_DATA_DIR", "/tmp/shabdkosh-runtime")

from .hosted_settings import *


def required(name):
    value = os.environ.get(name)
    if not value:
        raise ImproperlyConfigured(f"Set {name} for Render hosting.")
    return value


DATABASES = {
    "default": dj_database_url.parse(required("DATABASE_URL"), conn_max_age=0, conn_health_checks=True),
}
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Render hosting requires persistent PostgreSQL storage.")
DATABASES["default"].setdefault("OPTIONS", {}).update(
    sslmode="verify-full",
    sslrootcert=os.environ.get("PGSSLROOTCERT", "/etc/ssl/certs/ca-certificates.crt"),
)

storage_endpoint = required("MEDIA_S3_ENDPOINT")
if not storage_endpoint.startswith("https://"):
    raise ImproperlyConfigured("Private media storage requires an HTTPS endpoint.")
STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": required("MEDIA_S3_BUCKET"),
            "access_key": required("MEDIA_S3_ACCESS_KEY"),
            "secret_key": required("MEDIA_S3_SECRET_KEY"),
            "endpoint_url": storage_endpoint,
            "region_name": required("MEDIA_S3_REGION"),
            "addressing_style": "path",
            "default_acl": None,
            "file_overwrite": False,
            "object_parameters": {"CacheControl": "private, no-store"},
        },
    },
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

MIDDLEWARE = [MIDDLEWARE[0], "whitenoise.middleware.WhiteNoiseMiddleware", *MIDDLEWARE[1:]]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
