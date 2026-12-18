"""Offline model-manager policy tests. No network call or model download is made."""
import model_manager


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print("PASS", name)


check("Qwen3.5 4B is the recommended free local candidate", model_manager.RECOMMENDED_MODEL == "qwen3.5:4b")
check("Qwen3.5 4B is allowlisted", "qwen3.5:4b" in model_manager.SAFE_MODELS)

ok, why = model_manager.can_activate("qwen3.5:4b", {
    "ram_percent": 93.0, "ram_available_gb": 0.9, "cpu_percent": 30.0,
})
check("high host memory pressure blocks model activation", not ok and "RAM" in why)

ok, why = model_manager.can_activate("qwen3.5:4b", {
    "ram_percent": 55.0, "ram_available_gb": 8.0, "cpu_percent": 20.0,
})
check("adequate idle host resources pass activation gate", ok)

ok, why = model_manager.can_activate("qwen3.5:4b", {
    "ram_percent": 55.0, "ram_available_gb": 8.0, "cpu_percent": 90.0,
})
check("high CPU load blocks model activation", not ok and "CPU" in why)

original = None
try:
    import brain
    original = brain.MODEL
    model_manager.installed_models = lambda url=None: {"gemma3:4b", "qwen3.5:4b"}
    model_manager.resource_snapshot = lambda: {
        "ram_percent": 93.0, "ram_available_gb": 0.9, "cpu_percent": 25.0,
        "gpu_name": None, "gpu_memory_gb": None, "disk_free_gb": 100.0,
    }
    result = model_manager.switch_model("qwen3.5:4b")
    check("switch refuses despite model being installed when RAM is pressured", result.startswith("Model switch blocked."))
    check("blocked switch leaves current model unchanged", brain.MODEL == original)
finally:
    if original is not None:
        brain.MODEL = original

# A candidate must answer a short local probe before it can become active.
from unittest.mock import patch
try:
    import brain
    original_state = (brain.MODEL, brain.BIG_MODEL, brain.GPU_LAYERS)
    model_manager.installed_models = lambda url=None: {"gemma3:4b", "qwen3.5:4b"}
    model_manager.can_activate = lambda model, resources=None: (True, "test resource gate passed")
    model_manager._probe_model = lambda model: "SKYNET MODEL CHECK PASSED"
    result = model_manager.switch_model("qwen3.5:4b")
    check("model switches only after successful live probe", result.startswith("MODEL SWITCHED:") and brain.MODEL == "qwen3.5:4b")
    brain.MODEL, brain.BIG_MODEL, brain.GPU_LAYERS = original_state

    model_manager._probe_model = lambda model: (_ for _ in ()).throw(RuntimeError("probe failure"))
    result = model_manager.switch_model("qwen3.5:4b")
    check("failed model probe leaves current model unchanged", result.startswith("Model switch blocked:") and brain.MODEL == original_state[0])
finally:
    try:
        brain.MODEL, brain.BIG_MODEL, brain.GPU_LAYERS = original_state
    except Exception:
        pass

print("TEST SUMMARY: PASS — local model manager checks")
