import re
from collections import defaultdict
from pathlib import Path
from unicodedata import category, name

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from lexicon.elan import Eaf, word_candidates
from lexicon.models import Entry, canonical


IPA = re.compile(r"[a-z\u0250-\u02ff\u0300-\u036f\u207f]+", re.IGNORECASE)
DIALECT_DELIMITERS = re.compile(r"[-–—_/;\n]+")
COUNTING_LABEL = re.compile(r"\s+(counting in bhaderwahi|bhaderwahi counting)$", re.IGNORECASE)


def devanagari(word):
    return all("DEVANAGARI" in name(char, "") or char in " \u200c\u200d"
               for char in word) and any(category(char).startswith("L") for char in word)


def dialect_forms(text):
    parts = [COUNTING_LABEL.sub("", canonical(part)) for part in DIALECT_DELIMITERS.split(text)]
    words = [part for part in parts if part and devanagari(part)]
    if len(words) == 1:
        # Only assign explicit sound strings with an IPA symbol or modifier.
        for part in reversed(parts):
            tail = part.split()[-1] if part else ""
            if IPA.fullmatch(tail) and any(ord(char) >= 0x250 for char in tail):
                yield words[0], tail
                return
    for word in words:
        if " " not in word or re.search(r"counting|\b[0-9]+\b", text, re.IGNORECASE):
            yield word, ""


class Command(BaseCommand):
    help = "Extract public word forms from Tier 1 and headword fields in Tier 3."

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path)

    @transaction.atomic
    def handle(self, directory, **options):
        paths = sorted(directory.glob("*.eaf"))
        if not paths:
            raise CommandError("No EAF files found.")
        seen = set()
        standard = set()
        dialect = defaultdict(set)
        skipped = 0
        for path in paths:
            document = Eaf(path.read_bytes())
            if document.digest in seen:
                continue
            seen.add(document.digest)
            tiers = list(document.tiers)
            if len(tiers) < 3 or tiers[0].casefold() not in {"devanagari script", "orthographic tier"}:
                raise CommandError(f"Unexpected Tier 1 in {path.name}.")
            if tiers[2].casefold() not in {"dialect specific", "dialect-specific devnagri"}:
                raise CommandError(f"Unexpected Tier 3 in {path.name}.")
            for annotation in document.tiers[tiers[0]]:
                standard.update(word for word in word_candidates(annotation.text) if devanagari(word))
            for annotation in document.tiers[tiers[2]]:
                extracted = list(dialect_forms(annotation.text))
                if not extracted and annotation.text.strip():
                    skipped += 1
                for word, ipa in extracted:
                    pronunciations = dialect[word]
                    if ipa:
                        pronunciations.add(ipa)
        existing = {}
        for entry in Entry.objects.order_by("published", "-pk"):
            existing[canonical(entry.headword)] = entry
        created = []
        updates = []
        for word in sorted(standard | dialect.keys()):
            spelling = Entry.Spelling.STANDARD if word in standard else Entry.Spelling.DIALECT
            pronunciations = dialect.get(word, set())
            ipa = next(iter(pronunciations)) if len(pronunciations) == 1 else ""
            entry = existing.get(word)
            if entry is None:
                created.append(Entry(headword=word, ipa=ipa, spelling=spelling, published=True))
            elif not entry.spelling or (ipa and not entry.ipa):
                entry.spelling = entry.spelling or spelling
                entry.ipa = entry.ipa or ipa
                updates.append(entry)
        Entry.objects.bulk_create(created)
        Entry.objects.bulk_update(updates, ["spelling", "ipa"])
        self.stdout.write(
            f"{len(paths)} files, {len(seen)} unique; {len(standard)} Tier 1 forms, "
            f"{len(dialect.keys() - standard)} additional Tier 3 forms, "
            f"{sum(len(values) == 1 for values in dialect.values())} explicit IPA forms; "
            f"{skipped} nonempty Tier 3 annotations without a clear extraction. "
            f"Added {len(created)} public forms and updated {len(updates)} existing entries."
        )
