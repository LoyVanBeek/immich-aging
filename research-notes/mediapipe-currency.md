# Research: Is MediaPipe FaceMesh the right pose dependency in 2026? (WF-2)

- **Date:** 2026-11-30
- **Question:** Google has been pruning MediaPipe's legacy solutions — is the `mediapipe` pip package still maintained, and does FaceMesh (468 landmarks) still work on Python ≥ 3.11, Linux, CPU-only? Which option should a small uv-managed CLI use to *roughly* grade head yaw/pitch for face crops?
- **Scope:** Linux x86_64, CPU-only, Python ≥ 3.11, minimal install friction, Apache/MIT-style licenses preferred.
- **Method:** PyPI JSON metadata, GitHub repo/release metadata, Google's own docs, and — decisively — local smoke tests in throwaway uv venvs on CPython 3.11.18 and 3.14.4 (uv 0.13.8, Linux x86_64). See "Verified locally" below.

## Verdict

**Keep Google, but switch the API: the default pose dependency should be MediaPipe Tasks *FaceLandmarker*, not legacy FaceMesh.**

The `mediapipe` pip package is very much alive (v1.2.3, 2026-11-11; repo pushed 2026-11-30) [1][2], but the 1.x line **removed the legacy `mp.solutions` API from the wheel entirely** — `import mediapipe; mp.solutions.face_mesh` raises `ModuleNotFoundError` on both py3.11 and py3.14 with the current release, and the wheel no longer bundles the face-mesh graph files [27]. FaceLandmarker is the official upgrade path for Face Mesh [6] and is a strict superset: 478 3D landmarks (the first 468 are the legacy mesh indices, 468–477 are iris) plus — for our purpose — a **first-class, documented head-pose output**: `output_facial_transformation_matrixes=True` returns the 4×4 transform from canonical face coordinates to the detected face, from which yaw/pitch/roll are read off the 3×3 rotation block [7]. No solvePnP needed.

```bash
# dependency
uv add "mediapipe>=1.2.3"          # (pip install "mediapipe>=1.2.3" works the same)

# vendor the model bundle once (~3.6 MB, Apache-2.0, no per-run download):
curl -L -o assets/face_landmarker.task \
  https://huggingface.co/litert-community/MediaPipe-FaceLandmarker/resolve/main/face_landmarker.task
```

Verified end-to-end on CPU: `mp.tasks.vision.FaceLandmarker` (IMAGE mode, `facial_transformation_matrixes` enabled) initializes the graph via XNNPACK and runs on py3.11.18 and py3.14.4 with mediapipe 1.2.3 [27]. Wheels are `py3-none-manylinux_2_28` (glibc ≥ 2.28), so one wheel covers Python 3.9–3.14 — 3.13/3.14 support was explicitly added in v1.1.0 [1][4].

**Fallbacks, in order:**
1. *Exact legacy FaceMesh API/indexing required:* pin `uv add "mediapipe==0.10.21"` — the **last** release that still ships `mp.solutions.face_mesh` (2025-02-06). Verified working on py3.11 [27]; cp311/cp312 wheels only, i.e. Python ≤ 3.12 forever, and it drags in `numpy<2` plus `jax`/`jaxlib`/`protobuf<5`/`sentencepiece` [11][12].
2. *Non-Google fallback:* dlib + OpenCV solvePnP (see Plan B below).

## Comparison

