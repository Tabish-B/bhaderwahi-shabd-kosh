import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from django.contrib.auth import get_user_model
from django.core import serializers
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.files.utils import validate_file_name
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connection, transaction

from lexicon.models import Entry, Recording


def media_names():
    recordings = Recording.objects.exclude(audio="").values_list("audio", flat=True)
    voices = Entry.objects.exclude(voice="").values_list("voice", flat=True)
    return set(recordings) | set(voices)


class Command(BaseCommand):
    help = "Export or restore a private editor migration bundle."

    def add_arguments(self, parser):
        actions = parser.add_mutually_exclusive_group(required=True)
        actions.add_argument("--export", dest="output", type=Path)
        actions.add_argument("--restore", dest="source", type=Path)

    def handle(self, output, source, **options):
        if output:
            self.export_bundle(output)
        else:
            self.restore_bundle(source)

    def export_bundle(self, output):
        if output.exists():
            raise CommandError("Choose a new filename for the private bundle.")
        with TemporaryDirectory() as workspace, transaction.atomic():
            fixture = Path(workspace) / "editor.json"
            call_command("dumpdata", "auth", "lexicon", exclude=["auth.permission"],
                         use_natural_foreign_keys=True, output=str(fixture), verbosity=0)
            with NamedTemporaryFile(dir=output.parent, delete=False) as target:
                temporary = Path(target.name)
                try:
                    with ZipFile(target, "w", ZIP_DEFLATED) as bundle:
                        bundle.write(fixture, "editor.json")
                        for name in sorted(media_names()):
                            validate_file_name(name, allow_relative_path=True)
                            with default_storage.open(name, "rb") as stored, bundle.open("media/" + name, "w") as item:
                                copyfileobj(stored, item)
                    temporary.rename(output)
                finally:
                    temporary.unlink(missing_ok=True)
        self.stdout.write("Created an owner-only editor migration bundle.")

    def restore_bundle(self, source):
        uploaded = []
        try:
            with ZipFile(source) as bundle, TemporaryDirectory() as workspace, transaction.atomic():
                if Entry.objects.exists() or Recording.objects.exists() or get_user_model().objects.exists():
                    raise CommandError("Restore into a fresh editor database to preserve any existing work.")
                fixture = Path(workspace) / "editor.json"
                with bundle.open("editor.json") as data:
                    rows = json.load(data)
                entry_rows = [row for row in rows if row["model"] == "lexicon.entry"]
                other_rows = [row for row in rows if row["model"] != "lexicon.entry"]
                # Entries have no foreign keys and can be inserted before their linked records.
                entries = serializers.deserialize("python", entry_rows)
                Entry.objects.bulk_create([entry.object for entry in entries], batch_size=500)
                if other_rows:
                    fixture.write_text(json.dumps(other_rows), encoding="utf-8")
                    call_command("loaddata", str(fixture), verbosity=0)
                with connection.cursor() as cursor:
                    for sql in connection.ops.sequence_reset_sql(no_style(), [Entry]):
                        cursor.execute(sql)
                expected = media_names()
                members = bundle.namelist()
                if len(members) != len(expected) + 1 or set(members) != {"editor.json", *("media/" + name for name in expected)}:
                    raise CommandError("The bundle media does not match the database records.")
                for name in sorted(expected):
                    validate_file_name(name, allow_relative_path=True)
                    if default_storage.exists(name):
                        raise CommandError("Restore into an empty private media bucket.")
                    with bundle.open("media/" + name) as item:
                        saved = default_storage.save(name, File(item, name=name))
                    uploaded.append(saved)
                    if saved != name:
                        raise CommandError("The storage did not preserve a media filename.")
        except Exception:
            for name in reversed(uploaded):
                default_storage.delete(name)
            raise
        self.stdout.write("Restored editor entries, staff accounts and private media.")
