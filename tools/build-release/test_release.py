import json
from collections import Counter
from urllib.error import HTTPError

import pytest

import publish
import release


@pytest.fixture
def data():
    return json.loads((release.BUILDS / "build-2026.12.31-c32fc7d5.json").read_text())


def test_record(data):
    payload = publish.prepare(release.tag(data), "sha")
    assert not payload["prerelease"]
    assert payload["make_latest"] == "false"
    assert Counter(data["results"].values()) == dict(passed=91, partly=18, failed=2, skipped=2, unknown=1)
    assert data["rerun"] == 20
    assert "Magazines 0.8.0 → 0.8.1" in payload["body"]


@pytest.mark.parametrize("bad", [
    r"C:\private", "/home/someone", "username", "@someone", "test" + "@" + "example.invalid",
    "shot.jpg", "error.log", "game.fos", "asset.ba2", "sample (Personal)", "token\nsecret",
])
def test_private_input_never_written(data, tmp_path, bad):
    for patch in ({"changes": [["Added", bad, None, None, None, None]]},
                  {"notes": [bad]}, {"results": {bad: "passed"}}, {"extra": bad},
                  {"build": bad}, {"pending": [[bad, 1, "mag"]]}):
        with pytest.raises((KeyError, ValueError)):
            release.generate(data | patch, tmp_path)
        assert not list(tmp_path.iterdir())


def test_reports(tmp_path):
    def report(name, state, build="12345678"):
        path = tmp_path / name
        row = dict(build=build, state=state, note="private")
        path.write_text(json.dumps(dict(build=build, results={"plugins": row})))
        return path

    plan = {"run": "12345678"}
    first = report("first", "failed")
    last = report("last", "partly")
    result = release.collect(plan, [first, last])
    assert result == dict(plan, results={"plugins": "partly"}, rerun=1)
    with pytest.raises(ValueError):
        release.collect(plan, [first, report("wrong", "passed", "deadbeef")])


@pytest.mark.parametrize("state", ["checking", "failed and rolled back"])
def test_unapproved_and_mismatch(data, tmp_path, monkeypatch, state):
    monkeypatch.setattr(publish, "BUILDS", tmp_path)
    name = release.tag(data)
    release.generate(data | dict(status=state, results={}, rerun=0), tmp_path)
    payload = publish.prepare(name, "sha")
    assert payload["prerelease"] and "Full check not recorded" in payload["body"]
    (tmp_path / (name + ".md")).write_text("unexpected")
    with pytest.raises(ValueError):
        publish.prepare(name, "sha")


def test_create_and_correct(monkeypatch):
    calls = []

    def request(path, method="GET", payload=None):
        if method == "GET":
            if not calls:
                raise HTTPError("", 404, "", {}, None)
            return {"id": 1}
        calls.append((method, path))

    monkeypatch.setattr(publish, "api", request)
    for _ in range(2):
        publish.publish({"tag_name": "build-example", "prerelease": True})
    assert calls == [("POST", ""), ("PATCH", "/1")]


@pytest.mark.parametrize("latest,expected", [(None, True), ("build-old", True), ("plugins-current", False)])
def test_latest_guard(monkeypatch, latest, expected):
    writes = []

    def request(path, method="GET", payload=None):
        if path == "/latest":
            if latest is None:
                raise HTTPError("", 404, "", {}, None)
            return {"tag_name": latest}
        if method == "GET":
            return {"id": 1}
        writes.append(payload["prerelease"])

    monkeypatch.setattr(publish, "api", request)
    publish.publish({"tag_name": "build-example", "prerelease": False})
    assert writes == [expected]
