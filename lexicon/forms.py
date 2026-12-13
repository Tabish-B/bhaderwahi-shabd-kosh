from pathlib import Path

from django import forms

from .models import Entry, Occurrence, TierPreset, canonical


class ImportForm(forms.Form):
    code = forms.SlugField(max_length=100, label="Recording ID",
                           help_text="Use a stable ID, such as session-001. Reuse it for a corrected EAF.")
    eaf = forms.FileField(label="ELAN annotation file", widget=forms.FileInput(attrs={"accept": ".eaf"}))
    ipa_eaf = forms.FileField(required=False, label="Separate IPA annotation file",
                             help_text="Use this only when the IPA tier is in a second EAF.",
                             widget=forms.FileInput(attrs={"accept": ".eaf"}))
    audio = forms.FileField(required=False, label="Matching audio",
                            help_text="Required for a new recording. For a correction, reuse the audio already stored.",
                            widget=forms.FileInput(attrs={"accept": "audio/*,.webm,.opus"}))
    preset = forms.ModelChoiceField(queryset=TierPreset.objects.order_by("name"), required=False)
    devanagari = forms.CharField(max_length=255, required=False, strip=False, label="Devanagari tier",
                                 widget=forms.TextInput(attrs={"list": "eaf-tiers"}))
    ipa = forms.CharField(max_length=255, required=False, strip=False, label="IPA tier",
                         widget=forms.TextInput(attrs={"list": "ipa-tiers"}))
    word_aligned = forms.BooleanField(required=False, label="Devanagari tier is aligned word by word",
                                     help_text="Leave clear for sentences and phrases.")
    save_preset = forms.CharField(max_length=100, required=False, label="Save tier mapping as a preset")

    def validate_eaf(self, field):
        upload = self.cleaned_data[field]
        if upload and (Path(upload.name).suffix.lower() != ".eaf" or upload.size > 20 * 1024 * 1024):
            raise forms.ValidationError("Choose an .eaf file of at most 20 MB.")
        return upload

    def clean_eaf(self):
        return self.validate_eaf("eaf")

    def clean_ipa_eaf(self):
        return self.validate_eaf("ipa_eaf")

    def clean_audio(self):
        upload = self.cleaned_data["audio"]
        if upload and upload.size > 250 * 1024 * 1024:
            raise forms.ValidationError("Choose audio of at most 250 MB.")
        return upload

    def clean(self):
        data = super().clean()
        preset = data.get("preset")
        if preset:
            data.update(devanagari=preset.devanagari, ipa=preset.ipa, word_aligned=preset.word_aligned)
        if not data.get("devanagari"):
            self.add_error("devanagari", "Choose a Devanagari tier or a saved preset.")
        if data.get("ipa_eaf") and not data.get("ipa"):
            self.add_error("ipa", "Choose a tier for the separate IPA file.")
        return data


class EntryForm(forms.ModelForm):
    voice_upload = forms.FileField(
        label="Upload pronunciation", required=False,
        help_text="A recording of this word only, up to 15 seconds and 10 MB.",
        widget=forms.FileInput(attrs={"accept": "audio/*,.webm,.opus"}),
    )
    remove_voice = forms.BooleanField(label="Remove current clip", required=False)

    class Meta:
        model = Entry
        fields = ["headword", "spelling", "ipa", "part_of_speech", "meaning_hi", "meaning_en", "variants",
                  "voice_public", "published"]
        widgets = {field: forms.Textarea(attrs={"rows": 3}) for field in ["meaning_hi", "meaning_en", "variants"]}
        help_texts = {"meaning_hi": "For multiple senses, enter one numbered meaning per line.",
                      "published": "Include this entry in the next public dictionary export.",
                      "voice_public": "Enable only with the speaker’s permission."}

    def clean_voice_upload(self):
        upload = self.cleaned_data["voice_upload"]
        if upload and upload.size > 10 * 1024 * 1024:
            raise forms.ValidationError("Use an audio file of at most 10 MB.")
        return upload

    def clean_headword(self):
        return canonical(self.cleaned_data["headword"])

    def clean_ipa(self):
        return canonical(self.cleaned_data["ipa"])

    def clean_variants(self):
        variants = dict.fromkeys(canonical(line) for line in self.cleaned_data["variants"].splitlines())
        return "\n".join(variant for variant in variants if variant)


class ReviewForm(forms.ModelForm):
    entry_id = forms.IntegerField(label="Existing entry ID", required=False, min_value=1)
    segment_id = forms.IntegerField(widget=forms.HiddenInput)

    class Meta:
        model = Occurrence
        fields = ["example_translation", "public_example"]
        labels = {"example_translation": "Hindi translation of the source segment",
                  "public_example": "Show this example on the public entry"}
        help_texts = {"public_example": "This shares the selected segment’s transcript and IPA on the published entry."}
        widgets = {"example_translation": forms.Textarea(attrs={"rows": 3})}

    def clean_entry_id(self):
        entry_id = self.cleaned_data["entry_id"]
        if entry_id:
            entry = Entry.objects.filter(pk=entry_id).first()
            if entry is None:
                raise forms.ValidationError("Choose an entry from the results.")
            return entry
