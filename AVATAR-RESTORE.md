# Avatar restoration

The original `face.py` renderer was restored byte-for-byte from the uploaded `skynet-new.zip`. The procedural robotic face is the startup default again. The original `Face` animation pipeline (blink, gaze, emotion and mouth states) remains in use.

The experimental photorealistic portrait renderer and its dedicated portrait/iris assets were removed from the active release. Research, learning, audio-analysis, script-decoding, consent-based identity and video-chat feature modules are unchanged.

Any saved `avatar_style=realistic` value is normalized to `classic` on startup. The old renderer recovery copies remain in `backups/old_face_before_realistic_avatar/`.
