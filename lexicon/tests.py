import csv
import io
import shutil
import tempfile
import wave
from pathlib import Path
from unittest import skipUnless
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .audio import clip
from .elan import Eaf, ImportProblem
from .management.commands.backfill_ipa import aligned_word_ipa
from .models import EafImport, Entry, Occurrence, Recording, TierPreset


def annotation_file(text, ipa, ipa_times=None):
    if ipa_times is None:
        ipa_annotation = f'<REF_ANNOTATION ANNOTATION_ID="a2" ANNOTATION_REF="a1"><ANNOTATION_VALUE>{ipa}</ANNOTATION_VALUE></REF_ANNOTATION>'
    else:
        start, end = ipa_times
        ipa_annotation = (
            f'<ALIGNABLE_ANNOTATION ANNOTATION_ID="a2" TIME_SLOT_REF1="{start}" TIME_SLOT_REF2="{end}">'
            f'<ANNOTATION_VALUE>{ipa}</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION>'
        )
    return f"""<ANNOTATION_DOCUMENT>
    <TIME_ORDER>
        <TIME_SLOT TIME_SLOT_ID="t1" TIME_VALUE="100"/>
        <TIME_SLOT TIME_SLOT_ID="t2" TIME_VALUE="600"/>
        <TIME_SLOT TIME_SLOT_ID="t3" TIME_VALUE="800"/>
    </TIME_ORDER>
    <TIER TIER_ID="देवनागरी"><ANNOTATION>
        <ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="t1" TIME_SLOT_REF2="t2">
            <ANNOTATION_VALUE>{text}</ANNOTATION_VALUE>
        </ALIGNABLE_ANNOTATION>
    </ANNOTATION></TIER>
    <TIER TIER_ID="IPA"><ANNOTATION>{ipa_annotation}</ANNOTATION></TIER>
    </ANNOTATION_DOCUMENT>""".encode()


def audio_upload():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        output.writeframes(bytes(32000))
    return SimpleUploadedFile("sample.wav", buffer.getvalue())


class ElanParsingTests(TestCase):
    def test_reference_and_time_based_pairing(self):
        for timing, expected in [(None, "paːɳi"), (("t1", "t2"), "paːɳi"), (("t1", "t3"), "")]:
            with self.subTest(timing=timing):
                raw = annotation_file("पाणी पाणी, घर। १२", "paːɳi", timing)
                [(segment, words)] = list(Eaf(raw).segments("देवनागरी", "IPA", False))
                self.assertEqual(words, ["पाणी", "पाणी", "घर"])
                self.assertEqual(segment["ipa"], expected)
                self.assertEqual((segment["start_ms"], segment["end_ms"]), (100, 600))

    def test_segment_cannot_be_published_as_word_level_audio(self):
        raw = annotation_file("पाणी घर", "paːɳi")
        with self.assertRaisesMessage(ImportProblem, "one word with its own timestamps"):
            list(Eaf(raw).segments("देवनागरी", "IPA", True))

    def test_rejects_xml_entities(self):
        with self.assertRaises(ImportProblem):
            Eaf(b'<!DOCTYPE x [<!ENTITY a SYSTEM "file:///ignored">]><ANNOTATION_DOCUMENT>&a;</ANNOTATION_DOCUMENT>')


@skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg is required")
class DictionaryWorkflowTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(MEDIA_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.editor = get_user_model().objects.create_user(username="editor", is_staff=True, password="test-only")
        self.client.force_login(self.editor)
        self.visitor = Client()

    def import_file(self, code, text, ipa, *, audio=True, preset=None, save_preset=""):
        data = {"code": code, "devanagari": "देवनागरी", "ipa": "IPA", "save_preset": save_preset}
        if preset:
            data = {"code": code, "preset": preset}
        data["eaf"] = SimpleUploadedFile("sample.eaf", annotation_file(text, ipa))
        if audio:
            data["audio"] = audio_upload()
        return self.client.post(reverse("ingest"), data)

    def link(self, item, entry, public=False):
        return self.client.post(reverse("review", args=[item.pk]), {
            "entry_id": entry.pk, "segment_id": item.segment_id, "action": "link",
            "public_example": public, "example_translation": "उदाहरण",
        })

    def test_two_imports_review_publishing_audio_export_and_correction(self):
        self.assertRedirects(self.import_file("first", "पाणी", "paːɳi", save_preset="Standard"),
                             "/staff/review/?recording=first")
        item = Occurrence.objects.get()
        self.assertContains(self.client.get(reverse("review", args=[item.pk])), "paːɳi")
        create = self.client.post(reverse("new_entry") + f"?occurrence={item.pk}", {
            "headword": item.token, "ipa": "paːɳi", "meaning_hi": "जल", "variants": "पानि",
        })
        entry = Entry.objects.get()
        query = urlencode({"entry": entry.pk, "q": item.token})
        self.assertRedirects(create, reverse("review", args=[item.pk]) + f"?{query}")
        self.assertEqual(self.visitor.get(reverse("entry_detail", args=[entry.pk])).status_code, 404)
        self.assertRedirects(self.link(item, entry, public=True), "/staff/review/?recording=first")
        self.assertContains(self.client.get(reverse("edit_entry", args=[entry.pk])), "Linked source annotations")
        self.client.post(reverse("edit_entry", args=[entry.pk]), {
            "headword": "पाणी", "ipa": "paːɳi", "meaning_hi": "जल", "variants": "पानि", "published": True,
        })
        self.assertContains(self.visitor.get(reverse("home"), {"q": "पानि"}), "पाणी")
        self.assertContains(self.visitor.get(reverse("home"), {"q": "जल"}), "पाणी")

        play = reverse("play", args=[item.pk])
        self.assertEqual(self.visitor.get(play).status_code, 404)
        private = self.client.get(play)
        self.assertEqual(private.headers["Content-Type"], "audio/mpeg")
        self.assertGreater(len(b"".join(private.streaming_content)), 0)
        self.client.post(reverse("recording_audio", args=[item.recording_id]), {"public_audio": "yes"})
        public = self.visitor.get(play)
        self.assertEqual(public.status_code, 200)
        self.assertGreater(len(b"".join(public.streaming_content)), 0)

        preset = TierPreset.objects.get().pk
        self.assertEqual(self.import_file("second", "पाणी घर", "paːɳi ɡʰər", preset=preset).status_code, 302)
        second = Occurrence.objects.get(recording__code="second", token="पाणी")
        self.assertRedirects(self.link(second, entry), "/staff/review/?recording=second")
        self.assertTrue(Occurrence.objects.filter(recording__code="second", token="घर", status="pending").exists())
        self.import_file("second", "पाणी घर", "paːɳi ɡʰər", audio=False, preset=preset)
        self.assertEqual(Occurrence.objects.count(), 3)
        self.assertEqual(EafImport.objects.count(), 2)

        export = self.client.get(reverse("export"))
        rows = list(csv.DictReader(io.StringIO(export.content.decode("utf-8-sig"))))
        self.assertEqual(rows[0]["recording_ids"], "first | second")
        self.assertEqual(rows[0]["annotation_ids"], "first:a1 | second:a1")

        self.import_file("first", "पाणी", "pəɳi", audio=False)
        old_segment = item.segment_id
        item.refresh_from_db()
        self.assertNotEqual(item.segment_id, old_segment)
        self.assertEqual(item.entry_id, entry.pk)
        self.assertEqual(item.status, Occurrence.Status.PENDING)
        self.assertFalse(item.public_example)
        self.assertEqual(self.visitor.get(play).status_code, 404)
        self.assertEqual(Entry.objects.get(pk=entry.pk).meaning_hi, "जल")

    def test_invalid_import_rolls_back_recording_and_audio(self):
        response = self.import_file("invalid", "१२३", "")
        self.assertContains(response, "no word candidates")
        self.assertFalse(Recording.objects.exists())
        self.assertEqual(list(Path(settings.MEDIA_ROOT).glob("*")), [])

    def test_recording_clip_from_storage_without_local_paths(self):
        wav = audio_upload().read()

        class RemoteStorage(Storage):
            def _open(self, name, mode="rb"):
                return ContentFile(wav, name=name)

        storage = RemoteStorage()
        recording = Recording(audio="sample.wav")
        recording.audio.storage = storage
        with clip(recording, 100, 600) as extracted:
            self.assertTrue(extracted.read())

    def test_separate_ipa_eaf_matches_time_instead_of_annotation_id(self):
        primary = annotation_file("पाणी", "")
        separate = annotation_file("ignored", "paːɳi", ("t1", "t2"))
        separate = separate.replace(b'ANNOTATION_ID="a2"', b'ANNOTATION_ID="other-ipa"')
        self.assertRedirects(self.client.post(reverse("ingest"), {
            "code": "separate",
            "devanagari": "देवनागरी",
            "ipa": "IPA",
            "eaf": SimpleUploadedFile("devanagari.eaf", primary),
            "ipa_eaf": SimpleUploadedFile("ipa.eaf", separate),
            "audio": audio_upload(),
            "word_aligned": True,
        }), "/staff/review/?recording=separate")
        item = Occurrence.objects.get()
        self.assertEqual(item.segment.ipa, "paːɳi")
        self.assertEqual(item.segment.ipa_annotation_id, "other-ipa")
        self.assertEqual(item.segment.batch.ipa_filename, "ipa.eaf")
        self.assertContains(self.client.get(reverse("review", args=[item.pk])), "Hear the word")

    def test_editor_routes_require_staff(self):
        self.assertRedirects(self.visitor.get(reverse("ingest")), "/staff/login/?next=/staff/import/")
        self.assertRedirects(self.visitor.get(reverse("export")), "/staff/login/?next=/staff/export/")
        self.assertIn("no-store", self.client.get(reverse("export"))["Cache-Control"])
        self.assertIn("no-store", self.client.get(reverse("queue"))["Cache-Control"])
        self.assertEqual(self.visitor.get("/data/dictionary.sqlite3").status_code, 404)

    def test_word_voice_visibility_export_and_deletion(self):
        self.assertRedirects(self.client.post(reverse("new_entry"), {
            "headword": "पाणी", "published": "on", "voice_upload": audio_upload(),
        }), reverse("editor_entries"))
        entry = Entry.objects.get()
        playback = reverse("play_voice", args=[entry.pk])
        edit = reverse("edit_entry", args=[entry.pk])
        delete = reverse("remove_entry", args=[entry.pk])
        self.assertEqual(self.visitor.get(playback).status_code, 404)
        staff_clip = self.client.get(playback)
        self.assertEqual(staff_clip["Content-Type"], "audio/mpeg")
        staff_clip.close()
        target = Path(settings.MEDIA_ROOT) / "snapshot.json"
        call_command("export_site_words", target, include_voices=True, stdout=io.StringIO())
        self.assertNotIn('"voice"', target.read_text())
        self.client.post(edit, {"headword": entry.headword, "published": "on", "voice_public": "on"})
        public_clip = self.visitor.get(playback)
        self.assertEqual(public_clip.status_code, 200)
        public_clip.close()
        call_command("export_site_words", target, include_voices=True, stdout=io.StringIO())
        self.assertIn(f'"voice": "{entry.pk}.mp3"', target.read_text())
        self.assertTrue((target.parent / "voices" / f"{entry.pk}.mp3").is_file())
        self.assertContains(self.client.get(delete), "Delete word")
        original_clip = Path(entry.voice.path)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(delete), reverse("editor_entries"))
        self.assertFalse(Entry.objects.exists())
        self.assertFalse(original_clip.exists())

    def test_removing_a_word_with_sources_preserves_its_review(self):
        self.import_file("first", "पाणी", "paːɳi")
        item = Occurrence.objects.get()
        entry = Entry.objects.create(headword=item.token, published=True)
        self.link(item, entry)
        self.assertRedirects(self.client.post(reverse("remove_entry", args=[entry.pk])), reverse("editor_entries"))
        entry.refresh_from_db()
        item.refresh_from_db()
        self.assertFalse(entry.published)
        self.assertEqual(item.entry_id, entry.pk)


