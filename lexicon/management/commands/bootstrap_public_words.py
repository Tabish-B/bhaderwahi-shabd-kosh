import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from lexicon.models import Entry, canonical


class Command(BaseCommand):
    help = "Initialize an empty editor with published word fields only."

    def add_arguments(self, parser):
        parser.add_argument("snapshot", type=Path)

    @transaction.atomic
    def handle(self, snapshot, **options):
        if Entry.objects.exists():
            raise CommandError("The editor already has entries. Initializing it would conflict with existing work.")
        try:
            rows = json.loads(snapshot.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise CommandError("Could not read the public word snapshot.") from error

        fields = ("headword", "spelling", "ipa", "part_of_speech", "meaning_hi", "meaning_en", "variants")
        entries = []
        ids = set()
        if not isinstance(rows, list) or not rows:
            raise CommandError("The snapshot must contain a list of public words.")
        for row in rows:
            if not isinstance(row, dict):
                raise CommandError("Each snapshot entry must be an object.")
            identity = row.get("id")
            if type(identity) is not int or identity < 1 or identity in ids:
                raise CommandError("The snapshot has an invalid or duplicate word ID.")
            values = {field: row.get(field, "") for field in fields}
            if not all(isinstance(value, str) for value in values.values()):
                raise CommandError(f"Word {identity} contains an invalid field.")
            if not canonical(values["headword"]) or values["spelling"] not in ("", *Entry.Spelling.values):
                raise CommandError(f"Word {identity} has an invalid headword or spelling classification.")
            ids.add(identity)
            entries.append(Entry(pk=identity, published=True, **values))
        Entry.objects.bulk_create(entries)
        self.stdout.write(f"Initialized the editor with {len(entries)} public words.")
