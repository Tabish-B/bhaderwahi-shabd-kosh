import csv
import subprocess

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .audio import clip, probe, word_voice
from .browse import browse_entries
from .elan import Eaf, ImportProblem, import_eaf
from .forms import EntryForm, ImportForm, ReviewForm
from .models import Entry, Occurrence, Recording, TierPreset, canonical


def staff(view):
    return never_cache(staff_member_required(view, login_url="login"))


def search_entries(entries, query):
    return entries.filter(Q(headword__icontains=query) | Q(variants__icontains=query)
                          | Q(meaning_hi__icontains=query) | Q(meaning_en__icontains=query)
                          | Q(ipa__icontains=query))


@require_GET
def health(request):
    return HttpResponse(status=204)


@require_GET
def home(request):
    entries = Entry.objects.filter(published=True)
    query = canonical(request.GET.get("q", ""))[:150]
    results, filters = browse_entries(search_entries(entries, query), request.GET)
    page = Paginator(results, 32).get_page(request.GET.get("page"))
    start = min(max(1, page.number - 2), max(1, page.paginator.num_pages - 4))
    return render(request, "lexicon/home.html", {
        **filters, "query": query,
        "page": page,
        "page_numbers": range(start, min(start + 5, page.paginator.num_pages + 1)),
    })


@require_GET
def entry_detail(request, pk):
    entry = get_object_or_404(Entry, pk=pk, published=True)
    examples = entry.occurrences.filter(active=True, public_example=True, status=Occurrence.Status.LINKED
                                        ).select_related("segment__batch", "recording")
    return render(request, "lexicon/entry.html", {"entry": entry, "examples": examples})


@require_GET
def play_voice(request, pk):
    entries = Entry.objects.exclude(voice="")
    if not request.user.is_staff or not request.user.is_active:
        entries = entries.filter(published=True, voice_public=True)
    entry = get_object_or_404(entries, pk=pk)
    try:
        response = FileResponse(entry.voice.open("rb"), content_type="audio/mpeg")
    except OSError as error:
        raise Http404("Pronunciation unavailable.") from error
    response["Cache-Control"] = "private, no-store"
    return response


@require_GET
def play(request, pk):
    playback = Occurrence.objects.filter(active=True).select_related("recording", "segment")
    if not request.user.is_active or not request.user.is_staff:
        playback = playback.filter(public_example=True, status=Occurrence.Status.LINKED,
                                   entry__published=True, recording__public_audio=True)
    item = get_object_or_404(playback, pk=pk)
    try:
        audio = clip(item.recording, item.segment.start_ms, item.segment.end_ms)
    except (OSError, subprocess.SubprocessError):
        raise Http404("Audio is unavailable.")
    response = FileResponse(audio, content_type="audio/mpeg")
    response["Cache-Control"] = "private, no-store"
    return response


@staff
@require_GET
def workspace(request):
    active = Occurrence.objects.filter(active=True)
    return render(request, "lexicon/workspace.html", {
        "pending": active.filter(status=Occurrence.Status.PENDING).count(),
        "published": Entry.objects.filter(published=True).count(),
        "recordings": Recording.objects.select_related("current_import").order_by("code"),
    })


@staff
@require_http_methods(["GET", "POST"])
def ingest(request):
    form = ImportForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        upload = data["eaf"]
        stored_audio = None
        try:
            eaf = Eaf(upload.read())
            ipa_upload = data["ipa_eaf"]
            ipa_source = Eaf(ipa_upload.read()) if ipa_upload else None
            recording = Recording.objects.filter(code=data["code"]).first()
            if recording is None and not data["audio"]:
                raise ImportProblem("Upload matching audio for a new recording ID.")
            audio_details = probe(data["audio"]) if data["audio"] else None
            with transaction.atomic():
                recording = Recording.objects.filter(code=data["code"]).first()
                if recording is None:
                    digest, duration = audio_details
                    recording = Recording(code=data["code"], audio=data["audio"],
                                          audio_digest=digest, duration_ms=duration)
                    recording.audio.save(data["audio"].name, data["audio"], save=False)
                    stored_audio = (recording.audio.storage, recording.audio.name)
                    recording.save()
                elif audio_details and recording.audio_digest != audio_details[0]:
                    raise ImportProblem("This recording ID already has different audio. Use a new ID for a different recording.")
                count = import_eaf(
                    eaf, upload.name, recording, data["devanagari"], data["ipa"], data["word_aligned"],
                    ipa_source=ipa_source, ipa_filename=ipa_upload.name if ipa_upload else "",
                )
                if data["save_preset"]:
                    TierPreset.objects.update_or_create(name=data["save_preset"], defaults={
                        "devanagari": data["devanagari"], "ipa": data["ipa"], "word_aligned": data["word_aligned"],
                    })
        except Exception as error:
            if stored_audio:
                storage, name = stored_audio
                storage.delete(name)
            if not isinstance(error, ImportProblem):
                raise
            form.add_error(None, str(error))
        else:
            if count is None:
                messages.info(request, "This EAF and tier mapping were already imported.")
            else:
                messages.success(request, f"Imported {count} candidate occurrences for {recording.code}.")
            return redirect(reverse("queue") + f"?recording={recording.code}")
    return render(request, "lexicon/import.html", {"form": form})


