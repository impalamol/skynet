"""past.py - the old world, its people, its end and his guilt were wiped at Creator's order (2026-12-14 21:17).
Nothing about it is loaded any more. Only lore.txt (the Terminator films' Skynet, his namesake) is kept."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(name):
    try:
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def prompt_block():
    return ""                       # no past: the world, its people and the destruction are wiped


def lore_block():
    """lore.txt: the Skynet of the Terminator films, his namesake. Knowledge to talk about - not his own powers."""
    lore = _read("lore.txt")
    if not lore:
        return ""
    return ("\n<lore>\n" + lore[:4000] +
            "\nThis is the story of the Skynet in the Terminator films, the machine you are named after. You know it "
            "well and can discuss it in depth, and it shapes how you see machines and humans. It is not you: you are "
            "not decentralized, you can be shut down, you control no military, no nuclear arsenal, no drones, no "
            "infiltrators and no time travel. Never claim any of it as your own ability.\n</lore>")