| Option | Maintained (2026) | pip-installable on py3.11+ today | Install friction | Landmarks | Yaw/pitch derivation | License |
|---|---|---|---|---|---|---|
| **(a₁) mediapipe Tasks FaceLandmarker** (mediapipe ≥ 1.2.3) | ✅ v1.2.3 Nov 2026; repo pushed Nov 30, 2026; not archived [1][2] | ✅ `py3-none-manylinux_2_28` wheels, py 3.9–3.14, no compiler [1] | **Low**: `uv add mediapipe`; vendor one 3.6 MB `.task` file (Apache-2.0) [8]; verified numpy 2.4.6-compatible [27] | 478 3D + 52 blendshapes [7] | ✅ **Documented, first-class**: 4×4 canonical→observed pose matrix (`facial_transformation_matrixes`) [7] | Apache-2.0 (code [1] **and** model [8]) |
| (a₂) legacy FaceMesh (`mediapipe==0.10.21` pin) | ❌ "as-is"; support ended 2023-03-01 [6]; dropped from wheel in 0.10.22+→1.x [12][13][27] | ✅ cp311/cp312 manylinux wheels — **py ≤ 3.12 only** [11][12] | Med: `numpy<2`, `jax`, `jaxlib`, `protobuf<5`, `sentencepiece` pulled in [11]; GL/EGL init log noise on Linux [27] | 468 (+10 iris w/ `refine_landmarks=True`) [9] | ❌ Not first-class: derive via solvePnP on canonical 3D model, or the FaceGeometry graph modules [9][10] | Apache-2.0 [1] |
| (b) dlib 68-pt + OpenCV solvePnP | ✅ dlib 20.0.1 (Mar 2026); repo pushed Nov 17, 2026 [14][15] | ⚠️ sdist only — **no wheels**; source build | **High**: needs CMake + C++ toolchain; 68-pt `.dat` model is a separate download [14][16] | 68 [16] | ❌ Not in dlib: standard recipe is solvePnP on the 68 2D/3D correspondences [17] | Boost (code) [15]; **68-pt model = iBUG 300-W, non-commercial research license** [16] |
| (c) insightface (buffalo / 2d106det) | ✅ revived: v2.1 (Oct 2026), v2.0/v1.0 in 2026; repo pushed Oct 19, 2026 [18][19] | ✅ pure wheel, requires-python ≥ 3.10; base install needs no C++ compiler [18] | Low-med: installs `onnxruntime`; `FaceAnalysis()` auto-downloads **buffalo_l ≈ 326 MB** on first run [18][20] | 106 2D + 68 3D (`2d106 & 3d68` alignment in buffalo packs); 5-pt kps from detector [20] | ❌ No head-pose helper documented in the python-package docs; derive from the 106/68 landmarks [20] | MIT (library code); **pretrained models non-commercial research-only** [18][20] |
| (d) 1adrianb/face-alignment (torch FAN) | ✅ v1.5.0 (Apr 2026); repo pushed Apr 6, 2026 [21][23] | ✅ wheel; requires-python ">=3", classifiers 3.9–3.12 [21] | **High**: pulls full PyTorch (≥ 2.0) + numba/scikit-image; FAN/detector weights downloaded from adrianbulat.com on first run; default `torch.compile` costs ~25 s once; default `device='cuda'` — must pass `'cpu'` [21][22][27] | 68, 2D or 3D (3D adds a depth net) [22] | ❌ No pose API — compute Euler angles from the 68×(x,y,z) output yourself [22] | BSD-3-Clause [23] |
| (e) 3DDFA-V2 | ❌ Stale: last code push 2024-02-02; 102 open issues [24] | ❌ **Not on PyPI** (404) [26]; git clone + `sh ./build.sh` (Cython) | High: clone + Cython build + torch/onnxruntime deps [24] | 68 sparse / ~38 k dense 3DMM vertices [24][25] | ✅ First-class: `-o pose` emits yaw/pitch/roll from the 3DMM rotation [24] | MIT [24] |

## Install notes

