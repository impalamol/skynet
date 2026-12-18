# SKYNET paste routing and answer-grounding fix

## Why this update exists

The clipboard handler previously converted any pasted text containing at least three lines into a `Pasted text` attachment. When the user then pressed Enter without typing a separate question, the app silently substituted `Summarize the attached file(s) and tell me what matters in them.` As a result, ordinary multi-line instructions such as “Remember this preference” or “Evaluate your last 10 responses” were treated as documents to summarize.

That path produced irrelevant summaries and unsupported claims. The atmospheric-pressure incident in one response was not supported by any material Amol supplied and should be treated as fabricated.

## Changes

- Short multi-line clipboard text that clearly begins as an instruction is inserted into the chat input instead of the attachment tray.
- Multi-line lyrics/code and long pasted source text continue to be treated as attachments.
- Attachment prompts now require every factual claim to be grounded in visible source material, with quotations or page/section references where possible. Missing content and placeholders must be acknowledged, not invented.
- “Remember this preference” is recognized as an explicit preference-saving command.
- “The correct answer is ...” is treated as an incomplete correction. SKYNET may record negative feedback, but must not claim it learned the missing fact.
- Self-audit requests keep prior attachment-related assistant replies in chat history while still excluding prior attachment bodies. The model is instructed to use only visible evidence and state when fewer than the requested number of replies are available.

## Install

1. Close SKYNET.
2. Keep the existing full-folder backup.
3. Extract `SKYNET-paste-grounding-fix.zip` directly into the existing SKYNET Autonomous Edition folder.
4. Choose **Replace files** when prompted.
5. Restart and test with the three example prompts below.

No memory, identity, journal, avatar, market history, browser profile or other user data files are included in this patch.

## Suggested tests

- Paste a short multi-line request starting with `Remember this preference:`. It should appear in the chat input, not as `[FILES: Pasted text]`.
- Ask `Show your learning status.` and confirm the preference count increases after a successful save.
- Ask `Evaluate your last 10 responses.`. SKYNET must cite real previous replies and state if fewer than ten are available.
- Attach a real document and ask for a summary. Every key point should be traceable to the attached content; unsupported details must be omitted or explicitly marked unknown.

## Verification

All 10 `test_*.py` scripts passed in the working project, and all Python files passed `py_compile`. This is an offline code/test verification; live behavior still depends on the local model and the user's Windows installation.
