from unicodedata import normalize


INITIALS = "अ आ इ ई उ ऊ ऋ ए ऐ ओ औ अं अः क ख ग घ ङ च छ ज झ ञ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ क्ष त्र श्र ज्ञ".split()
MATRAS = "ा ि ी ु ू ृ ॄ ॅ ॉ े ै ो ौ ं ँ ः".split()
INITIAL_ORDER = {letter: index for index, letter in enumerate(INITIALS)}


def initial_of(word):
    base = normalize("NFD", word).replace("\u093c", "").replace("\u200d", "").replace("\u200c", "")
    return next((letter for letter in (base[:3], base[:2], base[:1]) if letter in INITIAL_ORDER), "")


def browse_entries(entries, options):
    letter = options.get("letter", "")
    matra = options.get("matra", "")
    order = options.get("order", "")
    letter = letter if letter in INITIAL_ORDER else ""
    matra = matra if matra in MATRAS else ""
    order = "desc" if order == "desc" else "asc"
    if matra:
        entries = entries.filter(headword__contains=matra)
    entries = [(initial_of(entry.headword), entry) for entry in entries]
    entries = [pair for pair in entries if not letter or pair[0] == letter]
    entries.sort(key=lambda pair: (INITIAL_ORDER.get(pair[0], len(INITIALS)), pair[1].headword),
                 reverse=order == "desc")
    return [entry for _, entry in entries], {
        "initials": INITIALS, "matras": MATRAS, "letter": letter, "matra": matra, "order": order,
    }