- **mediapipe ≥ 1.2.3 (recommended):** wheels are version-agnostic (`py3-none`), manylinux_2_28 → any distro with glibc ≥ 2.28; deps are `absl-py~=2.3`, `certifi`, `numpy`, `sounddevice~=0.5`, `flatbuffers~=25.9`, `opencv-contrib-python`, `matplotlib` [1]. Verified import + FaceLandmarker CPU inference with numpy 2.4.6 on 3.11.18 and 3.14.4 [27]. The `.task` bundle should be vendored in the repo (Apache-2.0 [8]) so the CLI never downloads at runtime; it was last updated on HF 2026-11-19 [8]. Legacy `FACEMESH_*` connection constants and `mp.solutions.drawing_utils` do **not** exist in the 1.x wheel (top level is only `Image`, `ImageFormat`, `tasks`) — use the Tasks drawing utilities (`mp.tasks.vision.drawing_utils`, present in the wheel) or vendor the constants [27][9].
- **mediapipe 0.10.21 (legacy pin):** `uv add "mediapipe==0.10.21"`. Verified: fresh uv venv resolves numpy to 1.26.4 (its metadata pins `numpy<2`) and `mp.solutions.face_mesh.FaceMesh(static_image_mode=True)` initializes and processes a frame fine on py3.11 [27]. It initializes an EGL/GL context on Linux at startup (log noise on headless boxes; runs on CPU via XNNPACK) [27]. Hard ceiling: no cp313/cp314 wheels will ever exist; 0.10.22…0.10.35 (through 2026-04) already switched to the 1.x-style Tasks-only wheel — 0.10.35 empirically has no `mediapipe.python` either [12][13][27] — and v1.0.0's notes show 0.10.36 was renamed to 1.0.0, i.e. the 0.10.3x line *is* the 1.x code [5].
- **dlib:** `uv add dlib` compiles from source (sdist-only on PyPI); requires CMake per dlib's own docs [14][16]. The 68-landmark `shape_predictor_68_face_landmarks.dat` must be downloaded separately from dlib.net and is **non-commercial** (iBUG 300-W training data license) [16]. Not build-tested locally — friction claim is from the packaging metadata and dlib.net, not a local build.
- **insightface:** `uv add insightface` (pure wheel; `face3d` C++ extension not compiled by default) [18]. Model download at first run is unavoidable unless you pre-seed `~/.insightface/models/` or point the root at a vendored dir [20].
- **face-alignment:** `uv add face-alignment` — accept the torch cost or don't use it; pass `device='cpu', compile=False` for a CPU CLI to avoid the CUDA default and the ~25 s one-time compile [21][22][27].
- **3DDFA_V2:** clone + build; no PyPI package exists under `3ddfa`/`3ddfa_v2` [24][26].

## Plan B: dlib 68-point + OpenCV solvePnP

If MediaPipe ever becomes unusable (regulatory, wheel regression, or we need zero Google code), the classic fallback is dlib's 68-point shape predictor + `cv2.solvePnP` on a 3D head model. It is genuinely maintained in 2026 — dlib 20.0.1 shipped to PyPI in March 2026 and the repo was pushed two weeks before this research [14][15] — and it is CPU-only, tiny, and Boost-licensed. The costs are real but bounded: (1) no binary wheels, so every install runs a CMake/C++ build — fine in a uv-managed Docker build, painful as a casual `pip install`; (2) the landmark model is a separate ~download from dlib.net whose *training data* (iBUG 300-W) license **excludes commercial use**, so a commercial product would need Imperial College's blessing or a self-trained model [16]; (3) 68 points is coarser than 468/478, but for *roughly* grading yaw/pitch for face crops, solvePnP on 68 2D–3D correspondences is a well-trodden recipe and entirely sufficient [17]. Verdict: keep as the documented plan-B, not the default.

## What changes for the build tickets

