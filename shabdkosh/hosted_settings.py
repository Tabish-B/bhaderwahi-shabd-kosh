from datetime import timedelta
from ipaddress import ip_address

from django.core.exceptions import ImproperlyConfigured

from .settings import *


if DEBUG or not os.environ.get("DJANGO_SECRET_KEY") or not os.environ.get("DJANGO_ALLOWED_HOSTS"):
    raise ImproperlyConfigured("Set DJANGO_DEBUG=0, DJANGO_SECRET_KEY, and DJANGO_ALLOWED_HOSTS for hosting.")
if "*" in ALLOWED_HOSTS or not os.environ.get("SHABDKOSH_DATA_DIR"):
    raise ImproperlyConfigured("Configure exact allowed hosts and a private SHABDKOSH_DATA_DIR.")

SECURE_HSTS_SECONDS = 86400
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

INSTALLED_APPS = [*INSTALLED_APPS, "axes"]
MIDDLEWARE = [*MIDDLEWARE, "axes.middleware.AxesMiddleware"]
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]


def client_ip(request):
    address = request.META.get("REMOTE_ADDR", "")
    platform = os.environ.get("SHABDKOSH_PLATFORM")
    if platform == "pythonanywhere":
        address = request.META.get("HTTP_X_REAL_IP", address)
    elif platform == "render":
        address = request.META.get("HTTP_TRUE_CLIENT_IP", address)
    try:
        return str(ip_address(address))
    except ValueError:
        return None


AXES_CLIENT_IP_CALLABLE = client_ip
AXES_COOLOFF_TIME = timedelta(minutes=30)
AXES_FAILURE_LIMIT = 8
AXES_LOCKOUT_PARAMETERS = [["ip_address", "username"]]
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ACCESS_FAILURE_LOG = False
