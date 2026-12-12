from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from unicodedata import category

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from django.db import transaction

from .models import EafImport, Occurrence, Recording, Segment, canonical


class ImportProblem(ValueError):
    pass


@dataclass
class Annotation:
    id: str
    text: str
    parent: str | None
    interval: tuple[int, int] | None


class Eaf:
    def __init__(self, raw):
        self.digest = sha256(raw).hexdigest()
        try:
            root = ElementTree.fromstring(raw)
        except (ElementTree.ParseError, DefusedXmlException) as error:
            raise ImportProblem("Choose a valid ELAN .eaf file.") from error
        if root.tag != "ANNOTATION_DOCUMENT":
            raise ImportProblem("Choose a valid ELAN .eaf file.")
        times = {slot.get("TIME_SLOT_ID"): slot.get("TIME_VALUE")
                 for slot in root.findall("./TIME_ORDER/TIME_SLOT")}
        self.tiers = {}
        self.annotations = {}
        for tier in root.findall("./TIER"):
            name = tier.get("TIER_ID", "")
            if not name or name in self.tiers or len(name) > 255:
                raise ImportProblem("The EAF contains invalid or duplicate tier names.")
            self.tiers[name] = []
            for item in tier.findall("./ANNOTATION/*"):
                identity = item.get("ANNOTATION_ID", "")
                if not identity or identity in self.annotations or len(identity) > 255:
                    raise ImportProblem("The EAF contains invalid or duplicate annotation IDs.")
                start, end = (times.get(item.get(key)) for key in ("TIME_SLOT_REF1", "TIME_SLOT_REF2"))
                interval = None
                if start is not None and end is not None:
                    try:
                        interval = (int(start), int(end))
                    except ValueError as error:
                        raise ImportProblem(f"Invalid timestamp in annotation {identity}.") from error
                annotation = Annotation(identity, item.findtext("ANNOTATION_VALUE", ""),
                                        item.get("ANNOTATION_REF"), interval)
                self.annotations[identity] = annotation
                self.tiers[name].append(annotation)

    def ancestors(self, annotation):
        visited = {annotation.id}
        while annotation.parent:
            identity = annotation.parent
            if identity in visited or identity not in self.annotations:
                raise ImportProblem(f"Invalid reference in annotation {annotation.id}.")
            visited.add(identity)
            annotation = self.annotations[identity]
            yield annotation

    def interval(self, annotation):
        if annotation.interval:
            return annotation.interval
        return next((parent.interval for parent in self.ancestors(annotation) if parent.interval), None)

    def segments(self, devanagari, ipa, word_aligned, ipa_source=None):
        shared_file = ipa_source is None
        ipa_source = ipa_source or self
        if devanagari not in self.tiers:
            raise ImportProblem("Choose a Devanagari tier from the main EAF file.")
        if ipa and (ipa not in ipa_source.tiers or (shared_file and ipa == devanagari)):
            raise ImportProblem("Choose an IPA tier from the appropriate EAF file.")
        ipa_annotations = ipa_source.tiers.get(ipa, [])
        by_id = {annotation.id: annotation for annotation in ipa_annotations}
        by_ancestor = defaultdict(list)
        by_time = defaultdict(list)
        for annotation in ipa_annotations:
            if shared_file:
                for parent in self.ancestors(annotation):
                    by_ancestor[parent.id].append(annotation)
            interval = ipa_source.interval(annotation)
            if interval:
                by_time[interval].append(annotation)

        for source in self.tiers[devanagari]:
            tokens = list(word_candidates(source.text))
            if not tokens:
                continue
            if word_aligned and (len(tokens) != 1 or source.interval is None):
                raise ImportProblem(
                    f"Annotation {source.id} needs one word with its own timestamps for word-level audio."
                )
            interval = self.interval(source)
            if not interval or not 0 <= interval[0] < interval[1]:
                raise ImportProblem(f"Annotation {source.id} needs a valid start and end time.")
            if any(len(token) > 150 for token in tokens):
                raise ImportProblem(f"Annotation {source.id} contains a token longer than 150 characters.")
            matches = by_ancestor.get(source.id, [])
            direct_parent = None
            if shared_file:
                direct_parent = next(
                    (by_id[parent.id] for parent in self.ancestors(source) if parent.id in by_id), None,
                )
            if not matches:
                matches = [direct_parent] if direct_parent else by_time.get(interval, [])
            pronunciation = matches[0] if len(matches) == 1 else None
            yield {
                "annotation_id": source.id,
                "text": source.text,
                "ipa": pronunciation.text if pronunciation else "",
                "ipa_annotation_id": pronunciation.id if pronunciation else "",
                "start_ms": interval[0],
                "end_ms": interval[1],
            }, tokens


def word_candidates(text):
    characters = [character if category(character)[0] in "LMN" or character in "\u200c\u200d"
                  else " " for character in canonical(text)]
    return (token for token in "".join(characters).split() if any(character.isalpha() for character in token))


@transaction.atomic
def import_eaf(eaf, filename, recording, devanagari, ipa, word_aligned, *, ipa_source=None, ipa_filename=""):
    recording = Recording.objects.get(pk=recording.pk)
    digest = sha256(f"{eaf.digest}:{ipa_source.digest}".encode()).hexdigest() if ipa_source else eaf.digest
    criteria = dict(recording=recording, digest=digest, devanagari_tier=devanagari,
                    ipa_tier=ipa, word_aligned=word_aligned)
    if EafImport.objects.filter(**criteria).exists():
        return None
    source_segments = list(eaf.segments(devanagari, ipa, word_aligned, ipa_source))
    if not source_segments:
        raise ImportProblem("The Devanagari tier has no word candidates.")
    for source, _ in source_segments:
        if source["end_ms"] > recording.duration_ms:
            raise ImportProblem(f"Annotation {source['annotation_id']} ends after the audio.")

    batch = EafImport.objects.create(filename=filename, ipa_filename=ipa_filename, **criteria)
    existing = {(item.annotation_id, item.token, item.token_number): item
                for item in Occurrence.objects.filter(recording=recording).select_related("segment__batch")}
    new, changed = [], []
    for source, tokens in source_segments:
        segment = Segment.objects.create(batch=batch, **source)
        for token, count in Counter(tokens).items():
            for number in range(1, count + 1):
                key = (segment.annotation_id, token, number)
                item = existing.pop(key, None)
                if item is None:
                    new.append(Occurrence(recording=recording, annotation_id=key[0],
                                          token=token, token_number=number, segment=segment))
                    continue
                old = item.segment
                revised = (not item.active or old.batch.word_aligned != word_aligned
                           or any(getattr(old, field) != value for field, value in source.items()))
                if revised:
                    item.status = Occurrence.Status.PENDING
                    item.public_example = False
                item.active = True
                item.segment = segment
                changed.append(item)

    for item in existing.values():
        item.active = False
        item.public_example = False
        changed.append(item)
    Occurrence.objects.bulk_create(new)
    Occurrence.objects.bulk_update(changed, ["segment", "active", "status", "public_example"])
    recording.current_import = batch
    recording.save(update_fields=["current_import"])
    return len(new) + len(changed) - len(existing)
