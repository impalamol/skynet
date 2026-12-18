from types import SimpleNamespace
from unittest.mock import patch

import advanced_capabilities


class DummyApp:
    def __init__(self):
        self.messages = []
        self.attachments = []
        self.prefs = {}
        self.owner = SimpleNamespace(unlocked=True)
        self.setup = None
        self.journal = None
        self.eyes = SimpleNamespace(on=False, full=None)
        self.video_chat_active = False
        self.video_chat_started_camera = False
        self.video_chat_hands_free = False
        self.face = SimpleNamespace(style="classic", tint=[])
        self.actions = []
        self.conversation = None

    def add(self, who, text): self.messages.append((who, text))
    def say(self, text): self.messages.append(("SAY", text))
    def run_action(self, action): self.actions.append(action.describe)
    def converse(self, text, files=None, ask=None): self.conversation = (text, files, ask)
    def save_prefs(self): pass
    def ask_yes(self, action, what, run, **kwargs): self.actions.append((action, what, run))


def test_advanced_capability_status_is_honest_about_model_prerequisites():
    app = DummyApp()
    assert advanced_capabilities.handle(app, "advanced capability status")
    out = app.messages[-1][1]
    assert "original procedural robotic face" in out
    assert "not ready" in out.lower() or "model files present" in out.lower()
    assert "not continuous model-weight training" in out


def test_script_decode_command_routes_to_local_candidate_decoder():
    app = DummyApp()
    assert advanced_capabilities.handle(app, "decode code: SGVsbG8=")
    assert "Hello" in app.messages[-1][1]


def test_wow_signal_command_does_not_claim_message_decoded():
    app = DummyApp()
    assert advanced_capabilities.handle(app, "what is the Wow signal")
    out = app.messages[-1][1]
    assert "not a decoded English message" in out
    assert "does not by itself establish" in out


def test_video_chat_is_opt_in_and_status_visible():
    app = DummyApp()
    assert advanced_capabilities.handle(app, "video chat status")
    assert "OFF" in app.messages[-1][1]


def test_scripture_research_uses_reference_grounding_and_local_context():
    app = DummyApp()
    with patch("research_intelligence.index_local_scriptures", return_value="Indexed") as index, \
         patch("knowledge_library.context", return_value="[Source 1: test\nThe text says...]"):
        assert advanced_capabilities.handle(app, "research ancient knowledge: what is consciousness in the Upanishads?")
    assert app.conversation is not None
    assert "empirically testable" in app.conversation[2]
    index.assert_called_once()


def test_avatar_style_defaults_to_and_can_restore_original_robot_face():
    app = DummyApp()
    assert advanced_capabilities.handle(app, "switch avatar to classic")
    assert app.face.style == "classic"
    assert app.prefs["avatar_style"] == "classic"
    assert advanced_capabilities.handle(app, "avatar style old")
    assert app.face.style == "classic"
    assert app.prefs["avatar_style"] == "classic"
    assert not advanced_capabilities.handle(app, "avatar style realistic")


def test_hands_free_video_chat_requires_a_yes_confirmation():
    app = DummyApp()
    assert advanced_capabilities.handle(app, "start hands-free video chat")
    assert app.actions
    action, prompt, callback = app.actions[-1]
    assert action == "start hands-free video chat"
    assert "needs your Yes" in prompt
    assert "microphone" in prompt.lower()
