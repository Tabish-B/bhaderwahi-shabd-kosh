import json
from pathlib import Path
from shutil import copyfileobj

from django.core.management.base import BaseCommand

from lexicon.models import Entry


class Command(BaseCommand):
    help = "Write published dictionary fields for the public GitHub Pages site."

    def add_arguments(self, parser):
        parser.add_argument("output", type=Path)
        parser.add_argument("--include-voices", action="store_true", help="Copy cleared word clips to voices/.")

    def handle(self, output, include_voices, **options):
        fields = ("id", "headword", "spelling", "ipa", "part_of_speech", "meaning_hi", "meaning_en", "variants")
        entries = Entry.objects.filter(published=True)
        with output.open("w", encoding="utf-8") as handle:
            handle.write("[\n")
            for index, entry in enumerate(entries.iterator()):
                if index:
                    handle.write(",\n")
                public = {field: getattr(entry, field) for field in fields if getattr(entry, field)}
                if include_voices and entry.voice_public and entry.voice:
                    directory = output.parent / "voices"
                    directory.mkdir(exist_ok=True)
                    filename = f"{entry.id}.mp3"
                    with entry.voice.open("rb") as clip, (directory / filename).open("wb") as destination:
                        copyfileobj(clip, destination)
                    public["voice"] = filename
                json.dump(public, handle, ensure_ascii=False)
            handle.write("\n]\n")
        self.stdout.write(f"Exported {entries.count()} published word forms.")
