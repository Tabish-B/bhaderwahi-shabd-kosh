import json
from pathlib import Path

from django.core.management.base import BaseCommand

from lexicon.models import Entry


class Command(BaseCommand):
    help = "Write published dictionary fields for the public GitHub Pages site."

    def add_arguments(self, parser):
        parser.add_argument("output", type=Path)

    def handle(self, output, **options):
        entries = Entry.objects.filter(published=True).values(
            "id", "headword", "spelling", "ipa", "part_of_speech", "meaning_hi", "meaning_en", "variants",
        )
        with output.open("w", encoding="utf-8") as handle:
            handle.write("[\n")
            for index, entry in enumerate(entries.iterator()):
                if index:
                    handle.write(",\n")
                json.dump({key: value for key, value in entry.items() if value}, handle, ensure_ascii=False)
            handle.write("\n]\n")
        self.stdout.write(f"Exported {entries.count()} published word forms.")
