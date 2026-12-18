# SKYNET research, vision, identity and self-learning features

## How to control the features

- `avatar style classic` (also `avatar style old` or `avatar style robot`), `avatar style avatar`, or `avatar style cartoon` — change the renderer at runtime and save the preference. The original procedural robotic face is the default. Any previously saved `realistic` preference is normalized back to `classic`.

- `video chat on` / `video chat off` — opt into using one current camera frame for each ordinary chat reply. This is not a continuous recording or remote WebRTC call; sampled frames are sent to the configured vision backend, so use a local backend when on-device privacy is required. Pressing F2 to stop the camera also disables this context.
- `video chat status` — display local camera/video-chat state. `start hands-free video chat` asks for a separate confirmation before re-arming the microphone while the app is idle. Existing microphone code logs transcripts to `heard_log.txt`; if local faster-whisper is missing, its configured Google fallback may send audio through the guarded network path. Stopping video chat disables microphone auto-restart.
- `recognition status` — check face-recognition setup. Face matching requires optional OpenCV Zoo YuNet/SFace ONNX files. Run `python download_vision_models.py` or say `install face recognition models` and confirm the download prompt only if you choose to install them.
- `enroll person NAME` — attach a clear photo or video and confirm the person has consented. The biometric template is encrypted with the unlocked SKYNET journal key; the source photo/video is not stored by the enrollment module. `enroll person NAME from camera` uses the live camera after confirmation.
- `recognize enrolled people in attached photo` / `identify people in attached video` — only matches explicitly enrolled profiles. `recognize people in camera` uses the live frame. Unknown people remain unidentified; matching is probabilistic and may require visual confirmation.
- `forget person NAME` — confirm deletion of the stored profile. `list enrolled people` shows the local list.
- `scripture status` — show actual local source files and corpus gaps. `index local scripture corpus` — index files already present on disk, without hidden network downloads.
- `research ancient knowledge: QUESTION`, `study scripture QUESTION`, or `compare scripture with science QUESTION` — retrieve local references and request an answer distinguishing source wording, traditional interpretations, historical claims and testable scientific evidence.
- `decode code: TEXT` — generate candidates for Base64, hex, binary, Morse and Caesar shifts. Nothing decoded is executed.
- Attach an inscription image and say `analyze ancient script` — ask the local vision model to describe visible glyphs and plausible scripts without claiming a speculative translation is proven.
- Attach WAV/FLAC/MP3 etc. and say `analyze audio signal` — measure duration, sample rate, amplitude and spectral peaks; try a basic Morse-on-tone detector.
- `what is the Wow signal` — explains the difference between the `6EQUJ5` intensity notation and a decoded message. `analyze wow signal data: 6EQUJ5` treats the symbols as intensity samples (6, 14, 26, 30, 19, 5), not words.
- `record research finding: CLAIM | source: SOURCE`, `record correction: QUESTION | corrected answer: ANSWER`, `research learning status`, and `forget research finding NUMBER` — maintain source-tagged research notes and corrections in `research_learning.json`.
- `advanced capability status` — list implemented functionality and prerequisites.

## What these features do not imply

- No claim that SKYNET already contains all four Vedas, every Upanishad, the Ramayana, Mahabharata or all Puranas. `knowledge/scriptures/COVERAGE.md` documents the source-acquisition roadmap; `scripture status` reports the local files currently present.
- No claim that retrieval-based memory modifies the model's neural weights or produces consciousness. Research learning improves future context by retrieving notes; actual model training is a separate supervised and evaluated process.
- No guarantee that an unknown ancient script, cipher or radio recording can be decoded. Decoding depends on data quality, encoding/modulation, keys, language corpora and independent evidence.
- Face matching is probabilistic; lighting, pose, age and camera quality can cause false matches or misses. Identity matching only compares against people enrolled with consent.
- Video chat samples a frame for each ordinary conversational response. It is not a live remote WebRTC call and does not continuously archive video.
- The photorealistic portrait renderer from the prior experimental build has been removed from the active renderer; the original procedural face is restored.
