"""Initialize a PythonAnywhere web app after installing requirements-hosted.txt."""

import os
import secrets
import subprocess
import sys
from pathlib import Path


if len(sys.argv) != 3:
    raise SystemExit("Usage: setup_pythonanywhere.py HOST WSGI_FILE")

host, wsgi_name = sys.argv[1:]
if not host.endswith(".pythonanywhere.com") or "/" in host:
    raise SystemExit("Pass the PythonAnywhere hostname from the Web dashboard.")
project = Path(__file__).resolve().parent.parent
storage = Path.home() / ".local" / "share" / "shabdkosh"
storage.mkdir(parents=True, exist_ok=True, mode=0o700)
storage.chmod(0o700)
secret_path = storage / "secret-key"
if not secret_path.exists():
    descriptor = os.open(secret_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(secrets.token_urlsafe(64))
config = {
    "DJANGO_DEBUG": "0",
    "DJANGO_ALLOWED_HOSTS": host,
    "DJANGO_SETTINGS_MODULE": "shabdkosh.hosted_settings",
    "SHABDKOSH_PLATFORM": "pythonanywhere",
    "SHABDKOSH_DATA_DIR": str(storage),
}
os.environ.update(config, DJANGO_SECRET_KEY=secret_path.read_text().strip())

def manage(*args):
    return subprocess.check_output([sys.executable, "manage.py", *args], cwd=project, text=True).strip()

manage("check")
manage("migrate", "--noinput", "--verbosity", "0")
count = manage("shell", "--verbosity", "0", "-c", "from lexicon.models import Entry; print(Entry.objects.count())")
if count == "0":
    print(manage("bootstrap_public_words", "public_dictionary/words.json"))
manage("collectstatic", "--noinput", "--verbosity", "0")

Path(wsgi_name).write_text(
    f"""import os
import sys
from pathlib import Path

sys.path.insert(0, {str(project)!r})
os.environ.update({config!r})
os.environ["DJANGO_SECRET_KEY"] = Path({str(secret_path)!r}).read_text().strip()

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
""",
    encoding="utf-8",
)
print("Editor initialized and ready for web app reload.")
