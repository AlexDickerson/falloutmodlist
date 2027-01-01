"""Publish only matching, validated pairs from the main push."""
import json
import os
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from release import BUILDS, render, require, tag


def api(endpoint, method="GET", payload=None):
    url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/releases"
    request = Request(url + endpoint, method=method, headers={
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
        "Content-Type": "application/json",
    }, data=json.dumps(payload).encode() if payload else None)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def prepare(name, sha):
    data = json.loads((BUILDS / (name + ".json")).read_text(encoding="utf-8"))
    require(name == tag(data))
    body = render(data)
    require(body == (BUILDS / (name + ".md")).read_text(encoding="utf-8"))
    return {
        "tag_name": name, "target_commitish": sha, "make_latest": "false",
        "name": f"Build {data['date']} · {data['build']} · {data['status']}",
        "body": body, "prerelease": data["status"] != "good",
    }


def publish(payload):
    # GitHub selects the only stable release even with make_latest=false.
    if not payload["prerelease"]:
        try:
            latest = api("/latest")["tag_name"]
        except HTTPError as exc:
            if exc.code != 404:
                raise
            latest = None
        if not latest or latest.startswith("build-"):
            payload = dict(payload, prerelease=True)

    try:
        existing = api("/tags/" + payload["tag_name"])
    except HTTPError as exc:
        if exc.code != 404:
            raise
        api("", "POST", payload)
    else:
        api(f"/{existing['id']}", "PATCH", payload)


if __name__ == "__main__":
    sha = os.environ["GITHUB_SHA"]
    files = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "-z", os.environ["BEFORE"], sha, "--", "builds/"],
        text=True,
    ).split("\0")
    names = {p.removeprefix("builds/").rsplit(".", 1)[0] for p in files if p.endswith((".json", ".md"))}
    releases = [prepare(name, sha) for name in sorted(names)]
    for release in releases:
        publish(release)
