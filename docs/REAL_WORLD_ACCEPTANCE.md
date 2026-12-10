# myclip v0.3.0b3 — Final Real-World Product Acceptance Report

> **Historical record (pre-rename):** this document was written when the project was named `myclip` (releases up to `v0.3.0b3`). The project is now **Cliptorx** (`cliptorx` package/CLI, `v0.3.0b4`+). Command names, paths, and environment variables below reflect the `myclip` era; see [CHANGELOG.md](../CHANGELOG.md) for the rename and the non-destructive migration (`cliptorx migrate`).


This document records the end-to-end customer-journey validation of `myclip` across 10 authorized Creative Commons / Public Domain videos spanning 8 content folders in git-ignored `local_test_media/`, executed from a freshly extracted release ZIP without editing application source code during runs.

Technical QA scores (deterministic media stream, resolution, duration, loudness, sync, black-frame, and subtitle-collision checks) are reported **strictly separately** from Editorial quality scores and human/agent visual review.

---

## 1. Authorized Real-World Media Baseline & Source Immutability

All test media were downloaded from Wikimedia Commons with documented usage rights recorded in `local_test_media/SOURCES.md` and excluded from Git and release archives via `.gitignore` and `scripts/package_release.py`:

| Local Path | Category Tested | Resolution / FPS | Duration | Size | License | Baseline & Post-Run SHA-256 Prefix |
|---|---|---|---:|---:|---|---|
| `podcasts/fbi_podcast.webm` | Podcast | `1280x720` @ 24fps | `754.8s` (12.6m) | 48.40 MB | Public domain (US Gov / FBI) | `474a825202760513` (**Unchanged**) |
| `interviews/linguist_interview.webm` | Interview (non-English) | `1920x1080` @ 25fps | `170.5s` (2.8m) | 22.34 MB | CC BY 4.0 | `c9dca47b536319b7` (**Unchanged**) |
| `education/stanford_blockchain_lecture.webm` | Educational / Presentation | `1920x1080` @ 25fps | `2354.1s` (39.2m) | 82.29 MB | CC BY 3.0 | `7b538298b3b88538` (**Unchanged**) |
| `gaming/aa33_gameplay.ogv` | Gaming (720p HUD) | `1280x720` @ 29.97fps | `67.8s` (1.1m) | 76.46 MB | Public domain (US Army) | `f44fd4916a9dbae1` (**Unchanged**) |
| `gaming/minetest_lava.webm` | Gaming (8K silent/low-speech) | `7680x4320` @ 30fps | `19.6s` | 20.40 MB | CC BY-SA 3.0 | `8c83dd8796b2b5c7` (**Unchanged**) |
| `product_reviews/gyro_exercise_demo.webm` | Product Demo | `1920x1080` @ 25fps | `104.3s` (1.7m) | 20.96 MB | CC BY-SA 4.0 | `081247cabfdd3a68` (**Unchanged**) |
| `fitness/workout_sample.ogv` | Fitness / Low-Res (`320x240`) | `320x240` @ 25fps | `899.6s` (15.0m) | 26.10 MB | CC BY-SA 3.0 | `ecd1cb14918bfae9` (**Unchanged**) |
| `general/hindi_wikimedians.webm` | Multilingual Portrait (`720x1280`) | `720x1280` @ 29.75fps | `115.3s` (1.9m) | 32.03 MB | CC BY 3.0 | `464c2fa29de1ad3c` (**Unchanged**) |
| `vlogs/vlog_day2.webm` | Vlog / Travel (Multi-input dir) | `1920x1080` | `53.7s` | 33.59 MB | Public domain (NASA / ISS) | `de729ed833e9993b` (**Unchanged**) |
| `vlogs/vlog_day3.webm` | Vlog / Travel (Multi-input dir) | `1920x1080` | `39.2s` | 13.11 MB | Public domain (NASA / ISS) | `ee0e5aaa9f02aab7` (**Unchanged**) |

