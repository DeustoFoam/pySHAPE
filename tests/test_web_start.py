"""Starting pyshape-web (issue #12): free port, browser, start-up message."""
import socket

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")

from pyshape import web  # noqa: E402


@pytest.fixture
def busy_port():
    """A port on 127.0.0.1 that another socket listens on."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    yield sock.getsockname()[1]
    sock.close()


def test_explicit_port_in_use_stops_with_a_message(busy_port):
    with pytest.raises(SystemExit, match=f"cannot use port {busy_port}.*--port"):
        web.bind_server_socket("127.0.0.1", busy_port)


def test_explicit_free_port_is_used():
    sock = web.bind_server_socket("127.0.0.1", 0)
    try:
        assert sock.getsockname()[1] > 0
    finally:
        sock.close()


def test_without_port_the_first_free_one_from_the_default(busy_port, monkeypatch):
    monkeypatch.setattr(web, "DEFAULT_PORT", busy_port)
    sock = web.bind_server_socket("127.0.0.1", None)
    try:
        port = sock.getsockname()[1]
        assert busy_port < port < busy_port + web.PORT_TRIES
    finally:
        sock.close()


def test_without_port_any_free_port_when_all_tried_are_busy(busy_port, monkeypatch):
    monkeypatch.setattr(web, "DEFAULT_PORT", busy_port)
    monkeypatch.setattr(web, "PORT_TRIES", 1)
    sock = web.bind_server_socket("127.0.0.1", None)
    try:
        assert sock.getsockname()[1] not in (0, busy_port)
    finally:
        sock.close()


@pytest.mark.parametrize("host, url", [
    ("127.0.0.1", "http://127.0.0.1:8000/"),
    ("0.0.0.0", "http://127.0.0.1:8000/"),
    ("::", "http://[::1]:8000/"),
    ("::1", "http://[::1]:8000/"),
    ("localhost", "http://localhost:8000/"),
])
def test_browser_url(host, url):
    assert web.browser_url(host, 8000) == url


@pytest.mark.parametrize("platform, env, expected", [
    ("win32", {}, True),
    ("darwin", {}, True),
    ("linux", {}, False),  # no graphical session: lynx would take over the terminal
    ("linux", {"DISPLAY": ":0"}, True),
    ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, True),
])
def test_can_open_browser(monkeypatch, platform, env, expected):
    monkeypatch.setattr(web.sys, "platform", platform)
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert web.can_open_browser() is expected


def test_start_message_names_the_command_to_start_again(monkeypatch):
    monkeypatch.delenv("PYSHAPE_START_COMMAND", raising=False)
    monkeypatch.setattr(web.shutil, "which", lambda name: None)
    text = web.start_message("http://127.0.0.1:8001/", port_note="(port 8000 is in use)",
                             browser="Opened in your browser.")
    assert "running at http://127.0.0.1:8001/" in text
    assert "(port 8000 is in use)" in text and "Opened in your browser." in text
    assert "Ctrl+C" in text
    assert "python -m pyshape.web (the pyshape-web command is not on PATH)" in text
    monkeypatch.setattr(web.shutil, "which", lambda name: "/usr/bin/pyshape-web")
    assert web.start_message("http://127.0.0.1:8000/").endswith("To start it again: pyshape-web")
    monkeypatch.setenv("PYSHAPE_START_COMMAND", "start.bat")  # the portable zip's launcher
    assert web.start_message("http://127.0.0.1:8000/").endswith("To start it again: start.bat")


class FakeServer:
    """Stands in for uvicorn.Server: starts at once and records the sockets."""

    instances = []

    def __init__(self, config):
        self.config = config
        self.started = False
        self.should_exit = False
        FakeServer.instances.append(self)

    def run(self, sockets=None):
        self.sockets = sockets
        self.port = sockets[0].getsockname()[1]
        self.started = True
        # Give the announcing thread time to print before main returns.
        for thread in __import__("threading").enumerate():
            if thread.name == "pyshape-announce":
                thread.join(5)


@pytest.mark.parametrize("no_browser", [False, True])
def test_main_opens_the_browser_unless_asked_not_to(monkeypatch, capsys, no_browser):
    import uvicorn

    opened = []
    FakeServer.instances.clear()
    monkeypatch.setattr(uvicorn, "Server", FakeServer)
    monkeypatch.setattr(web.webbrowser, "open", lambda url: opened.append(url) or True)
    monkeypatch.setattr(web, "can_open_browser", lambda: True)
    web.main(["--port", "0"] + (["--no-browser"] if no_browser else []))
    server = FakeServer.instances[-1]
    url = f"http://127.0.0.1:{server.port}/"
    assert server.config.port == server.port
    assert opened == ([] if no_browser else [url])
    out = capsys.readouterr().out
    assert f"running at {url}" in out
    assert ("Open this address in a browser." in out) == no_browser
    assert "is in use" not in out  # an explicit port is never replaced
    assert server.sockets[0].fileno() == -1  # closed after the server stops


def test_main_without_a_graphical_session_does_not_open_a_browser(monkeypatch, capsys):
    import uvicorn

    monkeypatch.setattr(uvicorn, "Server", FakeServer)
    monkeypatch.setattr(web.webbrowser, "open", lambda url: pytest.fail("browser opened"))
    monkeypatch.setattr(web, "can_open_browser", lambda: False)
    web.main(["--port", "0"])
    assert "No graphical session" in capsys.readouterr().out


def _start_without(package_module, argv0):
    """Start pyshape.web as a command in a fresh Python where one module is missing."""
    import subprocess
    import sys
    from pathlib import Path

    code = (f"import sys, runpy; sys.modules[{package_module!r}] = None; "
            f"sys.argv = [{argv0!r}]; runpy.run_module('pyshape.web', run_name='__main__')")
    root = Path(__file__).resolve().parents[1]
    return subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True,
                          text=True, timeout=60)


@pytest.mark.parametrize("module, package", [
    ("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("python_multipart", "python-multipart"),
])
def test_missing_packages_give_a_message_not_a_traceback(module, package):
    run = _start_without(module, "pyshape-web")
    assert run.returncode == 1
    assert "Traceback" not in run.stderr
    assert f"does not have {package}." in run.stderr
    assert f"-m pip install {package}\n" in run.stderr


def test_missing_web_packages(monkeypatch):
    monkeypatch.setattr(web.importlib.util, "find_spec",
                        lambda name: None if name == "uvicorn" else object())
    assert web.missing_web_packages() == ["uvicorn"]
    text = web.missing_web_message(["uvicorn", "python-multipart"])
    assert "does not have uvicorn, python-multipart" in text
    assert "pip install uvicorn python-multipart" in text and "them" in text
