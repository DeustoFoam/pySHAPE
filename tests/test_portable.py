"""The portable Windows zip's build helpers and launcher (issue #12); no download."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTABLE = ROOT / "tools" / "portable"


def _build_module():
    spec = importlib.util.spec_from_file_location("portable_build", PORTABLE / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_site_packages_added_to_the_path_file(tmp_path):
    build = _build_module()
    pth = tmp_path / "python314._pth"
    pth.write_text("python314.zip\n.\n\n# Uncomment to run site.main() automatically\n#import site\n")
    build.enable_site_packages(pth)
    build.enable_site_packages(pth)  # twice: listed once
    lines = pth.read_text().splitlines()
    assert lines[:3] == ["python314.zip", ".", "Lib\\site-packages"]
    assert lines.count("Lib\\site-packages") == 1
    assert "#import site" in lines  # no user site-packages or PYTHONPATH


def test_embeddable_url():
    build = _build_module()
    assert build.embed_url("3.14.2") == \
        "https://www.python.org/ftp/python/3.14.2/python-3.14.2-embed-amd64.zip"


def test_start_bat():
    raw = (PORTABLE / "start.bat").read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")  # Windows line ends
    text = raw.decode("ascii")
    assert '"%~dp0python\\python.exe" -m pyshape.web %*' in text
    assert 'cd /d "%~dp0"' in text  # .pyshape-temp next to start.bat
    assert "PYSHAPE_START_COMMAND=start.bat" in text  # named in the start-up message
    assert "if errorlevel 1 pause" in text  # an error stays readable