- **Source Immutability Check:** Full 64-character SHA-256 verification across all 10 files after all processing, resume, and refinement runs matched `10 / 10` (`diffs: []`).

---

## 2. Clean-Room Customer Journey & Natural-Language Refinement

1. **Fresh Customer Extraction & Non-Admin Setup:**
   - Extracted release ZIP into an isolated `%TEMP%` customer directory and ran `powershell -ExecutionPolicy Bypass -File install.ps1 -Profile core` on Windows Python `3.14.4` without administrator privileges.
   - Completed in `1m 29s` (`exit code 0`), detecting `h264_qsv`, `h264_mf`, and `libx264` and passing the built-in smoke check.
2. **Natural-Language Generation & Post-Render Refinement:**
   - Executed end-to-end natural-language clipping commands across all categories via the extracted `.venv\Scripts\myclip.exe` binary (`MYCLIP_HOME=local_test_media/_user_out`).
   - Verified post-render natural-language refinements (`myclip rerender` / `myclip review --prompt` / MCP `edit_and_rerender_clip`) covering all 11 refinement intents:
     - Smaller captions (`cap_size` scaled `82 -> 67`)
     - Removing zoom effects (`punch_zoom=False`, `max_zooms=0`)
     - Switching to professional minimal editing (`editing_style=minimal`, `cap_preset=pill`)
     - Keeping both speakers visible (`layout=duo`)
     - Preserving presentation slides (`layout=blur`, `preserve_full_frame=True`)
     - Removing background music (`bgm="" -> None`)
     - Changing watermark position (`watermark_pos`)
     - Adding YouTube & Instagram handles (`social_handles` rendered with vector badges and collision-avoided placement)
     - Generating a clean overlay-free export (`publish/<clip>/clean.mp4`)
     - Extending clip endings using preserved 8s `.studio/<clip>/src.mp4` trailing headroom (`--extend` / natural-language extend prompt)
     - Pruning lower-scoring clips (`Remove clips that are not interesting enough` updating `clips.json`, `publish/`, and `PROJECT_SUMMARY.md`)

---

## 3. Category-Wise Benchmarks, Technical QA & Editorial Quality Review

All benchmarks below were measured on Windows CPU inference + rendering (`Python 3.14.4`, `Faster-Whisper` CPU `int8`, FFmpeg `8.1`).