class DictionaryBrowseTests(TestCase):
    def test_tier_two_alignment_skips_mixed_script_and_unequal_segments(self):
        source = "“अचार” teacher ज़ह शुकातन।"
        tier_two = "əcɑːrə teacher ज़ɦə ɕukɑːt̪ənə"
        self.assertEqual(list(aligned_word_ipa(source, tier_two)), [
            ("अचार", "əcɑːrə"), ("शुकातन", "ɕukɑːt̪ənə"),
        ])
        self.assertEqual(list(aligned_word_ipa("अचार शुकातन", "əcɑːrə")), [])
        self.assertEqual(list(aligned_word_ipa("अंक", "əⁿk")), [("अंक", "əⁿk")])

    def test_browse_filters_combine_and_keep_conjuncts_separate(self):
        for word in ("अचार", "काला", "क्षमा", "ज्ञानी", "किरण"):
            Entry.objects.create(headword=word, published=True)
        visible = self.client.get(reverse("home"), {"letter": "क", "matra": "ा"})
        self.assertEqual([entry.headword for entry in visible.context["page"]], ["काला"])
        reversed_page = self.client.get(reverse("home"), {"order": "desc"}).context["page"]
        self.assertEqual(reversed_page[0].headword, "ज्ञानी")
        self.assertEqual(reversed_page[-1].headword, "अचार")