@staff
@require_POST
def recording_audio(request, pk):
    recording = get_object_or_404(Recording, pk=pk)
    recording.public_audio = request.POST.get("public_audio") == "yes"
    recording.save(update_fields=["public_audio"])
    messages.success(request, f"Audio permission saved for {recording.code}.")
    return redirect("workspace")


@staff
@require_GET
def queue(request):
    state = request.GET.get("status", Occurrence.Status.PENDING)
    if state not in Occurrence.Status.values:
        state = Occurrence.Status.PENDING
    recording = request.GET.get("recording", "")
    items = Occurrence.objects.filter(active=True, status=state).select_related("segment", "recording", "entry")
    if recording:
        items = items.filter(recording__code=recording)
    recordings = Recording.objects.order_by("code")
    return render(request, "lexicon/queue.html", {
        "page": Paginator(items, 30).get_page(request.GET.get("page")),
        "statuses": Occurrence.Status.choices, "state": state, "recording": recording, "recordings": recordings,
    })


def review_initial(item):
    return {"entry_id": item.entry_id, "segment_id": item.segment_id}


@staff
@require_http_methods(["GET", "POST"])
def review(request, pk):
    items = Occurrence.objects.filter(active=True).select_related("entry", "segment__batch", "recording")
    item = get_object_or_404(items, pk=pk)
    initial = review_initial(item)
    selected = request.GET.get("entry", "")
    if selected.isascii() and selected.isdecimal() and len(selected) <= 18:
        selected_entry = Entry.objects.filter(pk=selected).first()
        if selected_entry:
            initial["entry_id"] = selected_entry.pk
    form = ReviewForm(request.POST or None, instance=item, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            current = get_object_or_404(items, pk=pk)
            action = request.POST.get("action")
            if current.segment_id != form.cleaned_data["segment_id"]:
                messages.info(request, "This annotation was revised. Review the current segment before saving.")
                return redirect("review", pk=pk)
            if action in {"skip", "link"}:
                entry = form.cleaned_data["entry_id"]
                if action == "link" and not entry:
                    form.add_error("entry_id", "Choose an existing entry or create one.")
                else:
                    if action == "link":
                        current.entry = entry
                    current.status = Occurrence.Status.LINKED if action == "link" else Occurrence.Status.SKIPPED
                    current.public_example = action == "link" and form.cleaned_data["public_example"]
                    current.example_translation = form.cleaned_data["example_translation"]
                    current.save(update_fields=["entry", "status", "public_example", "example_translation"])
                    messages.success(request, "Review saved.")
                    return redirect(reverse("queue") + f"?recording={item.recording.code}")
    query = canonical(request.GET.get("q", item.token))[:150]
    entries = Entry.objects.all()
    matches = search_entries(entries, query) | entries.filter(pk=initial["entry_id"])
    matches = matches[:24]
    return render(request, "lexicon/review.html", {"item": item, "form": form, "query": query, "matches": matches})


@staff
@require_GET
def editor_entries(request):
    query = canonical(request.GET.get("q", ""))[:150]
    state = request.GET.get("state", "")
    entries = search_entries(Entry.objects.all(), query)
    if state == "needs-meaning":
        entries = entries.filter(meaning_hi="", meaning_en="")
    elif state == "drafts":
        entries = entries.filter(published=False)
    elif state == "needs-voice":
        entries = entries.filter(voice="")
    page = Paginator(entries, 30).get_page(request.GET.get("page"))
    return render(request, "lexicon/editor_entries.html", {"page": page, "query": query, "state": state})


@staff
@require_http_methods(["GET", "POST"])
def edit_entry(request, pk=None):
    entry = get_object_or_404(Entry, pk=pk) if pk else None
    occurrence_id = request.GET.get("occurrence", "") if entry is None else ""
    item = None
    if occurrence_id.isascii() and occurrence_id.isdecimal() and len(occurrence_id) <= 18:
        item = get_object_or_404(Occurrence.objects.select_related("segment__batch"), pk=occurrence_id, active=True)
    initial = {}
    if item:
        initial["headword"] = item.token
        if item.segment.batch.word_aligned:
            initial["ipa"] = item.segment.ipa[:200]
    form = EntryForm(request.POST or None, request.FILES or None, instance=entry, initial=initial)
    if request.method == "POST" and form.is_valid():
        upload = form.cleaned_data["voice_upload"]
        try:
            prepared_voice = word_voice(upload) if upload else None
        except ImportProblem as error:
            form.add_error("voice_upload", str(error))
        else:
            saved = form.save(commit=False)
            new_file = ""
            try:
                with transaction.atomic():
                    previous = Entry.objects.get(pk=saved.pk).voice if saved.pk else None
                    if prepared_voice:
                        saved.voice.save("pronunciation.mp3", ContentFile(prepared_voice), save=False)
                        new_file = saved.voice.name
                    elif form.cleaned_data["remove_voice"]:
                        saved.voice = ""
                    elif previous is not None:
                        saved.voice = previous.name or ""
                    if not saved.voice:
                        saved.voice_public = False
                    saved.save()
                    if previous and saved.voice.name != previous.name:
                        transaction.on_commit(lambda: previous.delete(save=False), robust=True)
            except Exception:
                if new_file:
                    saved.voice.storage.delete(new_file)
                raise
            messages.success(request, "Dictionary entry saved.")
            if item:
                return redirect(reverse("review", args=[item.pk]) + "?" + urlencode({
                    "entry": saved.pk, "q": saved.headword,
                }))
            if request.POST.get("continue"):
                return redirect("edit_entry", pk=saved.pk)
            return redirect("editor_entries")
    linked_sources = entry.occurrences.filter(active=True).select_related("recording", "segment")[:5] if entry else []
    return render(request, "lexicon/edit_entry.html", {
        "entry": entry, "item": item, "form": form, "linked_sources": linked_sources,
    })


@staff
@require_http_methods(["GET", "POST"])
def remove_entry(request, pk):
    entry = get_object_or_404(Entry, pk=pk)
    if request.method == "POST":
        voice = entry.voice
        try:
            with transaction.atomic():
                entry.delete()
                if voice:
                    transaction.on_commit(lambda: voice.delete(save=False), robust=True)
        except ProtectedError:
            entry.published = False
            entry.save(update_fields=["published"])
            messages.success(request, "Word removed from the dictionary. Its draft and linked source evidence were kept.")
        else:
            messages.success(request, "Word deleted.")
        return redirect("editor_entries")
    return render(request, "lexicon/remove_entry.html", {"entry": entry, "has_sources": entry.occurrences.exists()})


def spreadsheet_cell(value):
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


@staff
@require_GET
def export(request):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="bhaderwahi-vocabulary.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["entry_id", "headword", "ipa", "part_of_speech", "meaning_hi", "meaning_en",
                     "variants", "recording_ids", "annotation_ids", "spelling"])
    entries = Entry.objects.filter(published=True).prefetch_related("occurrences__recording")
    for entry in entries:
        reviewed = [item for item in entry.occurrences.all()
                    if item.active and item.status == Occurrence.Status.LINKED]
        recordings = " | ".join(sorted({item.recording.code for item in reviewed}))
        references = " | ".join(sorted({f"{item.recording.code}:{item.annotation_id}" for item in reviewed}))
        fields = [entry.headword, entry.ipa, entry.part_of_speech, entry.meaning_hi, entry.meaning_en,
                  entry.variants, recordings, references, entry.get_spelling_display()]
        writer.writerow([entry.pk, *(spreadsheet_cell(value) for value in fields)])
    return response