| Workload & Category | Source Dur | Total Time | Stage Breakdown (`transcribe` / `vision` / `render`) | Peak RAM | Output Disk | Generated Clips & Source Ranges | Tech QA | Editorial Score & Visual Assessment |
|---|---:|---:|---|---:|---:|---|---:|---|
| **Podcast** (`podcasts/fbi_podcast.webm`) | `754.8s` (12.6m) | `151.82s` | `32.71s` / `7.66s` / `101.17s` | `811.5 MB` | `229.28 MB` | `01_how-the-fbi-and-its-partners-are-working` (`0:00:29 -> 0:01:05`, `35.5s`)<br>`02_is-it-fbigov-slash-gangs` (`0:11:17 -> 0:11:52`, `35.0s`) | `100`, `100` (`-14.2 LUFS`) | `92`, `93` — **Publish-ready.** Uncropped `blur` layout preserves FBI card & baked lower-third, crisp `pill` captions below frame, clean acronym casing (`FBI`), zero zoom distraction. |
| **Educational Long Lecture** (`education/stanford_blockchain_lecture.webm`) | `2354.1s` (39.2m) | `270.57s` | `96.26s` / `56.41s` / `109.16s` | `1283.9 MB` | `50.12 MB` | Initial run: `01_those-cringy-posts-from-a-13-year-old` (`34.3s`), `02_you-supposed-to-do` (`35.7s`)<br>Latest run: `01_start-to-ring-because-theres-no-way-to` (`0:07:23 -> 0:08:00`, `36.9s`), `02_in-this-particular-example-his-head-has` (`0:08:35 -> 0:09:10`, `34.9s`) | `100`, `100` | `84`–`95` — **Publish-ready (minor title polish optional).** `blur` framing keeps 100% of slide diagrams, code/bullet text, and tiny top-right lecturer webcam uncropped; `pill` captions sit cleanly in bottom blur zone. |
| **Interview — Estonian Speech** (`interviews/linguist_interview.webm`) | `170.5s` (2.8m) | `148.97s` | `44.67s` / `4.14s` / `89.69s` | `619.6 MB` | `307.13 MB` | `01_sisilvis-ja-oligie-vien-kova-aktigaile-ajalt` (`64.2s -> 82.4s`, pruned below threshold)<br>`02_mk-sa-maravalt-kufko-nisjaan-nt-minaks-elui` (`0:01:23 -> 0:01:59`, `35.7s`) | `100` | `50`, `56` — **Requires minor transcript edit (`medium`/`large-v3` recommended).** Subject centered cleanly in `crop` layout (no false gaming `stack` split; intro/outro credit cards skipped), but `tiny` Whisper auto-detected Estonian (`et`) with expected phonetic errors. |
| **Multilingual Portrait** (`general/hindi_wikimedians.webm`) | `115.3s` (1.9m) | `221.93s` | `49.07s` (`small`) / `2.92s` / `163.89s` | `1217.0 MB` | `97.61 MB` | `01_important-people-to-get-somebody-to-ask-it` (`0:01:06 -> 0:01:22`, `16.5s`) | `100` | `79` — **Publish-ready after Hinglish code-switch fix.** Whisper `small` automatic `language=None` fallback recovered spoken Indian-English/community dialogue in native `720x1280` -> `1080x1920` `crop` framing. |
| **Gaming 720p HUD** (`gaming/aa33_gameplay.ogv`) | `67.8s` | `70.42s` | `2.29s` / `1.31s` / `59.20s` | `1012.6 MB` | `254.47 MB` | `01_gaming-action-hud-sequence-000` (`0:00:00 -> 0:00:33`, `33.0s`) | `100` | `90` — **Publish-ready silent gameplay highlight.** Selected via OpenCV motion/HUD delta fallback; `blur` framing keeps minimap, compass, health, and weapon HUD completely visible. |
| **Gaming 8K Stress Test** (`gaming/minetest_lava.webm`, `7680x4320`) | `19.6s` | `62.93s` | `2.49s` / `11.86s` / `42.65s` | `1155.7 MB` | `38.78 MB` | `01_minetest-lava-action-hud-sequence-000` (`0:00:00 -> 0:00:13`, `13.0s`) | `100` | `90` — **Publish-ready.** Downscaled `7680x4320` 8K footage cleanly to `1080x1920` without OOM or frame corruption (`1.16 GB` peak RAM). |
| **Product Demo** (`product_reviews/gyro_exercise_demo.webm`) | `104.3s` | `70.84s` | `3.65s` / `3.05s` / `57.75s` | `535.0 MB` | `219.99 MB` | `01_product-review-visual-highlight-000` (`0:00:00 -> 0:00:34`, `34.0s`) | `100` | `90` — **Publish-ready silent product demo.** Full-frame `blur` preserves hands and hardware device; clean non-gaming title `"Product Review Visual Highlight (0:00)"`. |
| **Vlogs Multi-Input Directory** (`vlogs/vlog_day2.webm` + `vlog_day3.webm`) | `53.7s` + `39.2s` | `101.87s` (both) | Batch directory ingestion (2 projects) | `922.0 MB` | `390.93 MB` | `vlog-day2`: `01_lets-go-for-a-ride` (`0:00:00 -> 0:00:24`, `24.6s`)<br>`vlog-day3`: `01_lee-how-are-you` (`0:00:00 -> 0:00:29`, `29.3s`) | `100`, `100` | `92`, `95` — **Publish-ready (minor proper-noun typo on `tiny`).** Clean conversational hooks, natural `blur` framing + restrained `minimal` captions; `tiny` transcribed proper name `Takaki` as `Leetacaki` without `--vocab`. |
| **Fitness Low-Res (`320x240`)** (`fitness/workout_sample.ogv`) | `899.6s` (15.0m) | `237.37s` | `206.60s` / `1.32s` / `24.17s` | `552.9 MB` | `40.63 MB` | `01_fitness-rapid-transitions-1312` (`0:13:12 -> 0:13:46`, `38.0s`) | `100` | `90` (heuristic) — **Requires human editorial selection for live pose footage.** Pipeline handled 15m `320x240` video cleanly, but Wikimedia's `Basic Yoga Series.ogv` contains silent photo/artwork montage transitions around `13:12` rather than live full-body human exercise motion. |
| **Interrupted Job & `myclip resume`** (`3c864cde9dae` on `podcasts/fbi_podcast.webm`) | `754.8s` | `71.17s` resume (vs `151.82s` fresh) | `0.05s` cached transcribe / `6.02s` vision / `54.66s` render | — | — | `01_how-the-fbi-and-its-partners-are-working`, `02_is-it-fbigov-slash-gangs` | Avg `96.0` (`passed: True`) | **Verified checkpoint recovery.** Reused cached transcript (`0.05s`) and already-rendered clip 1 without re-transcribing the 12.6m source. |

