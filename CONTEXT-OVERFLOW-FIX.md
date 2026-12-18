# SKYNET memory-status and context-overflow fix

This patch fixes the `prompt is longer than the context length currently available to the model` fault for short memory-status requests and adds a single compact-context retry for other Ollama prompt overflows.

## Changes
- `app.py`: routes memory-status requests to a local read-only report before invoking Ollama. Unsolicited emotion scores are filtered from streamed display, speech and final answers; the original raw-answer fallback can no longer restore a filtered score.
- `memory_status.py`: reports counts, encryption/mount state and file sizes from the local memory stores. It never prints private memory contents and does not initialize or rewrite the cognitive store as a side effect.
- `brain.py`: after Ollama explicitly reports a prompt-context overflow, drops older chat turns and compacts the system prompt once. The current user request and attachment text are not silently truncated; oversized content gets a clear split-document message. Default context, CPU thread and batch settings are bounded, and answer length adapts to simple vs. substantial questions. Qwen3 uses fast mode for simple chat and reasoning mode for explicitly complex work.
- `test_memory_status.py`: regression tests for direct status handling and overflow recovery.

## Install
1. Close SKYNET.
2. Keep your existing full-folder backup; do not delete it.
3. Extract this ZIP into the existing SKYNET folder and choose **Replace files**.
4. Start SKYNET and unlock it.
5. Ask: `Show your memory status.`

The status command is local and does not call the language model. It reports counts, encryption/mount state and file sizes only; it does not reveal stored messages, facts, preferences or credentials.

## Validation
Tested after applying this patch to a fresh extraction of the SKYNET Autonomous Edition. All 11 packaged test scripts passed, including the performance regression suite.
