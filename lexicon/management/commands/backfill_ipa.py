import json
from collections import Counter, defaultdict
from pathlib import Path
from unicodedata import category, normalize

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from lexicon.elan import Eaf
from lexicon.management.commands.seed_words import IPA, devanagari
from lexicon.models import Entry, canonical


def trim_token(token):
    start, end = 0, len(token)
    while start < end and category(token[start]).startswith("P"):
        start += 1
    while start < end and category(token[end - 1]).startswith("P"):
        end -= 1
    return token[start:end]


def aligned_word_ipa(devanagari_text, ipa_text):
    orthography = canonical(devanagari_text).split()
    transcription = canonical(ipa_text).split()
    if len(orthography) != len(transcription):
        return
    for written, spoken in zip(orthography, transcription):
        word = trim_token(written)
        ipa = trim_token(spoken)
        if word and devanagari(word) and IPA.fullmatch(ipa) and any(char.isalpha() for char in ipa):
            yield word, normalize("NFC", ipa)


def collect_sources(directory):
    paths = sorted(directory.glob("*.eaf"))
    if not paths:
        raise CommandError("No EAF files found.")
    counts = defaultdict(Counter)
    seen = set()
    for path in paths:
        eaf = Eaf(path.read_bytes())
        if eaf.digest in seen:
            continue
        seen.add(eaf.digest)
        tiers = list(eaf.tiers)
        if len(tiers) < 2 or tiers[0].casefold() not in {"devanagari script", "orthographic tier"}:
            raise CommandError(f"Unexpected Tier 1 in {path.name}.")
        if tiers[1].casefold() != "ipa":
            raise CommandError(f"Unexpected Tier 2 in {path.name}.")
        for segment, _ in eaf.segments(tiers[0], tiers[1], False):
            for word, ipa in set(aligned_word_ipa(segment["text"], segment["ipa"])):
                counts[word][ipa] += 1
    return counts


def from_eaf(directory):
    counts = collect_sources(directory)
    resolved = {}
    for word, readings in counts.items():
        ipa, observations = readings.most_common(1)[0]
        # Keep a unique reading or a predominant reading repeated across segments.
        if len(readings) == 1 or (observations >= 2 and observations * 3 >= readings.total() * 2):
            resolved[word] = ipa
    return resolved


class Command(BaseCommand):
    help = "Fill blank word IPA using aligned ELAN Tier 2 text or the public snapshot."

    def add_arguments(self, parser):
        sources = parser.add_mutually_exclusive_group(required=True)
        sources.add_argument("--eaf-directory", type=Path)
        sources.add_argument("--snapshot", type=Path)
        parser.add_argument("--preview", action="store_true")

    @transaction.atomic
    def handle(self, eaf_directory, snapshot, preview, **options):
        entries = Entry.objects.filter(published=True, ipa="")
        if eaf_directory:
            pronunciations = from_eaf(eaf_directory)
            matches = ((entry, pronunciations.get(entry.headword, "")) for entry in entries)
        else:
            words = json.loads(snapshot.read_text(encoding="utf-8"))
            pronunciations = {(word["id"], word["headword"]): word["ipa"] for word in words if word.get("ipa")}
            matches = ((entry, pronunciations.get((entry.pk, entry.headword), "")) for entry in entries)
        updates = []
        for entry, ipa in matches:
            if ipa and len(ipa) <= Entry._meta.get_field("ipa").max_length:
                entry.ipa = ipa
                updates.append(entry)
        if not preview:
            Entry.objects.bulk_update(updates, ["ipa"])
        action = "Would fill" if preview else "Filled"
        self.stdout.write(f"{action} {len(updates)} blank word IPA fields.")