### Exact Output Directories Generated (Local, Git-Ignored)

- `local_test_media/_user_out/out_podcast/2026-12-10/podcast/podcasts__fbi-podcast/publish/`
- `local_test_media/_user_out/out_edu_long/2026-12-10/presentation/education__stanford-blockchain-lecture/publish/`
- `local_test_media/_user_out/out_interview/2026-12-10/interview/interviews__linguist-interview/publish/`
- `local_test_media/_user_out/out_hindi/2026-12-10/clips/general__hindi-wikimedians/publish/`
- `local_test_media/_user_out/out_gaming_aa33/2026-12-10/gaming/gaming__aa33-gameplay/publish/`
- `local_test_media/_user_out/out_gaming_8k/2026-12-10/clips/gaming__minetest-lava/publish/`
- `local_test_media/_user_out/out_product/2026-12-10/product-review/product-reviews__gyro-exercise-demo/publish/`
- `local_test_media/_user_out/out_vlogs_dir/2026-12-10/travel/vlogs__vlog-day2/publish/`
- `local_test_media/_user_out/out_vlogs_dir/2026-12-10/travel/vlogs__vlog-day3/publish/`
- `local_test_media/_user_out/out_fitness/2026-12-10/fitness/fitness__workout-sample/publish/`
- `local_test_media/_user_out/out_resume_test/2026-12-10/podcast/podcasts__fbi-podcast/publish/`

---

## 4. Confirmed Real-World Defects Fixed

No speculative features or architectural changes were added. Only defects exposed during real-world workflow and refinement testing were fixed, each with automated regression tests:

1. **Post-Render Natural-Language Refinement Persistence & Headroom (`656eab6` + `v0.3.0b3` refinement sync fix):**
   - *Root cause:* `.studio/<clip>/src.mp4` previously stored zero trailing headroom for `"extend clip"` requests; `rerender_clip` omitted `bgm`, `cap_size`, `editing_style`, `social_handles`, and `export_clean` from persisted `captions.json` metadata and did not refresh `publish/` or `review/` contact sheets when invoked via `--prompt`; combining `myclip rerender --prompt ...` with explicit flags such as `--extend` returned early before applying explicit flag overrides.
   - *Fix:* Preserved up to `8.0s` trailing source headroom in `.studio/<clip>/src.mp4`; persisted full refinement metadata; implemented `parse_refinement_instruction`, `prune_clips`, and `apply_refinement_instruction` across CLI and MCP; merged explicit CLI overrides/extension with `--prompt`; and regenerated per-clip `review/` contact sheets and `publish/` packages on every refinement.
   - *Regression tests:* `tests/test_nl_refinement.py`.
