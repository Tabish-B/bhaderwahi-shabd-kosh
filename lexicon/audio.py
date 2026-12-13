import json
import subprocess
from hashlib import sha256
from math import ceil, isfinite
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile, TemporaryFile

from .elan import ImportProblem


FORMATS = {"wav": "wav", "mp3": "mp3", "flac": "flac", "ogg": "ogg",
           "opus": "ogg", "m4a": "mov", "aac": "aac", "webm": "matroska"}
MAX_WORD_VOICE_MS = 15_000


def probe(upload):
    extension = Path(upload.name).suffix.lower().lstrip(".")
    if extension not in FORMATS:
        raise ImportProblem("Choose WAV, MP3, FLAC, Ogg, Opus, M4A, AAC, or WebM audio.")
    digest = sha256()
    with NamedTemporaryFile() as source:
        for chunk in upload.chunks():
            digest.update(chunk)
            source.write(chunk)
        source.flush()
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                 "-f", FORMATS[extension], "-select_streams", "a",
                 "-show_entries", "stream=codec_type:format=duration",
                 "-of", "json", source.name],
                capture_output=True, timeout=30, check=True,
            )
            metadata = json.loads(result.stdout)
            duration = float(metadata["format"]["duration"])
            if not metadata["streams"] or not isfinite(duration) or duration <= 0:
                raise ValueError
        except FileNotFoundError as error:
            raise ImportProblem("Install FFmpeg to import audio.") from error
        except (subprocess.SubprocessError, ValueError, KeyError) as error:
            raise ImportProblem("The audio could not be read. Try exporting it as a WAV file.") from error
    upload.seek(0)
    return digest.hexdigest(), ceil(duration * 1000)


def clip(recording, start_ms, end_ms):
    source = recording.audio
    try:
        path = Path(source.path)
    except NotImplementedError:
        with source.open("rb") as stored, NamedTemporaryFile(suffix=Path(source.name).suffix) as temporary:
            copyfileobj(stored, temporary)
            temporary.flush()
            return clip_path(Path(temporary.name), start_ms, end_ms)
    return clip_path(path, start_ms, end_ms)


def word_voice(upload):
    _, duration = probe(upload)
    if duration > MAX_WORD_VOICE_MS:
        raise ImportProblem("Use a pronunciation clip of 15 seconds or less.")
    with NamedTemporaryFile(suffix=Path(upload.name).suffix.lower()) as source:
        for chunk in upload.chunks():
            source.write(chunk)
        source.flush()
        try:
            with clip_path(Path(source.name), 0, duration) as encoded:
                return encoded.read()
        except (OSError, subprocess.SubprocessError) as error:
            raise ImportProblem("Could not prepare the pronunciation clip.") from error


def clip_path(path, start_ms, end_ms):
    output = TemporaryFile()
    try:
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
             "-f", FORMATS[path.suffix.lstrip(".")], "-ss", f"{start_ms / 1000:.3f}",
             "-i", str(path), "-map", "0:a:0", "-t", f"{(end_ms - start_ms) / 1000:.3f}",
             "-map_metadata", "-1", "-vn", "-ac", "1", "-ar", "24000", "-c:a", "libmp3lame",
             "-f", "mp3", "pipe:1"],
            stdout=output, stderr=subprocess.DEVNULL, timeout=45, check=True,
        )
        output.seek(0)
    except (OSError, subprocess.SubprocessError):
        output.close()
        raise
    return output
