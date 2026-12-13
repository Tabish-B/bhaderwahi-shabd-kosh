import json
from pathlib import Path
from shutil import copyfile


root = Path(__file__).resolve().parent.parent
source = root / "public_dictionary"
assets = root / "lexicon" / "static" / "lexicon"
target = root / "_site"
target.mkdir(exist_ok=True)

public_fields = {"id", "headword", "spelling", "ipa", "part_of_speech", "meaning_hi", "meaning_en", "variants", "voice"}
words = json.loads((source / "words.json").read_text(encoding="utf-8"))
for word in words:
    if word.keys() - public_fields:
        raise ValueError("The word snapshot contains fields outside the public dictionary export.")

for name in ("index.html", "word.html", "dictionary.js", "words.json"):
    copyfile(source / name, target / name)
for name in ("style.css", "site-menu.js", "word-strokes.js", "tiro-devanagari-hindi.ttf", "tiro-OFL.txt", "inter-variable.woff2",
             "inter-OFL.txt", "shabd-kosh-logo.png", "shabd-kosh-icon.png"):
    copyfile(assets / name, target / name)

brush_target = target / "brush"
brush_target.mkdir(exist_ok=True)
for name in ("engine.mjs", "harfbuzz.wasm", "tillana.ttf", "tillana-12e48378.ttf",
             "Tegaki-LICENSE.txt", "HarfBuzz-LICENSE.txt", "HarfBuzz-COPYING.txt", "Tillana-OFL.txt"):
    copyfile(assets / "brush" / name, brush_target / name)

public_voices = set()
for word in words:
    if "voice" in word:
        name = f"{int(word['id'])}.mp3"
        if word["voice"] != name:
            raise ValueError("Unexpected public clip name")
        (target / "voices").mkdir(exist_ok=True)
        copyfile(source / "voices" / name, target / "voices" / name)
        public_voices.add(name)

for old_clip in (target / "voices").glob("*.mp3"):
    if old_clip.name not in public_voices:
        old_clip.unlink()

(target / ".nojekyll").touch()