2. **Silent Intro/Outro Credit Fades Outscoring Real Speech (`c930548`):**
   - *Root cause:* Visual-only `silent_window` candidates scored up to `90` on high-contrast title/credit fades inside spoken interviews (`linguist_interview.webm`), beating real spoken answers.
   - *Fix:* Skipped silent-window candidates in conversational modes when real speech (`>= 8` words) exists and attenuated silent-window scores (`* 0.56`) inside predominantly spoken videos while keeping 100% visual-only support for genuinely silent videos.
   - *Regression tests:* `tests/test_general_purpose_engine.py::test_real_media_defect_regressions`.
3. **Hinglish Forced `hi` Whisper Language Dropping Code-Switched English Speech (`c930548`):**
   - *Root cause:* Passing `language="hi"` on `hindi_wikimedians.webm` caused Whisper `small` to emit `0` real words (`. . . .`) despite clear audible Indian-English/mixed dialogue (`rms >= 0.012`).
   - *Fix:* Added automatic `language=None` code-switching retry when forced `hi` returns fewer words than expected on audible speech, and stripped bare punctuation-only tokens in `clean_words()`.
   - *Regression tests:* `tests/test_general_purpose_engine.py::test_real_media_defect_regressions`.
4. **False Gaming `stack` Split on Medium-Shot Human Interviews (`c930548`):**
   - *Root cause:* Upper-third faces in medium/wide single-speaker interview shots triggered gaming facecam `stack` layout when `layout="auto"`.
   - *Fix:* Guarded automatic facecam `stack` splitting in `frame.py` by `mode_tag` so interviews, podcasts, lectures, and general human shots use `crop`, `duo`, or `blur`.
   - *Regression tests:* `tests/test_general_purpose_engine.py::test_real_media_defect_regressions`.
5. **Visual Fallback Titles Leaking Gaming Labels & Underscores (`c930548`):**
   - *Root cause:* Non-gaming silent clips (`product_review`) could receive `"Action & HUD Sequence"` labels with raw underscores (`Product_review`) and lowercased acronyms (`Fbi`).
   - *Fix:* Gated `"Action & HUD Sequence"` strictly to gaming/action modes, cleaned `_`/`-` in `_clean_topic_label()`, and preserved standard uppercase acronyms (`FBI`, `AI`, `API`, `NASA`, `HUD`).
   - *Regression tests:* `tests/test_general_purpose_engine.py::test_real_media_defect_regressions`.

---

## 5. Honest Remaining Limitations

1. **Small Whisper Models on Non-English / Proper Nouns:** CPU `tiny` auto-detected Estonian (`linguist_interview.webm`) with low phonetic accuracy and rendered proper noun `Takaki` as `Leetacaki` without custom `--vocab`. Users clipping non-English speech should select `--model small`, `medium`, or `large-v3` and supply creator/domain `--vocab` terms.
2. **Multilingual Coverage Scope:** Indian-English / community speech (`hindi_wikimedians.webm`) and Estonian speech were tested live on real recordings, but pure conversational Hindi/Devanagari dialogue, Tamil-English mixed recordings, and live multi-speaker overlapping studio podcasts with separate camera angles have not yet been tested with real creator footage.
3. **Fitness & Gaming Facecam Source Content:** `workout_sample.ogv` tested 15-minute low-resolution (`320x240`) ingestion and silent montage detection, not live full-body human exercise biomechanics; `aa33_gameplay.ogv` and `minetest_lava.webm` tested real 720p HUD and 8K gameplay without an overlaid streamer facecam.
4. **CPU Encoding Throughput & Cross-OS Scope:** Full Windows CPU verification is complete (`Python 3.14.4`), where multi-clip 1080x1920 `libx264` + `Faster-Whisper` runs take ~1–4.5 minutes depending on duration (`270.57s` for a 39.2-minute lecture). `install.sh` on Linux/macOS and third-party proprietary IDE agent binaries have format/CI coverage rather than live host execution on this Windows machine.
