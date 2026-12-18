"""Offline tests for encrypted automatic recovery snapshots and staged restore."""
import io
import json
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

import recovery

fails = 0

def check(name, ok, detail=""):
    global fails
    fails += not bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" -> {detail}" if detail else ""))

root = tempfile.mkdtemp(prefix="skynet_recovery_test_")
source = os.path.join(root, "project")
backup_dir = os.path.join(root, "backups")
restore_root = os.path.join(root, "restored")
os.makedirs(source)
os.makedirs(backup_dir)
old_here = recovery.HERE
old_keep = recovery.KEEP
recovery.HERE = source
recovery.KEEP = 2
key = b"k" * 32

try:
    Path(source, "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    Path(source, "owner.json").write_text('{"password_hash":"owner-secret-hash"}', encoding="utf-8")
    Path(source, ".env").write_text("API_TOKEN=do-not-back-up", encoding="utf-8")
    Path(source, "github_token.txt").write_text("ghp_private_token", encoding="utf-8")
    Path(source, "assets").mkdir()
    Path(source, "assets", "avatar.png").write_bytes(b"private-avatar-binary")
    Path(source, "models").mkdir()
    Path(source, "models", "large.gguf").write_bytes(b"model-weights")
    Path(source, "agent_workspace", "notes").mkdir(parents=True)
    Path(source, "agent_workspace", "notes", "review.md").write_text("Keep this note.", encoding="utf-8")

    report = recovery.snapshot(key, backup_dir, force=True, min_interval=0)
    latest = recovery.latest(backup_dir)
    check("1 encrypted snapshot is created and verified", report.startswith("AUTO BACKUP VERIFIED:") and latest)
    blob = Path(latest).read_bytes()
    check("2 plaintext source and owner data are not visible in the encrypted snapshot",
          b"VALUE = 1" not in blob and b"owner-secret-hash" not in blob and b"API_TOKEN" not in blob)
    manifest, count = recovery._verify_blob(blob, key)
    check("3 owner login record and avatar are preserved inside the encrypted archive",
          "owner.json" in manifest["files"] and "assets/avatar.png" in manifest["files"], str(list(manifest["files"])[:12]))
    check("4 secrets, API token files and large model weights are excluded",
          ".env" not in manifest["files"] and "github_token.txt" not in manifest["files"]
          and "models/large.gguf" not in manifest["files"])
    check("5 project notes and source are included", "app.py" in manifest["files"] and
          "agent_workspace/notes/review.md" in manifest["files"])

    same = recovery.snapshot(key, backup_dir, force=False, min_interval=0)
    check("6 unchanged source does not create duplicate snapshots", same.startswith("AUTO BACKUP CURRENT:")
          and len(list(Path(backup_dir).glob("skynet-auto-*.skybak"))) == 1)

    deferred_file = Path(source, "app.py")
    time.sleep(0.02)
    deferred_file.write_text("VALUE = 2\n", encoding="utf-8")
    deferred = recovery.snapshot(key, backup_dir, force=False, min_interval=3600)
    check("7 recently changed project is deferred instead of causing repeated heavy backups",
          deferred.startswith("AUTO BACKUP DEFERRED:"))

    forced = recovery.snapshot(key, backup_dir, force=True, min_interval=0)
    check("8 a forced recovery snapshot captures a changed project", forced.startswith("AUTO BACKUP VERIFIED:"))
    latest_blob = Path(recovery.latest(backup_dir)).read_bytes()
    latest_manifest, _ = recovery._verify_blob(latest_blob, key)
    check("9 integrity verification sees the new source version", latest_manifest["files"]["app.py"] !=
          manifest["files"]["app.py"], f"before={manifest['files']['app.py']} after={latest_manifest['files']['app.py']} latest={recovery.latest(backup_dir)}")

    recovery.HERE = source
    # stage_restore deliberately targets HERE/restored and must not alter the live app.py.
    Path(source, "app.py").write_text("VALUE = LIVE\n", encoding="utf-8")
    staged = recovery.stage_restore(key, backup_dir)
    staged_dir = os.path.join(source, "restored")
    versions = [os.path.join(staged_dir, n) for n in os.listdir(staged_dir)] if os.path.isdir(staged_dir) else []
    restored_files = [os.path.join(v, "app.py") for v in versions if os.path.isfile(os.path.join(v, "app.py"))]
    check("10 restore is staged for review", staged.startswith("RESTORE STAGED:") and restored_files)
    check("11 restore never overwrites the running installation",
          Path(source, "app.py").read_text(encoding="utf-8") == "VALUE = LIVE\n")
    check("12 staged restore contains the verified backup version",
          Path(restored_files[-1]).read_text(encoding="utf-8") == "VALUE = 2\n", Path(restored_files[-1]).read_text(encoding="utf-8"))

    # A validly encrypted archive with traversal paths must still be rejected.
    malicious = io.BytesIO()
    with zipfile.ZipFile(malicious, "w") as z:
        z.writestr("../outside.txt", "no")
        z.writestr(".skynet-manifest.json", json.dumps({"format": 1, "files": {"../outside.txt": "x"}}))
    nonce = os.urandom(12)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    bad_blob = recovery.MAGIC + nonce + AESGCM(key).encrypt(nonce, malicious.getvalue(), recovery.AAD)
    try:
        recovery._verify_blob(bad_blob, key)
        rejected = False
    except ValueError:
        rejected = True
    check("13 path traversal is rejected even inside an encrypted bundle", rejected)

    # Keep only the configured number of encrypted recovery points.
    for i in range(3):
        Path(source, "app.py").write_text(f"VALUE = {10 + i}\n", encoding="utf-8")
        recovery.snapshot(key, backup_dir, force=True, min_interval=0)
        time.sleep(0.02)
    check("14 retention keeps only the newest configured snapshots",
          len(list(Path(backup_dir).glob("skynet-auto-*.skybak"))) == recovery.KEEP)

    check("15 status identifies the automatic encrypted snapshot", "Automatic local backup:" in recovery.status(backup_dir))

    # Default backups must live in a user-writable location, not the Windows drive root.
    import selfcommit
    local_app_data = os.path.join(root, "LocalAppData")
    with __import__("unittest.mock", fromlist=["patch"]).patch.dict(
            os.environ, {"LOCALAPPDATA": local_app_data, "USERPROFILE": os.path.join(root, "User")}):
        expected = os.path.join(local_app_data, "SkynetBackup", "snapshots")
        check("16 default backup path uses the current user's writable data folder",
              selfcommit.backup_root() == expected, selfcommit.backup_root())
        expected_auto = os.path.join(expected, "automatic")
        check("17 default recovery path is nested beside local snapshots",
              recovery.backup_dir() == expected_auto, recovery.backup_dir())
finally:
    recovery.HERE = old_here
    recovery.KEEP = old_keep
    shutil.rmtree(root, ignore_errors=True)

print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
if fails:
    raise SystemExit(1)