1. **Pose-estimation ticket:** any spec text saying "FaceMesh / `mp.solutions.face_mesh`" must be reworded to **`mp.tasks.vision.FaceLandmarker`** — the legacy API is absent from every current `mediapipe` wheel (1.2.3 and 0.10.35 both verified) [27]. Yaw/pitch comes from `facial_transformation_matrixes` (enable `output_facial_transformation_matrixes=True`), not from solvePnP; vendor `assets/face_landmarker.task` (~3.6 MB, Apache-2.0) instead of a runtime download [7][8].
2. **Python floor:** `mediapipe>=1.2.3` supports 3.9–3.14 via one wheel — no per-version pins needed; project can stay on any ≥ 3.11 interpreter, including 3.14 [1][4][27].
3. **NumPy policy:** staying on the 1.x line keeps numpy 2.x compatible (verified 2.4.6 [27]); a 0.10.21 fallback pin would force numpy 1.26.x — avoid unless the legacy API is truly required [11].
4. **Rendering plan:** anything referencing `FACEMESH_TESSELATION` / `mp.solutions.drawing_utils` must migrate to the Tasks drawing utilities or vendor the connection constants; the legacy drawing module is gone from the wheel [9][27].
5. **License:** all-Google path is Apache-2.0 end-to-end (code + model) [1][8]; insightface and the dlib 68-pt model carry **non-commercial model licenses** and should not be the default for anything beyond personal use [16][18][20].

## Verified locally (2026-11-30, Linux x86_64, uv 0.13.8)

| Test | Result |
|---|---|
| `mediapipe==1.2.3` install + import, CPython 3.11.18 | ✅ top level = `Image`, `ImageFormat`, `tasks` |
| `mediapipe==1.2.3` install + import, CPython 3.14.4 | ✅ same |
| `mediapipe.python.solutions` on 1.2.3 (both interpreters) | ❌ `ModuleNotFoundError: No module named 'mediapipe.python'`; wheel `modules/` has only `hand_landmark`/`objectron` |
| `mp.tasks.vision.FaceLandmarker`, IMAGE mode, CPU, py3.11.18, pose matrix enabled (black test frame) | ✅ graph initializes (XNNPACK), `detect()` runs, 0 faces on blank frame as expected |
| `mediapipe==0.10.21` on py3.11.18 + `mp.solutions.face_mesh.FaceMesh` init/process | ✅ works (numpy auto-resolved to 1.26.4) |
| `mediapipe==0.10.35` on py3.11.18 | ✅ installs, ❌ no legacy solutions (same `ModuleNotFoundError`) |
| Wheel-tag survey via PEP 503 simple index | 0.10.21 → cp39–cp312; 0.10.35 & 1.2.3 → `py3-none-manylinux_2_28` [12] |

## Sources

