"""Smoke test of the portable Windows zip (issue #12): unzip, start, analyse a particle.

    python tools/portable/smoke_test.py dist/pySHAPE-0.4.0-windows-python3.14.10.zip

On Windows the zip's ``start.bat`` is started (with ``--no-browser`` and a fixed
port); ``--command`` replaces it, e.g. to try the test elsewhere with
``--command "python -m pyshape.web"``. The test checks ``/api/health``, the
three pages, and the analysis of a tetrahedron, then stops the server.
Uses the standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASCII_UNIT = str.maketrans({"µ": "u", "²": "^2", "³": "^3", "⁵": "^5"})  # as pyshape.analysis.ascii_unit
PARTICLE = ROOT / "examples" / "assets" / "Tetrahedron_ascii.stl"


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


def analyse(base: str, path: Path) -> dict:
    """POST /api/analyze with a multipart upload of ``path`` (units mm)."""
    boundary = uuid.uuid4().hex
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"units\"\r\n\r\nmm\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
        f"filename=\"{path.name}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode(),
        path.read_bytes(), f"\r\n--{boundary}--\r\n".encode(),
    ])
    request = urllib.request.Request(
        f"{base}/api/analyze", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


def stop(process: subprocess.Popen) -> None:
    if os.name == "nt":  # start.bat runs python.exe as a child: end the whole tree
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()
    try:
        process.wait(30)
    except subprocess.TimeoutExpired:
        process.kill()


def smoke_test(archive: Path, command: str | None, port: int, timeout: float) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(tmp)
        folder = next(Path(tmp).iterdir())
        for item in ("start.bat", "README.txt", "python/python.exe"):
            assert (folder / item).is_file(), f"{item} missing from the zip"
        args = [f"--port={port}", "--no-browser"]
        if command:
            argv = shlex.split(command) + args
        else:
            argv = ["cmd", "/c", str(folder / "start.bat"), *args]
        log = open(Path(tmp) / "server.log", "w+", encoding="utf-8", errors="replace")
        process = subprocess.Popen(argv, cwd=folder, stdout=log, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + timeout
            while True:
                try:
                    assert json.loads(get(f"{base}/api/health")) == {"status": "ok"}
                    break
                except OSError:
                    if process.poll() is not None or time.monotonic() > deadline:
                        raise SystemExit("The server did not start")
                    time.sleep(1)
            print(f"Started in {timeout - (deadline - time.monotonic()):.0f} s")
            for page in ("/", "/batch", "/scan"):
                assert b"pySHAPE" in get(base + page), f"page {page}"
            result = analyse(base, PARTICLE)
            values = {m["key"]: m for m in result["metrics"]}
            assert values["volume"]["value"] > 0 and values["volume"]["unit"] == "m³", values["volume"]
            assert values["convexity"]["value"] is not None, "SciPy (analysis extra) missing"
            # ASCII unit: the Windows runner's console cannot print "³" (as issue #42).
            unit = values["volume"]["unit"].translate(ASCII_UNIT)
            print(f"Analysed {PARTICLE.name}: volume {values['volume']['value']:.6g} {unit}, "
                  f"reader {result['reader']}")
            # The Scan page's packages (voxel extra) are in the zip.
            scan = urllib.request.Request(f"{base}/api/scan/jobs", data=b"", method="POST")
            with urllib.request.urlopen(scan, timeout=30) as response:
                assert response.status == 200, "Scan page packages missing"
        except BaseException:
            log.seek(0)
            print("Server output:\n" + log.read(), file=sys.stderr)
            raise
        finally:
            stop(process)
            log.seek(0)
            output = log.read()
            log.close()
        assert "running at" in output, output
        print("Smoke test passed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("zip", type=Path)
    parser.add_argument("--command", default=None,
                        help="start command instead of start.bat (run in the unzipped folder)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--timeout", type=float, default=180, help="seconds to wait for the start")
    args = parser.parse_args()
    smoke_test(args.zip, args.command, args.port, args.timeout)


if __name__ == "__main__":
    main()
