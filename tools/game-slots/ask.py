"""Asks a game copy that is running someone else's test, so that a question about an item needs no copy of its own. See README.md.

python ask.py [--out <folder>] [--wait <minutes>] "!item mwiim4.esp 000001" "!render mwiim4.esp 000001 | as=m4"

Exit code 0: all answered. 1: a question went wrong. 2: no copy is running that could answer.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from game import NotNow, Slots, Trouble, patiently  # noqa: E402

TAKEN = 5       # seconds in which a copy that is fine takes a request
QUESTIONS = ("!item", "!render", "!roll", "!id")


def copies(slots):
    """Slots of the copies with the installed mod list. It only reads: taking the lock could hold up a test."""
    file = slots.folder / "state.json"
    games = json.loads(patiently(lambda: file.read_text(encoding="utf-8")))["games"] if file.exists() else {}
    return sorted(slot for slot, g in games.items() if not g.get("own") and (box(slots, slot) / "ready.json").exists())


def box(slots, slot):
    return slots.copy(slot) / "ConsoleBridge" / "questions"


def own_name(question, request, number):
    """The question with a picture name that nobody else uses, and the name that was asked for."""
    if question.split(" ")[0] != "!render":
        return question, None
    fields = [f.strip() for f in question.split("|")]
    wanted = next((f[3:] for f in fields if f.startswith("as=")), f"render-{number}")
    if not re.fullmatch(r"[\w-]{1,100}", wanted, re.ASCII):
        raise Trouble(f"{wanted}: a name has letters, digits, - and _")
    return " | ".join([*(f for f in fields if not f.startswith("as=")), f"as={request}-{number}"]), wanted


def ask_copy(slots, slot, questions, out=None, seconds=60):
    """The answers, or None if this copy doesn't take the request."""
    request, here = f"ask-{secrets.token_hex(4)}", box(slots, slot)
    named = [own_name(q, request, n) for n, q in enumerate(questions, 1)]
    temp = here / "inbox" / f"{request}.tmp"
    waiting = temp.with_suffix(".txt")
    temp.write_text("\n".join(q for q, _ in named) + "\n", encoding="utf-8")
    patiently(lambda: os.replace(temp, waiting), slots.sleep)
    answer, began = here / "outbox" / f"{request}.json", slots.clock()
    while not answer.exists():
        passed = slots.clock() - began
        # The game takes a request by moving it. One that is still there can be taken back.
        if passed > TAKEN and waiting.exists():
            try:
                patiently(waiting.unlink, slots.sleep)
                return None
            except FileNotFoundError:
                pass
        if slot not in copies(slots) and not answer.exists():
            raise Trouble(f"copy {slot} closed or crashed while it answered; ask the questions one by one to see whether one of them did it")
        if passed > TAKEN + seconds * len(questions):
            raise Trouble(f"copy {slot} took the questions but doesn't answer")
        slots.sleep(0.25)
    results = json.loads(patiently(lambda: answer.read_text(encoding="utf-8"), slots.sleep))["results"]
    for result, question, (_, name) in zip(results, questions, named, strict=True):
        result["command"] = question
        if result["output"].startswith("{"):
            result["output"] = json.loads(result["output"])
            picture = result["output"].get("picture")
            if picture and out:
                Path(out).mkdir(parents=True, exist_ok=True)
                target = Path(out).resolve() / f"{name}.png"
                patiently(lambda: shutil.copyfile(picture, target), slots.sleep)
                patiently(lambda: Path(picture).unlink(), slots.sleep)
                result["output"]["picture"] = str(target)
    return results


def ask(slots, questions, out=None, wait=0):
    if bad := [q for q in questions if q.split(" ")[0] not in QUESTIONS or "\n" in q]:
        raise Trouble(f"{bad[0]}: only {', '.join(QUESTIONS)} can be asked")
    names = [n for q in questions if (n := own_name(q, "x", 0)[1]) and "as=" in q]
    if len(names) != len(set(names)):
        raise Trouble("two pictures have the same name")
    deadline = slots.clock() + wait * 60
    while True:
        for slot in copies(slots):
            if (answers := ask_copy(slots, slot, questions, out)) is not None:
                return slot, answers
        if slots.clock() >= deadline:
            raise NotNow("no running copy can answer. Wait with --wait, or claim a copy")
        slots.sleep(5)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", default=os.environ.get("IRONMAN_SLOTS", HERE), help="folder with config.json and the shared state")
    ap.add_argument("--out", help="folder for the pictures")
    ap.add_argument("--wait", type=float, default=0, help="minutes to wait for a copy that can answer")
    ap.add_argument("questions", nargs="+")
    a = ap.parse_args(argv)
    slots = Slots(a.state, json.loads((Path(a.state) / "config.json").read_text(encoding="utf-8")))
    slot, answers = ask(slots, a.questions, a.out, a.wait)
    print(json.dumps({"copy": slot, "answers": answers}, indent=1, ensure_ascii=False))
    return 1 if any(r["error"] for r in answers) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Trouble, NotNow) as error:
        print(f"{'Not now: ' if isinstance(error, NotNow) else ''}{error}", file=sys.stderr)
        sys.exit(2 if isinstance(error, NotNow) else 1)
