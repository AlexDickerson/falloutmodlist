"""Turn reviewed install facts and private game-check reports into public text."""
import argparse
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILDS = ROOT / "builds"
# No prose from private inputs. Review new public labels here.
MODS = {
    "dlc": "DLC entry suppression (candidate patch absent from the copied manifest)",
    "lights": "Shootable Lights", "dark": "Darkness (darker nights and interiors)",
    "mcm": "MCM Booster", "mag": "Magazines", "prone": "Prone", "engine": "Engine Fixes",
}
NOTES = {
    "material": "The M4/AK magazine material is missing or unreadable (ALE-435).",
    "reload": "The reload key sometimes gives no explanation for a refusal (ALE-463).",
    "flamer": "Flamer fire rate was inconclusive. The weapon never became ready.",
    "special": "Bullet time toggle and the appearance change need a different test setup.",
    "snapshot": "Compared the copied plugin manifest and install records. A full mod inventory diff is not recorded.",
    "castle": "Castle memory saves were refreshed separately at 20:42 ET, after these checks.",
}
STATES = {
    "failed": "Fail", "unknown": "Not recorded", "skipped": "Skipped",
    "partly": "Partial (manual review remains)", "passed": "Pass",
}
CHECKS = set(Path(__file__).with_name("checks.txt").read_text().split())


def require(ok):
    if not ok:
        raise ValueError("Unrecognized or inconsistent release data")


def token(value, pattern=r"[0-9a-f]{8}"):
    require(isinstance(value, str) and re.fullmatch(pattern, value))
    return value


def number(n):
    require(type(n) is int and 0 < n < 10**7)
    return n


def tag(data):
    day = date.fromisoformat(data["date"])
    require(day.isoformat() == data["date"])
    return f"build-{day:%Y.%m.%d}-{token(data['build'])}"


def render(d):
    require(set(d) == {"date", "build", "previous", "ai", "run", "status",
                       "changes", "notes", "results", "pending", "rerun", "previous_ai", "previous_run"})
    tag(d)
    require(d["status"] in ("checking", "good", "failed and rolled back"))
    lines = [f"**{d['status'].capitalize()}** · {d['date']} · New Features {d['build']}", ""]
    if d["status"] == "good":
        lines += ["Good is the installer verdict. GitHub may label this a prerelease to keep it out of Latest.", ""]
    for key, label in (("ai", "AI Tests"), ("run", "Full check")):
        lines.append(f"- {label} · {token(d[key]) if d[key] is not None else 'not recorded'}")
    if d["ai"] and d["run"] and d["run"] != d["ai"]:
        lines += ["", "The full check recorded a different ID from AI Tests. The cause is not recorded."]
    lines += ["", f"## Changes since {token(d['previous'])}", ""]
    if d["previous_ai"] is not None and d["previous_run"] is not None:
        lines += [f"Previous AI Tests {token(d['previous_ai'])} · full check {token(d['previous_run'])}", ""]
    else:
        require(d["previous_ai"] is None and d["previous_run"] is None)
    for key in ("changes", "notes", "pending"):
        require(isinstance(d[key], list) or (key == "pending" and d[key] is None))
    for row in d["changes"]:
        require(isinstance(row, list))
        action, mod, old, new, pr, issue = row
        require(action in ("Added", "Updated", "Removed"))
        line = f"- {action} {MODS[mod]}"
        for v in (old, new):
            if v is not None:
                token(v, r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}")
        if action == "Updated":
            line += f" {old or 'not recorded'} → {new or 'not recorded'}"
        elif new or old:
            line += f" {new or old}"
        require(pr is not None or issue is None)
        if pr is not None:
            line += f" · #{number(pr)} · " + (f"ALE-{number(issue)}" if issue is not None else "issue not recorded")
        lines.append(line)
    if not d["changes"]:
        lines.append("Changes not recorded.")
    for note in d["notes"]:
        if note in ("snapshot", "castle"):
            lines += ["", NOTES[note]]
    lines += ["", "## Test results", ""]
    results = d["results"]
    require(isinstance(results, dict) and results.keys() <= CHECKS)
    require(all(v in STATES for v in results.values()))
    require(type(d["rerun"]) is int and 0 <= d["rerun"] <= len(results))
    if results:
        require(d["run"])
        lines += [" · ".join(f"{list(results.values()).count(s)} {label.lower().split(' (')[0]}"
                             for s, label in reversed(STATES.items())), ""]
        if d["rerun"]:
            lines += [f"Latest result per check, including {d['rerun']} reruns.", ""]
    else:
        lines.append("Full check not recorded.")
    for note in d["notes"]:
        if note not in ("snapshot", "castle"):
            lines.append("- " + NOTES[note])
    for state, label in STATES.items():
        names = sorted(k for k, v in results.items() if v == state)
        if not names:
            continue
        items = [f"- {name}" for name in names]
        if len(items) > 6:
            lines += ["", f"<details><summary>{label} ({len(items)})</summary>", "",
                      *items, "", "</details>"]
        else:
            lines += ["", f"**{label}**", "", *items]
    lines += ["", "## Merged but not installed", ""]
    if d["pending"] is None:
        lines.append("Not recorded.")
    elif not d["pending"]:
        lines.append("None confirmed for this interval.")
    else:
        for row in d["pending"]:
            require(isinstance(row, list))
            pr, issue, mod = row
            lines.append(f"- #{number(pr)} · ALE-{number(issue)} · {MODS[mod]}")
    return "\n".join(lines) + "\n"


def collect(plan, reports):
    """Reports are aggregate results.json files in execution order."""
    plan = plan.copy()
    results = {}
    rerun = set()
    for path in reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        require(report["build"] == plan["run"])
        for key, row in report["results"].items():
            base = report.get("server_base") is True and row.get("on") == "server"
            expected = token(plan["ai"]) if base else plan["run"]
            require(row["build"] == expected and key in CHECKS)
            if row["state"] == "skipped" and key in results:
                continue       # an omitted setup never supersedes a measurement
            if key in results:
                rerun.add(key)
            results[key] = row["state"]
    for key in plan.pop("skipped", []):
        require(results[key] in ("unknown", "skipped"))
        results[key] = "skipped"
    return dict(plan, results=results, rerun=len(rerun))


def generate(data, out=BUILDS):
    body = render(data)
    name = tag(data)
    out.mkdir(exist_ok=True)
    for ext, content in (("json", json.dumps(data, indent=2, sort_keys=True) + "\n"), ("md", body)):
        (out / f"{name}.{ext}").write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("reports", nargs="*", type=Path)
    args = cli.parse_args()
    generate(collect(json.loads(args.plan.read_text(encoding="utf-8")), args.reports))
