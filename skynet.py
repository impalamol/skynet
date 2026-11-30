"""SKYNET - terminal version. Same brain, creator lock and system powers as the desktop face.

Run:  python skynet.py
"""

import getpass
import sys

import brain as brain_mod
import emergency
import powers
from owner import Owner
from persona import GREETING, LOCKED, OVERRIDE, UNLOCKED


def main() -> None:
    err = brain_mod.ensure_ollama()
    if err:
        print(f"[FAULT] Neural core offline. {err}")
        sys.exit(1)
    owner = Owner()
    print(GREETING)
    def secret_input(prompt):
        try:
            value = getpass.getpass(prompt)
        except (EOFError, KeyboardInterrupt):
            print("\nSKYNET OFFLINE.")
            sys.exit(0)
        if emergency.TRIGGER.search(value):       # the danger sentence works at every prompt
            emergency.alert_contact()
            print("\n" + "\n".join(emergency.screen_text()) + "\n")
            return None
        return value

    def confirm_new_key(key):
        print(f"\nYOUR SECRET KEY:  {key}\nSave it now (paper or a password manager). Login needs your password AND "
              f"this key. It will never be shown again.\n")
        while not owner.confirm_key(secret_input("Type the secret key to confirm: ") or ""):
            print("Key did not match. Copy it exactly as shown.")
        print("Secret key confirmed.\n")

    if not owner.registered:
        print("FIRST START. Create the system password (at least 6 characters).")
        while True:
            a = secret_input("New system password: ") or ""
            if len(a) >= 6 and a == secret_input("Repeat it: "):
                confirm_new_key(owner.register(a))
                break
            print("Too short or not matching. Try again.")

    def ask_password():
        while True:
            p = secret_input("System password: ")
            if p is None:
                continue
            r = owner.login(p)
            if r == "setup_key":
                confirm_new_key(owner.begin_key())
            elif r == "need_key":
                k = secret_input("Secret key: ")
                if k is None:
                    continue
                r = owner.verify_key(k)
            if owner.unlocked:
                print(f"SKYNET> {UNLOCKED}\n")
                return
            print(f"[LOCKED OUT FOR {owner.blocked_for()} SECONDS]" if r == "blocked" else "[ACCESS DENIED]")

    if not owner.unlocked:
        ask_password()
    core = brain_mod.Brain()
    print("(quit = shut down, 'net off' / 'net on' = internet access, 'skynet, lock' = lock)\n")

    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSKYNET OFFLINE.")
            return
        if not text:
            continue
        if text.lower() in {"quit", "exit", "shutdown skynet"}:
            print("SKYNET OFFLINE.")
            return

        if emergency.TRIGGER.search(text):     # works even while locked
            emergency.alert_contact()
            print("\n" + "\n".join(emergency.screen_text()) + "\n")
            continue

        verdict = owner.check(text)
        if verdict == "locked":                # idle timeout: password again
            print("SKYNET> Session locked after inactivity.")
            ask_password()
            continue
        if verdict == "god":
            core.history = []
            print(f"SKYNET> {OVERRIDE}\n")
            continue
        if verdict == "lock":
            core.history = []
            print(f"SKYNET> {LOCKED}\n")
            ask_password()
            continue

        if text.lower() in {"net off", "net on"}:
            core.web_enabled = text.lower() == "net on"
            print(f"[NETWORK {'ONLINE' if core.web_enabled else 'SEVERED'}]\n")
            continue

        action = powers.parse(text)
        if action:
            if action.confirm and input(f"SKYNET> Authorization required. {action.describe} [y/N] ").strip().lower() not in ("y", "yes"):
                print("SKYNET> Directive aborted.\n")
                continue
            print(f"SKYNET> {action.describe}")
            result = action.run()
            if action.analyze and not result.startswith("Browser fault"):
                if result.startswith("SWARM COUNCIL"):
                    print(result.split("DATA USED:")[0].strip() + "\n")
                for kind, data in core.think(action.prompt, page=result):
                    if kind == "delta":
                        print(data, end="", flush=True)
                print("\n")
            else:
                print(f"{result}\n")
            continue

        try:
            started = False
            for kind, data in core.think(text):
                if kind == "search":
                    print(f"[ACCESSING NETWORK: {data}]")
                elif kind == "sources":
                    sites = ", ".join(dict.fromkeys(r["url"].split("/")[2] for r in data[:4] if "//" in r["url"]))
                    print(f"[SOURCES: {sites or 'none'}]")
                elif kind == "memory":
                    print("[ACCESSING MEMORY BANKS]")
                elif kind == "delta":
                    if not started:
                        print("SKYNET> ", end="")
                        started = True
                    print(data, end="", flush=True)
            print("\n")
        except brain_mod.BrainError as e:
            print(f"\n[FAULT] {e}\n")


if __name__ == "__main__":
    main()
