"""Offline regression tests for new source-aware research and signal/identity helpers."""
import base64
import json
import math
import os
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

import audio_intelligence
import person_recognition
import research_intelligence
import research_learning
import script_decoder
import video_chat


def test_text_decoder_finds_common_encodings_without_executing_them():
    assert any(c["method"] == "Base64 (UTF-8)" and c["text"] == "Hello" for c in script_decoder.decode_candidates("SGVsbG8="))
    assert any(c["method"] == "hex bytes (UTF-8)" and c["text"] == "Hi" for c in script_decoder.decode_candidates("4869"))
    assert any(c["method"] == "binary bytes (UTF-8)" and c["text"] == "Hi" for c in script_decoder.decode_candidates("0100100001101001"))
    assert any(c["method"] == "Morse code" and c["text"] == "SOS" for c in script_decoder.decode_candidates("... --- ..."))


def test_unknown_script_report_does_not_claim_decipherment():
    report = script_decoder.analyze_symbol_sequence("𒀀 𒀀 𒀁 𒀂")
    assert "descriptive statistics only" in report
    assert "does not identify a language" in report


def _write_morse_wav(path, code="... --- ...", unit=0.08, sr=8000):
    samples = []
    for li, letter in enumerate(code.split()):
        for si, sym in enumerate(letter):
            duration = unit if sym == "." else unit * 3
            n = int(duration * sr)
            t = np.arange(n) / sr
            samples.extend((0.55 * np.sin(2 * math.pi * 650 * t)).astype(np.float32))
            if si < len(letter) - 1:
                samples.extend(np.zeros(int(unit * sr), dtype=np.float32))
        if li < len(code.split()) - 1:
            samples.extend(np.zeros(int(unit * 3 * sr), dtype=np.float32))
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())


def test_audio_analyzer_reports_signal_characteristics_and_morse_candidate(tmp_path):
    path = tmp_path / "sos.wav"
    _write_morse_wav(path)
    report = audio_intelligence.analyze_audio(str(path))
    assert "Sample rate: 8,000 Hz" in report
    assert "Strongest spectral peaks" in report
    assert "Possible tone-Morse candidate: SOS" in report


def test_wow_signal_report_explains_6equj5_is_not_a_message():
    report = audio_intelligence.wow_signal_note()
    assert "intensity bins" in report
    assert "does not by itself establish an extraterrestrial origin" in report


def test_face_matching_only_returns_enrolled_names_and_rejects_unknown():
    known = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    data = {"people": [{"name": "Ravi", "embedding": known.tolist()}]}
    assert person_recognition.compare_embedding(known, data)["name"] == "Ravi"
    unknown = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    assert person_recognition.compare_embedding(unknown, data)["status"] == "unknown"
    ambiguous = {"people": [{"name": "Ravi", "embedding": known.tolist()},
                            {"name": "Ravi alt", "embedding": known.tolist()}]}
    assert person_recognition.compare_embedding(known, ambiguous)["status"] == "ambiguous"


def test_people_store_is_encrypted_and_wrong_key_does_not_overwrite(tmp_path):
    store = tmp_path / "people.enc"
    key = b"k" * 32
    with patch.object(person_recognition, "STORE", store):
        person_recognition._save(key, {"version": 1, "people": [{"name": "Ravi", "embedding": [1, 0]}]})
        blob = store.read_bytes()
        assert b"Ravi" not in blob
        assert person_recognition._load(key)["people"][0]["name"] == "Ravi"
        with pytest.raises(ValueError):
            person_recognition._load(b"z" * 32)
        assert store.read_bytes() == blob


def test_research_learning_is_persistent_searchable_and_deletable(tmp_path):
    path = tmp_path / "research_learning.json"
    with patch.object(research_learning, "FILE", path):
        ident = research_learning.add_finding("The Rigveda has multiple recensions and transmission histories.", "local source: test note")
        correction = research_learning.add_correction("What does 2+2 equal?", "4", "Arithmetic gives 4.")
        block = research_learning.reference_block("Rigveda recensions and transmission")
        assert f"#{ident}" in block
        assert "unverified" in block
        assert research_learning.listing().find(f"#{correction}") >= 0
        assert "Deleted" in research_learning.forget(ident)


def test_scripture_coverage_is_explicit_about_missing_corpus():
    report = research_intelligence.scripture_status()
    assert "Full Veda corpus" in report
    assert "18 Puranas corpus" in report
    assert "not mastery" in report


def test_live_video_frame_helper_never_saves_when_no_frame():
    class Eyes:
        on = False
        full = None
    class App:
        eyes = Eyes()
    assert video_chat.live_frame_attachment(App()) is None


def test_radio_intensity_sequence_is_reported_as_samples_not_decoded_words():
    report = audio_intelligence.radio_series_report("6EQUJ5")
    assert "Samples: 6" in report
    assert "Sequence: 6, 14, 26, 30, 19, 5" in report
    assert "not a decoded message" in report


def test_video_enrollment_refuses_to_mix_multiple_people(monkeypatch):
    frame_vectors = {
        "a": [{"embedding": [1.0, 0.0, 0.0]}],
        "b": [{"embedding": [0.0, 1.0, 0.0]}],
    }
    monkeypatch.setattr(person_recognition, "_face_features", lambda frame: frame_vectors[frame])
    with pytest.raises(ValueError, match="do not appear consistent"):
        person_recognition._embedding_mean(["a", "b"])
    template, count = person_recognition._embedding_mean(["a", "a"])
    assert count == 2
    assert template[0] > 0.99


def test_enrollment_requires_explicit_consent_before_processing():
    with pytest.raises(PermissionError):
        person_recognition.enroll_attachment("Ravi", {}, b"k" * 32, consent_confirmed=False)


def test_decoder_supports_url_and_html_entities():
    candidates = script_decoder.decode_candidates("Hello%20World")
    assert any(x["method"] == "URL percent encoding" and x["text"] == "Hello World" for x in candidates)
    candidates = script_decoder.decode_candidates("Hello&amp;World")
    assert any(x["method"] == "HTML entities" and x["text"] == "Hello&World" for x in candidates)


def test_local_scripture_indexer_builds_a_separate_retrievable_library(tmp_path):
    import knowledge_library
    db_path = tmp_path / "test-library.sqlite3"
    with patch.object(knowledge_library, "DB", str(db_path)):
        result = research_intelligence.index_local_scriptures()
        assert "Indexed locally:" in result or "Already in the local library:" in result
        assert knowledge_library.count_sources() >= 8
        context = knowledge_library.context("Upanishads consciousness Self", top_k=3, max_chars=2000)
        assert "Upanishad" in context or "Self" in context or not context.startswith("No matching excerpts")


def test_video_attachment_extracts_frames_in_memory(tmp_path):
    import cv2
    import attachments
    path = tmp_path / "sample.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 5, (96, 72))
    if not writer.isOpened():
        pytest.skip("OpenCV video writer unavailable in this environment")
    for index in range(12):
        frame = np.zeros((72, 96, 3), dtype=np.uint8)
        cv2.circle(frame, (10 + index * 6, 36), 8, (40, 160, 220), -1)
        writer.write(frame)
    writer.release()
    attachment = attachments.load(str(path))
    assert attachment["kind"] == "video"
    prompt, images = attachments.build("Describe the motion in this clip", [attachment])
    assert len(images) == 6
    assert "representative frames" in prompt
    assert "Do not claim to have watched motion between sampled frames" in prompt
