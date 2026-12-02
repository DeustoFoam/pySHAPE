"""charts.js in a headless browser: D10/D50/D90 and the form classes (#38).

Runs tests/charts_test.html in Chrome, Chromium or Edge and reads its verdict;
skipped when none of them is installed.
"""
import html
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).with_name("charts_test.html")
BROWSERS = ["google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome"]
WINDOWS_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]


def find_browser():
    for name in BROWSERS:
        if path := shutil.which(name):
            return path
    return next((p for p in WINDOWS_PATHS if os.path.exists(p)), None)


def test_charts_js(tmp_path):
    browser = find_browser()
    if browser is None:
        pytest.skip("no Chrome, Chromium or Edge for the JavaScript tests")
    run = subprocess.run(
        [browser, "--headless=new", "--disable-gpu", "--allow-file-access-from-files",
         f"--user-data-dir={tmp_path}", "--dump-dom", PAGE.as_uri()],
        capture_output=True, text=True, timeout=120,
    )
    match = re.search(r'<pre id="out">(.*?)</pre>', run.stdout, re.S)
    assert match, f"no result from the page (exit {run.returncode}): {run.stderr[-2000:]}"
    assert html.unescape(match.group(1)) == "PASS"
