from pathlib import Path
from unicodedata import normalize
from uuid import uuid4

from django.db import models


def canonical(value):
    return " ".join(normalize("NFC", value).strip().split())


def recording_path(instance, filename):
    return f"{uuid4().hex}{Path(filename).suffix.lower()}"


def voice_path(instance, filename):
    return f"word-voices/{uuid4().hex}.mp3"


class Entry(models.Model):
    class Spelling(models.TextChoices):
        STANDARD = "standard", "Standard Devanagari"
        DIALECT = "dialect", "Non-standard Devanagari"

    spelling = models.CharField(max_length=10, choices=Spelling.choices, blank=True)
    headword = models.CharField(max_length=150)
    ipa = models.CharField("IPA", max_length=200, blank=True)
    part_of_speech = models.CharField(max_length=80, blank=True)
    meaning_hi = models.TextField("Hindi meaning", blank=True)
    meaning_en = models.TextField("English meaning", blank=True)
    variants = models.TextField("Variants (one per line)", blank=True)
    voice = models.FileField(upload_to=voice_path, blank=True)
    voice_public = models.BooleanField("Allow visitors to hear this clip", default=False)
    published = models.BooleanField(default=False)

    class Meta:
        ordering = ["headword", "pk"]

    def __str__(self):
        return self.headword

    @property
    def ipa_display(self):
        value = self.ipa.strip()
        if value and not ((value.startswith("[") and value.endswith("]")) or
                          (value.startswith("/") and value.endswith("/"))):
            return f"[{value}]"
        return value


class TierPreset(models.Model):
    name = models.CharField(max_length=100, unique=True)
    devanagari = models.CharField(max_length=255)
    ipa = models.CharField(max_length=255, blank=True)
    word_aligned = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class Recording(models.Model):
    code = models.SlugField(max_length=100, unique=True)
    audio = models.FileField(upload_to=recording_path)
    audio_digest = models.CharField(max_length=64)
    duration_ms = models.PositiveBigIntegerField()
    public_audio = models.BooleanField(default=False)
    current_import = models.ForeignKey(
        "EafImport", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )

    def __str__(self):
        return self.code


class EafImport(models.Model):
    recording = models.ForeignKey(Recording, on_delete=models.CASCADE, related_name="imports")
    digest = models.CharField(max_length=64)
    filename = models.CharField(max_length=255)
    ipa_filename = models.CharField(max_length=255, blank=True)
    devanagari_tier = models.CharField(max_length=255)
    ipa_tier = models.CharField(max_length=255, blank=True)
    word_aligned = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["recording", "digest", "devanagari_tier", "ipa_tier", "word_aligned"],
            name="unique_annotation_import",
        )]


class Segment(models.Model):
    batch = models.ForeignKey(EafImport, on_delete=models.CASCADE, related_name="segments")
    annotation_id = models.CharField(max_length=255)
    ipa_annotation_id = models.CharField(max_length=255, blank=True)
    text = models.TextField()
    ipa = models.TextField()
    start_ms = models.PositiveBigIntegerField()
    end_ms = models.PositiveBigIntegerField()


class Occurrence(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        LINKED = "linked", "Linked"
        SKIPPED = "skipped", "Set aside"

    recording = models.ForeignKey(Recording, on_delete=models.CASCADE)
    annotation_id = models.CharField(max_length=255)
    token = models.CharField(max_length=150)
    token_number = models.PositiveIntegerField()
    segment = models.ForeignKey(Segment, on_delete=models.PROTECT)
    entry = models.ForeignKey(
        Entry, on_delete=models.PROTECT, null=True, blank=True, related_name="occurrences",
    )
    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING)
    active = models.BooleanField(default=True)
    public_example = models.BooleanField(default=False)
    example_translation = models.TextField(blank=True)

    class Meta:
        ordering = ["recording__code", "segment__start_ms", "pk"]
        constraints = [models.UniqueConstraint(
            fields=["recording", "annotation_id", "token", "token_number"],
            name="unique_recording_occurrence",
        )]
        indexes = [models.Index(fields=["active", "status"])]