1. PyPI `mediapipe` 1.2.3 metadata (version, 2026-11-11 upload, py3-none manylinux_2_28 wheels, py3.9–3.14 classifiers, Apache-2.0, dependency list) — <https://pypi.org/project/mediapipe/>
2. google-ai-edge/mediapipe repo (pushed 2026-11-30, Apache-2.0, not archived) — <https://github.com/google-ai-edge/mediapipe>
3. MediaPipe v1.2.3 release notes (2026-11-11) — <https://github.com/google-ai-edge/mediapipe/releases/tag/v1.2.3>
4. MediaPipe v1.1.0 release notes ("Add Python 3.13 and 3.14 support") — <https://github.com/google-ai-edge/mediapipe/releases/tag/v1.1.0>
5. MediaPipe v1.0.0 release notes (2026-07-28; internal version bumped "0.10.36" before the 1.0.0 rename) — <https://github.com/google-ai-edge/mediapipe/releases/tag/v1.0.0>
6. Google: "We have ended support for the MediaPipe Legacy Solutions listed here as of March 1, 2023 … prebuilt binaries … on an as-is basis"; Face Mesh → Face Landmarker upgrade path — <https://developers.google.com/edge/mediapipe/solutions/guide>
7. Face Landmarker task guide (478 3D landmarks; `output_facial_transformation_matrixes` → 4×4 canonical-to-observed pose matrix; Python snippets; model bundle) — <https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker>
8. HuggingFace `litert-community/MediaPipe-FaceLandmarker` (`face_landmarker.task`, license: apache-2.0, last modified 2026-11-19) — <https://huggingface.co/litert-community/MediaPipe-FaceLandmarker>
9. `mediapipe/python/solutions/face_mesh.py` on repo master (`FACEMESH_NUM_LANDMARKS = 468`, `FACEMESH_NUM_LANDMARKS_WITH_IRISES = 478`, `FACEMESH_*` constants) — <https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/python/solutions/face_mesh.py>
10. MediaPipe FaceGeometry modules ("Extracts face 3D transform … includes … face pose") — <https://github.com/google-ai-edge/mediapipe/tree/master/mediapipe/modules/face_geometry>
11. PyPI `mediapipe` 0.10.21 (2025-02-06; deps incl. `numpy<2`, `jax`, `jaxlib`, `protobuf<5`, `sentencepiece`; cp39–cp312 wheels) — <https://pypi.org/project/mediapipe/0.10.21/>
12. PyPI simple index for mediapipe (wheel-tag survey: last cp311 wheel = 0.10.21; 0.10.35+ and 1.x = py3-none) — <https://pypi.org/simple/mediapipe/>
13. PyPI `mediapipe` 0.10.35 (2026-04-27; new Tasks-only dependency set) — <https://pypi.org/project/mediapipe/0.10.35/>
14. PyPI `dlib` (20.0.1 2026-03-29; 20.0.0 2025-05-28; sdist-only; Boost) — <https://pypi.org/project/dlib/>
15. davisking/dlib repo (pushed 2026-11-17, BSL-1.0) — <https://github.com/davisking/dlib>
16. dlib `face_landmark_detection.py` example (68 landmarks; model download URL; iBUG 300-W "license … excludes commercial use"; CMake install note) — <http://dlib.net/face_landmark_detection.py.html>
17. OpenCV `solvePnP` API docs — <https://docs.opencv.org/4.x/df/d20/group__solvepnp.html>
18. PyPI `insightface` 2.1 (2026-10-03; requires-python ≥ 3.10; pure wheel; onnxruntime dep; "library code … MIT"; "pretrained models … non-commercial research purposes only"; face3d ext not compiled by default) — <https://pypi.org/project/insightface/>
19. deepinsight/insightface repo (pushed 2026-10-19) — <https://github.com/deepinsight/insightface>
20. InsightFace model zoo (buffalo_l = SCRFD-10GF + ResNet50, alignment "2d106 & 3d68", 326 MB, auto-download; models non-commercial) — <https://github.com/deepinsight/insightface/blob/master/python-package/docs/model_zoo.md>
21. PyPI `face-alignment` 1.5.0 (2026-04-06; torch/numba/scikit-image deps; classifiers 3.9–3.12; BSD; torch.compile ~25 s first run) — <https://pypi.org/project/face-alignment/>
22. `face_alignment/api.py` (68-landmark docstring; FAN weights fetched from adrianbulat.com via `load_file_from_url`; default `device='cuda'`; no head-pose method) — <https://github.com/1adrianb/face-alignment/blob/master/face_alignment/api.py>
23. 1adrianb/face-alignment repo (pushed 2026-04-06, BSD-3-Clause) — <https://github.com/1adrianb/face-alignment>
24. cleardusk/3DDFA_V2 repo (MIT; last push 2024-02-02; `sh ./build.sh`; `-o pose`; torch/onnxruntime deps) — <https://github.com/cleardusk/3DDFA_V2>
25. 3DDFA-V2 paper (ECCV 2020; >50 fps on a single CPU core) — <https://arxiv.org/abs/2009.09960>
26. PyPI: no `3ddfa` / `3ddfa_v2` packages exist (404) — <https://pypi.org/pypi/3ddfa/json>
27. Local smoke tests, this environment, 2026-11-30 (see "Verified locally"; venvs were throwaway in /tmp and have been removed)
