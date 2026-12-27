"""python -m pytest. Runs without Windows or the game."""
import json
import threading
import urllib.error
import urllib.request

import pytest

import couch_view as cv

KEY = "k" * 32


def test_key_is_made_once(tmp_path):
    key = cv.load_key(tmp_path)
    assert len(key) >= 20 and cv.load_key(tmp_path) == key


@pytest.mark.parametrize("query", ["", "key=", "key=wrong", f"key={KEY[:-1]}", f"KEY={KEY}", "key=%C3%A9"])
def test_wrong_key(query):
    assert not cv.allowed(query, KEY)


def test_right_key():
    assert cv.allowed(f"pid=1&key={KEY}", KEY)
    assert not cv.allowed("key=", "")


STATE = {"claims": {"a": {"who": "Thread", "what": "a test", "pc": False, "waiting": False}},
         "games": {"2": {"process": [10, 100], "claim": "a"}}}


def test_labels():
    found = cv.labels(STATE, [(11, 110), (10, 100)])
    assert found[0] == {"pid": 10, "slot": 2, "who": "Thread", "what": "a test"}
    assert found[1] == {"pid": 11, "slot": None, "who": "Not started by a test", "what": ""}


def test_a_reused_pid_is_not_the_same_copy():
    assert cv.labels(STATE, [(10, 999)])[0]["slot"] is None


def test_whoever_has_the_whole_pc():
    state = {"claims": {"p": {"who": "Installer", "what": "install", "pc": True, "waiting": False}}, "games": {}}
    assert cv.labels(state, [(5, 1)])[0]["who"] == "Installer"


def test_pictures_are_reused_and_age():
    now, taken = [0.0], []
    pictures = cv.Pictures(lambda pid, limit: taken.append(pid) or b"same", clock=lambda: now[0])
    pictures.get(1, 0)
    now[0] = 0.5
    assert pictures.get(1, 0)[1] == 0.5 and len(taken) == 1
    now[0] = 20.0
    assert pictures.get(1, 0)[2] == 20.0 and len(taken) == 2


def test_no_picture():
    assert cv.Pictures(lambda pid, limit: None).get(1, 0) is None


@pytest.fixture
def server():
    pictures = cv.Pictures(lambda pid, limit: b"jpeg" if pid == 10 else None)
    s = cv.Server(("127.0.0.1", 0), cv.handler(KEY, lambda: [(10, 100)], pictures, lambda: STATE))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()
    s.server_close()


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


@pytest.mark.parametrize("path", ["/", "/state", "/shot?pid=10", "/key.txt"])
def test_every_request_needs_the_key(server, path):
    assert get(server + path)[0] == 403
    assert get(server + path + ("&" if "?" in path else "?") + "key=wrong")[0] == 403


def test_pages(server):
    assert b"Fallout test copies" in get(f"{server}/?key={KEY}")[1]
    assert json.loads(get(f"{server}/state?key={KEY}")[1])["copies"][0]["who"] == "Thread"
    assert get(f"{server}/shot?pid=10&key={KEY}") == (200, b"jpeg")
    assert get(f"{server}/shot?pid=11&key={KEY}")[0] == 503
    assert get(f"{server}/key.txt?key={KEY}")[0] == 404


def test_rule_must_name_this_program():
    assert cv.rule_allows("Program: C:\\Py\\PythonW.exe", "c:\\py\\pythonw.exe")
    assert not cv.rule_allows("Program: C:\\Old\\pythonw.exe", "c:\\py\\pythonw.exe")
