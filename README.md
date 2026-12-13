# Bhaderwahi Shabd Kosh

Bhaderwahi Shabd Kosh is a dictionary and listening resource for Bhaderwahi. It is an initiative of the University of Jammu, funded by DST–SHRI. Visitors can browse Devanagari word forms, IPA readings, meanings, and pronunciation clips cleared for publication.

- [Browse the dictionary](https://bhaderwahidictionary.pages.dev/)
- [Contact project staff on GitHub Discussions](https://github.com/Tabish-B/bhaderwahi-shabd-kosh/discussions)
- [Staff sign-in](https://bhaderwahi-editor.onrender.com/staff/login/)

## Public data and research materials

This public repository contains the application code and the dictionary fields exported for publication. The Pages build uses the published word list and includes only pronunciation clips referenced by it. Original ELAN files, full recordings, private review records, editor backups, and credentials belong in access-controlled project storage. Keep those materials out of Git, deployment archives, and public GitHub posts.

Use GitHub Discussions for public questions, corrections, and suggestions about the dictionary. Staff access and source material requests should go through the project’s internal channels.

## Run locally

Requires Python 3.10 or newer and FFmpeg with `ffprobe` and MP3 encoding support.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Sign in through **Editor sign in**. To give a colleague their own login, use the Django administration at `/admin/` to add a user and enable **Staff status**. Staff accounts can use the dictionary workspace. Administration of users requires a superuser or Django user-management permissions.

## Import and review

1. In **Import EAF**, enter a stable recording ID and upload the EAF and its matching audio. Enter the exact Devanagari and optional IPA tier names, or use a saved preset. Select word alignment only when the timestamps isolate individual words.
2. Open a candidate in the **Review queue**. Listen to its segment and check both tiers. Link an existing entry or create a draft with the Hindi meaning, optional English meaning, IPA, part of speech, and variants.
3. Publish reviewed entries from **Entries**. Enable any reviewed example on its review page. To make examples playable by visitors, enable public audio for their recording in the workspace. The public endpoint serves only the annotated clip.
4. Import new recordings under new IDs. For a corrected EAF, reuse the recording ID and omit the audio upload. An already imported EAF with the same mapping creates no duplicate batch. A correction preserves entry links for candidates whose annotation ID, token, and repetition number still match. Changed candidates return to review and removed candidates drop out of the active queue. Historical segment text, timing, and IPA are kept in the database.
5. Download reviewed vocabulary and recording/annotation references via **Export CSV** in the workspace.

The importer supports a single standard ELAN annotation document with both tiers or separate Devanagari and IPA EAFs on the same audio timeline. It pairs IPA by an explicit annotation reference within one document, or by a unique exact time interval. Ambiguous or unmatched IPA is left blank. For sentence-level tiers, the importer proposes tokens and retains each full source segment as evidence. Reviewers enter word-level IPA themselves where the source only has sentence-level IPA.

Word pages show a static Devanagari heading and a separate [Tegaki](https://github.com/gkurt/tegaki) brush animation using the Tillana font and HarfBuzz shaping. The paths are inferred from font contours, and automatic playback respects reduced-motion settings. The bundle under `lexicon/static/lexicon/brush/` exports `TegakiEngine` and `tillana` from `tegaki@1.1.0`, with the `tegaki/shaper-harfbuzz` default shaper registered using `harfbuzzjs@1.6.2`. It was built as a browser ES module with `esbuild@0.27.2` using `--bundle --minify --format=esm --platform=browser --external:module '--external:node:*'`. Its font files, WASM, and license notices must travel with the bundle.

## Data and hosting

Run `python3 scripts/build_public_site.py` to assemble the public site in `_site`. The GitHub Pages workflow deploys this build from `main`. The primary Cloudflare Pages site uses a direct upload of that same build.

The public GitHub Pages site serves the published word list in `public_dictionary/words.json`. Use the local editor to add meanings, then run `python manage.py export_site_words public_dictionary/words.json` and push the updated snapshot to `main` to refresh the site. The authenticated editor and CSV export run in Django. Give each JRF a separate staff account through Django administration.

Pronunciation uploads use private media storage. To export public word clips, mark each clip as cleared by its speaker and run the export with `--include-voices`. This copies only cleared clips attached to published words. Review the generated clips before committing them along with the snapshot. The Pages workflow uploads only clips referenced by that snapshot.

To add word forms locally from ELAN, run `python manage.py seed_words /path/to/eaf-folder` after migrating. The command extracts Devanagari forms from Tier 1 and identifies headwords and explicit IPA in Tier 3. It preserves existing meanings and draft visibility. Review the forms and any IPA before adding definitions.

The app starts with an empty dictionary. SQLite and uploaded audio live below the Git-ignored `data/` directory by default. Back up that directory to preserve both dictionary data and recordings. Use `SHABDKOSH_DATA_DIR` to point to persistent storage. Keep the recordings directory outside any public file server.

For hosting, set `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS` (comma-separated hosts), run migrations and `collectstatic`, and serve the WSGI app over HTTPS with the collected static files. If needed, configure `DJANGO_CSRF_TRUSTED_ORIGINS` with comma-separated trusted origins. The built-in development server is for local testing.

For an internet-facing editor, use Python 3.11 or newer, install `requirements-hosted.txt`, and set `DJANGO_SETTINGS_MODULE=shabdkosh.hosted_settings` in both the web app and management console. Set `SHABDKOSH_DATA_DIR` to private persistent storage and configure HTTPS redirection at the host. On PythonAnywhere, enable **Force HTTPS** and set `SHABDKOSH_PLATFORM=pythonanywhere` to use the platform's client IP header for login throttling. Serve only `staticfiles/` under `/static/`. Keep the database, recordings, and configuration outside the static mapping.

After migrating a fresh hosted database, run `python manage.py bootstrap_public_words public_dictionary/words.json` to initialize it from the published word list. Create a new host-specific administrator using `python manage.py createsuperuser`. This imports only dictionary fields and leaves local user accounts, ELAN data, and recordings on the original machine.

The Render deployment uses `render.yaml` and the Dockerfile. Provide the connection URL of a Neon PostgreSQL database and credentials scoped to a private Neon Object Storage bucket as the environment values requested by the Blueprint. The editor accesses audio through its authenticated application routes. Free Render services can sleep, so the first request after inactivity may take longer.

To move an existing editor, use the old host's Django settings to run `python manage.py editor_bundle --export /private/editor.zip`. Transfer the bundle through a private channel and run `python manage.py editor_bundle --restore /private/editor.zip` against the migrated, empty destination. When using the Render settings locally, set `PGSSLROOTCERT` to a trusted system CA bundle if your operating system stores it elsewhere, such as `/etc/ssl/cert.pem` on macOS. The bundle contains staff password hashes, saved dictionary work and any private source review data or media already stored in that editor. Treat it as a private database backup. The command excludes browser sessions and login history.

Run the automated checks with `python manage.py test`.
