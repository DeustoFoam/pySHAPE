"""Build the portable Windows zip of pySHAPE's browser interface (issue #12).

The zip holds the official embeddable Python for Windows (64-bit) with pySHAPE
and its ``web``, ``analysis``, ``mesh`` and ``voxel`` extras installed, and a
``start.bat`` that starts the browser interface. Unzip it anywhere and
double-click ``start.bat``: no installation, administrator rights, pip or
internet are needed.

It runs on any system: the Windows wheels are downloaded with pip's
``--platform`` option, so every dependency must have a Windows wheel for the
chosen Python (the build fails otherwise).

    python tools/portable/build.py                  # latest 3.14.x, wheel built from this checkout
    python tools/portable/build.py --python 3.13 --wheel dist/pyshape-0.4.1-py3-none-any.whl
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
FTP = "https://www.python.org/ftp/python/"
EXTRAS = "web,analysis,mesh,voxel"
DEFAULT_PYTHON = "3.14"  # the newest version CI tests with every extra


def embed_url(version: str) -> str:
    return f"{FTP}{version}/python-{version}-embed-amd64.zip"


def latest_patch(minor: str) -> str:
    """Newest ``minor.N`` release that has an embeddable zip on python.org."""
    with urllib.request.urlopen(FTP, timeout=60) as response:
        listing = response.read().decode("utf-8", "replace")
    patches = sorted({int(n) for n in re.findall(rf'href="{re.escape(minor)}\.(\d+)/"', listing)},
                     reverse=True)
    for patch in patches:
        version = f"{minor}.{patch}"
        try:
            urllib.request.urlopen(urllib.request.Request(embed_url(version), method="HEAD"),
                                   timeout=60).close()
            return version
        except OSError:
            continue  # source-only (security) release, or not yet published
    raise SystemExit(f"No embeddable Python {minor}.x found on {FTP}")


def enable_site_packages(pth: Path) -> None:
    """Add ``Lib\\site-packages`` to the embeddable Python's ``._pth`` path file.

    The ``._pth`` file replaces ``sys.path``; the folder is listed there
    rather than through ``import site``, so nothing outside the zip's folder
    (user site-packages, PYTHONPATH) is read.
    """
    lines = pth.read_text(encoding="utf-8").splitlines()
    if "Lib\\site-packages" not in lines:
        lines.insert(lines.index(".") + 1 if "." in lines else len(lines), "Lib\\site-packages")
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_wheel(out: Path) -> Path:
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", str(out), str(ROOT)],
                   check=True)
    return next(out.glob("pyshape-*.whl"))


def version_of(wheel: Path) -> str:
    return wheel.name.split("-")[1]


def build(python: str, wheel: Path | None, out: Path) -> Path:
    version = python if python.count(".") == 2 else latest_patch(python)
    major_minor = "".join(version.split(".")[:2])
    host = f"{sys.version_info.major}.{sys.version_info.minor}"
    if sys.platform != "win32" or host != ".".join(version.split(".")[:2]):
        # pip evaluates environment markers (e.g. colorama; platform_system ==
        # "Windows") for this Python, not for the target: a release is built
        # on Windows with the same Python version (as in CI).
        print(f"Warning: building on {sys.platform} with Python {host}: dependencies that "
              f"only Windows or only Python {version} needs may be missing. Build releases "
              f"on Windows with Python {'.'.join(version.split('.')[:2])}.", file=sys.stderr)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        wheel = wheel or build_wheel(tmp / "wheel")
        name = f"pySHAPE-{version_of(wheel)}-windows-python{version}"
        folder = tmp / name
        python_dir = folder / "python"
        print(f"Embeddable Python {version}: {embed_url(version)}")
        archive = tmp / "embed.zip"
        urllib.request.urlretrieve(embed_url(version), archive)
        with zipfile.ZipFile(archive) as embed:
            embed.extractall(python_dir)
        enable_site_packages(next(python_dir.glob("python*._pth")))
        print(f"Windows wheels of {wheel.name}[{EXTRAS}]")
        subprocess.run([
            sys.executable, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check",
            "--target", str(python_dir / "Lib" / "site-packages"),
            "--platform", "win_amd64", "--python-version", version,
            "--implementation", "cp", "--abi", f"cp{major_minor}", "--only-binary=:all:",
            f"{wheel.resolve()}[{EXTRAS}]",
        ], check=True)
        # Not needed to run, and pip's --target leaves console-script launchers for Windows.
        shutil.rmtree(python_dir / "Lib" / "site-packages" / "bin", ignore_errors=True)
        for item in ("start.bat", "README.txt"):
            shutil.copy(HERE / item, folder / item)
        out.mkdir(parents=True, exist_ok=True)
        target = out / f"{name}.zip"
        target.unlink(missing_ok=True)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
            for path in sorted(folder.rglob("*")):
                if "__pycache__" not in path.parts:
                    bundle.write(path, path.relative_to(tmp))
    size = target.stat().st_size / 2 ** 20
    print(f"Written {target} ({size:.0f} MiB)")
    return target


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--python", default=DEFAULT_PYTHON,
                        help="Python version, e.g. 3.14 (newest 3.14.x) or 3.14.2 "
                             f"(default {DEFAULT_PYTHON})")
    parser.add_argument("--wheel", type=Path, default=None,
                        help="pySHAPE wheel to install (default: built from this checkout)")
    parser.add_argument("--out", type=Path, default=ROOT / "dist",
                        help="folder for the zip (default: dist)")
    args = parser.parse_args(argv)
    build(args.python, args.wheel, args.out)


if __name__ == "__main__":
    main()
