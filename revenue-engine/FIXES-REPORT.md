# Local Clipper — test the existing implementation + three proven fixes

Date: 30 Nov 2026. Intended branch: `fix/clipper-three-fixes` (from `main`).
**Status: NOT pushed yet.** The code is complete and tested (see below),
but the GitHub write approval for creating the branch timed out
unanswered, so no branch exists, nothing was pushed, and no PR is open.
To finish: approve the pending GitHub write approval (or re-request it),
then create the branch, push the 8 files listed below via `push-files`,
and open the PR. Related: `BUILD-REPORT.md` (the parallel
`local_clipper/` package built earlier — kept local-only as reference,
NOT part of this change).

## What happened first (correction)

An earlier finding claimed `revenue-engine` had no code — only documents.
That was wrong: the local copy had been downloaded per file from the
module root only, so the `clipper/` subdirectory never arrived. The real
implementation exists on `main` at `revenue-engine/clipper/` (app.py,
core.py, jobs.py, media_analysis.py, reframing.py, semantic_selection.py,
diarization.py, tests, Docker/Caddy, saas/). This change works on that
implementation instead of duplicating it.

## Baseline: the existing code, tested before any fix

Synced `clipper/` from `main` (32/32 files, byte sizes verified against
the GitHub tree). Then, on this VM (CPU-only, Python 3.12, ffmpeg 8.1.2):

| Check | Result |
|---|---|
| Unit + smoke suite (`python -m unittest discover -s tests`) | 26 tests, OK (2 skipped: E2E smoke tests need `RUN_VIDEO_E2E=1`) |
| Real-video E2E smoke (`RUN_VIDEO_E2E=1`, NASA interview, base model) | OK — 69.0 s source, 162 words, 10.0 s inference, WER 0.183, 9:16 render validated |
| Si Stick long video (270 s, 720x1280) end-to-end, original defaults | 537 words in 37.4 s; 4 candidates; 2 clips rendered 1080x1920 and ffprobe-validated |

Two defects reproduced on the Si Stick video with the original defaults:

1. **Misheard names in captions.** Raw base-model transcript: "Sistik"
   4x + "sistik" 9x (13x total), "Si Stick" 0x; "menolis" 1x.
2. **Caption collision.** At the original default caption position the
   burned-in captions land on top of text the source video itself burns
   in near the bottom ("Bangun siang, main HP, tidur lagi." /
   "Coba dulu satu hari, satu hari saja.") — letters stacked, unreadable.
   Frames checked visually in both clips.

Not tested: `test_transcription_smoke` (needs `espeak-ng`, not installed
on this VM — it skips). Scene detection / diarization / semantic ranking
were not exercised (optional models not installed); `detect_subject_center`
was exercised by the NASA smoke test after installing
`opencv-python-headless` locally (not part of this change).

## The three fixes

### 1. Pin PyAV: `av==12.3.0` in `requirements-clipper.txt`

A fresh install pulls PyAV 19, which breaks faster-whisper's
`decode_audio` (`av.open() got an unexpected keyword argument
'metadata_errors'`). 12.3.0 is the newest version verified working here
(faster-whisper 1.2.1 + ctranslate2 4.9.1 in the test venv).

### 2. Glossary correction (`clipper/glossary.py`, new; hooked into `app.py`)

- New module `glossary.py`: `DEFAULT_GLOSSARY` with the proven
  mishearings (`Sistik`/`sistik`/`cystik`/`Cystik`/`Indisistik` ->
  `Si Stick`, `menolis` -> `menulis`, `bacav` -> `baca`,
  `di syplin`/`syplin` -> `disiplin`, `substribetinah` ->
  `subscribe Tina`), `correct_word` / `correct_text` /
  `apply_glossary` (word level, timestamps and speakers preserved,
  words stripped), `load_glossary` / `save_glossary`.
- Configurable: a `glossary.json` next to `glossary.py` merges over the
  defaults.
- `app.py::run_analysis` applies the glossary after transcription (and
  after diarization). The word error rate is still measured on the **raw**
  transcription, before correction, so it keeps measuring model quality.
- New tests: `tests/test_glossary.py` (11 tests).

Verified on the Si Stick video: corrected transcript has "Si Stick" 13x,
"Sistik"/"sistik" 0x, "menolis" 0x / "menulis" 1x, timestamps unchanged;
rendered SRTs contain "Si Stick" and no "Sistik".

### 3. Caption position default: MarginV 60, not 24 (`core.py`, `app.py`)

- `core.render_clip`: default `caption_margin_v` 24 -> **60**, allowed
  range 60 -> **8..100**.
- `app.py` sidebar: Lower/Middle/Higher now map to 60/80/100
  (was 16/28/40); default stays "Lower" = 60.
- **Why 60 and not 400:** the value proven in the earlier test run
  (400) was in *real output pixels* — that driver wrote its own ASS
  files with `PlayResY: 1920`. This codebase burns SRT through ffmpeg's
  `subtitles` filter, which converts SRT to ASS with PlayResY=288, so
  one MarginV unit scales by 1920/288 = 6.67 real px at 1080x1920
  output. A literal 400 here pushes captions off the top of the frame
  (verified: a controlled render at MarginV 400 shows no caption at
  all, while 24/100/200 place it at rows 1684/1178/511). 60 units is
  ~= 400 real px of clearance — the same proven position, expressed in
  this path's units. The scaling is documented in a comment in
  `core.py` so the next person does not repeat the mistake.
- New tests in `tests/test_core.py`: default is 60; 0 and 101 are
  rejected.

Verified visually on the Si Stick video (same two clips as the baseline
run): captions now sit above the source's baked-in bottom text with a
clear gap — "ada, tapi semuanya selalu ditunda besok," and "coba dulu
satu hari, satu hari saja," are both fully readable, and the baked-in
lines below them are untouched. Trade-off, stated honestly: at this
height the captions cross the scene (bed/characters) instead of the
baked-in text; they stay readable, but this is a position compromise
for sources that burn their own subtitles, not a perfect layout.

## Test results after the fixes

| Check | Result |
|---|---|
| Full suite (`python -m unittest discover -s tests`) | **39 tests, OK** (2 skipped, same E2E gating as baseline) |
| Real-video E2E smoke (`RUN_VIDEO_E2E=1`) | OK — same metrics (WER 0.183, 10.2 s inference); render used the new default position and still validated 9:16 |
| Si Stick end-to-end (glossary + new default) | 2 clips 1080x1920, ffprobe-validated; frames viewed, no collision; glossary counts as above |

## Files changed (this branch)

- `revenue-engine/clipper/glossary.py` (new)
- `revenue-engine/clipper/requirements-clipper.txt` (av pin)
- `revenue-engine/clipper/core.py` (MarginV default 60, range 8..100)
- `revenue-engine/clipper/app.py` (glossary hook, WER order, position map)
- `revenue-engine/clipper/tests/test_glossary.py` (new)
- `revenue-engine/clipper/tests/test_core.py` (2 new tests)
- `revenue-engine/clipper/README.md` (glossary + caption position notes)

Not changed: the parallel `local_clipper/` package and root `app.py`
from the earlier build (local reference only), `outputs/`, `.venv/`.
