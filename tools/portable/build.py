"""Build the portable archives of pySHAPE's browser interface (issue #12).

Windows: a zip with the official embeddable Python for Windows (64-bit) and a
``start.bat``; unzip it anywhere and double-click ``start.bat``.

Linux: a tar.gz with a standalone CPython for x86-64 Linux (python-build-standalone,
https://github.com/astral-sh/python-build-standalone; glibc 2.28 or later, as the
wheels) and a ``start.sh``; unpack it anywhere and run ``./start.sh``.

Both hold pySHAPE with its ``web``, ``analysis``, ``mesh`` and ``voxel`` extras: no
installation, administrator rights, pip or internet are needed to run them.

Both are built on any system: the wheels of the target are downloaded with pip's
``--platform`` option, so every dependency must have a wheel for it and the chosen
Python (the build fails otherwise).

    python tools/portable/build.py                     # Windows zip, latest 3.14.x
    python tools/portable/build.py --target linux      # Linux tar.gz, latest 3.14.x
    python tools/portable/build.py --python 3.13 --wheel dist/pyshape_particles-0.4.2-py3-none-any.whl
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
FTP = "https://www.python.org/ftp/python/"
EXTRAS = "web,analysis,mesh,voxel"
DEFAULT_PYTHON = "3.14"  # the newest version CI tests with every extra
TARGETS = {"windows": "win32", "linux": "linux"}  # target -> sys.platform

# python-build-standalone: standalone CPython builds, one GitHub release (a date tag)
# holding the newest patch of each Python version.
PBS = "https://github.com/astral-sh/python-build-standalone/releases/download/"
PBS_LATEST = ("https://raw.githubusercontent.com/astral-sh/python-build-standalone/"
              "latest-release/latest-release.json")
PBS_API = "https://api.github.com/repos/astral-sh/python-build-standalone/releases/tags/"
LINUX_TRIPLE = "x86_64-unknown-linux-gnu"
# Wheels for glibc 2.28 or older: pip takes the --platform tags literally, so each is named
# (wheels such as pydantic-core's carry only manylinux_2_17 / manylinux2014).
LINUX_PLATFORMS = ([f"manylinux_2_{minor}_x86_64" for minor in range(28, 4, -1)]
                   + ["manylinux2014_x86_64", "manylinux2010_x86_64", "manylinux1_x86_64"])


def fetch(url: str) -> bytes:
    headers = {}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"  # CI: past the anonymous rate limit
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
        return r.read()


# Windows: the embeddable Python of python.org

def embed_url(version: str) -> str:
    return f"{FTP}{version}/python-{version}-embed-amd64.zip"


def latest_patch(minor: str) -> str:
    """Newest ``minor.N`` release that has an embeddable zip on python.org."""
    listing = fetch(FTP).decode("utf-8", "replace")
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


# Linux: python-build-standalone

def pbs_asset(version: str, tag: str) -> str:
    return f"cpython-{version}+{tag}-{LINUX_TRIPLE}-install_only_stripped.tar.gz"


def pick_pbs_version(python: str, names: list[str], tag: str) -> str:
    """The version of ``python`` (``3.14``: its newest patch; ``3.14.2``: that one) among
    the asset names of the release ``tag``. Pre-releases (``3.16.0a2``) are never chosen."""
    pattern = re.compile(re.escape(pbs_asset("@", tag)).replace("@", r"(\d+\.\d+\.\d+)") + "$")
    versions = [m.group(1) for m in map(pattern.match, names) if m]
    found = [v for v in versions if v == python or v.startswith(python + ".")]
    if not found:
        raise SystemExit(f"No standalone Python {python} for {LINUX_TRIPLE} in the "
                         f"python-build-standalone release {tag}; give another --pbs-release.")
    return max(found, key=lambda v: tuple(map(int, v.split("."))))


def pbs_release(python: str, tag: str | None) -> tuple[str, str]:
    """(version, release tag) of the standalone Python to use: by default the latest release."""
    tag = tag or json.loads(fetch(PBS_LATEST))["tag"]
    names = [asset["name"] for asset in json.loads(fetch(PBS_API + tag))["assets"]]
    return pick_pbs_version(python, names, tag), tag


def download_pbs(version: str, tag: str, dest: Path) -> Path:
    """Download the standalone Python and check it against the release's SHA256SUMS."""
    name = pbs_asset(version, tag)
    sums = fetch(f"{PBS}{tag}/SHA256SUMS").decode()
    expected = next((line.split()[0] for line in sums.splitlines()
                     if line.split()[-1].lstrip("*") == name), None)
    if expected is None:
        raise SystemExit(f"{name} is not in the SHA256SUMS of release {tag}")
    path = dest / name
    urllib.request.urlretrieve(f"{PBS}{tag}/{name}", path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise SystemExit(f"Checksum of {name}: {digest}, expected {expected}")
    return path


def unix_text(path: Path) -> bytes:
    """A launcher or README with Unix line ends, whatever the checkout's."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def write_linux_tar(target: Path, name: str, python_tgz: Path, site_packages: Path,
                    version: str) -> None:
    """Write the tar.gz: the standalone Python as it is (modes, symlinks), the installed
    packages in its site-packages, ``start.sh`` and ``README.txt``, all under ``name/``.

    Modes are set here rather than read from the disk, so a build on Windows gives the
    same archive.
    """
    major_minor = ".".join(version.split(".")[:2])
    packages = f"{name}/python/lib/python{major_minor}/site-packages/"
    now = int(time.time())

    def info(arcname: str, mode: int, size: int = 0, kind: bytes = tarfile.REGTYPE):
        member = tarfile.TarInfo(arcname)
        member.mode, member.size, member.type, member.mtime = mode, size, kind, now
        return member

    with tarfile.open(python_tgz) as source, \
            tarfile.open(target, "w:gz", compresslevel=6) as bundle:
        for member in source:
            data = source.extractfile(member) if member.isfile() else None
            member.name = f"{name}/{member.name}"
            if member.islnk():  # a hard link names the archive path of its target
                member.linkname = f"{name}/{member.linkname}"
            bundle.addfile(member, data)
        for path in sorted(site_packages.rglob("*")):
            if "__pycache__" in path.parts:
                continue
            arcname = packages + path.relative_to(site_packages).as_posix()
            if path.is_dir():
                bundle.addfile(info(arcname, 0o755, kind=tarfile.DIRTYPE))
            else:
                mode = 0o755 if ".so" in path.suffixes else 0o644
                with path.open("rb") as data:
                    bundle.addfile(info(arcname, mode, path.stat().st_size), data)
        for item, source_name, mode in (("start.sh", "start.sh", 0o755),
                                        ("README.txt", "README-linux.txt", 0o644)):
            data = unix_text(HERE / source_name)
            bundle.addfile(info(f"{name}/{item}", mode, len(data)), io.BytesIO(data))


# Both

def build_wheel(out: Path) -> Path:
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", str(out), str(ROOT)],
                   check=True)
    return next(out.glob("pyshape_particles-*.whl"))


def version_of(wheel: Path) -> str:
    return wheel.name.split("-")[1]


def prerelease_constraints(site_packages: Path) -> list[str]:
    """``name<X.Y.Z.dev0`` for each installed pre-release X.Y.Z(a|b|rc|dev)N: the
    constraint that leaves its final releases only.

    pip accepts pre-releases of a package once any requirement names one (manifold3d:
    ``numpy>=1.26.0b1``), so it can choose e.g. numpy 2.6.0rc1 over 2.5.5.
    """
    found = []
    for info in sorted(site_packages.glob("*.dist-info")):
        name, _, release = info.name[:-len(".dist-info")].rpartition("-")
        if re.search(r"(a|b|rc|dev)\d*$", release):
            base = re.match(r"\d+(?:\.\d+)*", release).group()
            found.append(f"{name}<{base}.dev0")
    return found


def install_wheels(wheel: Path, site_packages: Path, platforms: list[str], version: str) -> None:
    """Install pySHAPE and its extras, as wheels of ``platforms``, into ``site_packages``:
    final releases only (installed again, with constraints, if pip chose a pre-release)."""
    major_minor = "".join(version.split(".")[:2])
    constraints: list[str] = []
    constraint_file = Path(tempfile.mkdtemp()) / "constraints.txt"  # not in the archive
    for _ in range(4):
        print(f"{platforms[0]} wheels of {wheel.name}[{EXTRAS}]"
              + (f", with {', '.join(constraints)}" if constraints else ""), flush=True)
        shutil.rmtree(site_packages, ignore_errors=True)
        constraint_file.write_text("".join(c + "\n" for c in constraints), encoding="utf-8")
        subprocess.run([
            sys.executable, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check",
            "--target", str(site_packages), "--constraint", str(constraint_file),
            *(f"--platform={platform}" for platform in platforms), "--python-version", version,
            "--implementation", "cp", "--abi", f"cp{major_minor}", "--only-binary=:all:",
            f"{wheel.resolve()}[{EXTRAS}]",
        ], check=True)
        more = [c for c in prerelease_constraints(site_packages) if c not in constraints]
        if not more:
            break
        constraints += more
    else:
        raise SystemExit(f"pip still chooses pre-releases: {more}")
    shutil.rmtree(constraint_file.parent, ignore_errors=True)
    # Not needed to run, and pip's --target leaves console-script launchers for the host.
    shutil.rmtree(site_packages / "bin", ignore_errors=True)


def build(python: str, wheel: Path | None, out: Path, target: str = "windows",
          pbs_tag: str | None = None) -> Path:
    if target == "windows":
        version = python if python.count(".") == 2 else latest_patch(python)
    else:
        version, pbs_tag = pbs_release(python, pbs_tag)
    major_minor = ".".join(version.split(".")[:2])
    host = f"{sys.version_info.major}.{sys.version_info.minor}"
    if sys.platform != TARGETS[target] or host != major_minor:
        # pip evaluates environment markers (e.g. colorama; platform_system ==
        # "Windows") for this Python, not for the target: a release is built
        # on the target system with the same Python version (as in CI).
        print(f"Warning: building on {sys.platform} with Python {host}: dependencies that "
              f"only {target} or only Python {version} needs may be missing. Build releases "
              f"on {target} with Python {major_minor}.", file=sys.stderr)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        wheel = wheel or build_wheel(tmp / "wheel")
        name = (f"pySHAPE-{version_of(wheel)}-windows-python{version}" if target == "windows"
                else f"pySHAPE-{version_of(wheel)}-linux-x86_64-python{version}")
        if target == "windows":
            target_file = out / f"{name}.zip"
            folder = tmp / name
            python_dir = folder / "python"
            print(f"Embeddable Python {version}: {embed_url(version)}", flush=True)
            archive = tmp / "embed.zip"
            urllib.request.urlretrieve(embed_url(version), archive)
            with zipfile.ZipFile(archive) as embed:
                embed.extractall(python_dir)
            enable_site_packages(next(python_dir.glob("python*._pth")))
            install_wheels(wheel, python_dir / "Lib" / "site-packages", ["win_amd64"], version)
            for item in ("start.bat", "README.txt"):
                shutil.copy(HERE / item, folder / item)
            target_file.unlink(missing_ok=True)
            with zipfile.ZipFile(target_file, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
                for path in sorted(folder.rglob("*")):
                    if "__pycache__" not in path.parts:
                        bundle.write(path, path.relative_to(tmp))
        else:
            target_file = out / f"{name}.tar.gz"
            print(f"Standalone Python {version} (python-build-standalone {pbs_tag})", flush=True)
            python_tgz = download_pbs(version, pbs_tag, tmp)
            site_packages = tmp / "site-packages"
            install_wheels(wheel, site_packages, LINUX_PLATFORMS, version)
            target_file.unlink(missing_ok=True)
            write_linux_tar(target_file, name, python_tgz, site_packages, version)
    size = target_file.stat().st_size / 2 ** 20
    print(f"Written {target_file} ({size:.0f} MiB)")
    return target_file


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", choices=sorted(TARGETS), default="windows",
                        help="system of the archive: windows (zip) or linux (tar.gz); "
                             "default windows")
    parser.add_argument("--python", default=DEFAULT_PYTHON,
                        help="Python version, e.g. 3.14 (newest 3.14.x) or 3.14.2 "
                             f"(default {DEFAULT_PYTHON})")
    parser.add_argument("--pbs-release", default=None,
                        help="linux: python-build-standalone release (date tag) to take Python "
                             "from; default: the latest, which has the newest patch of each "
                             "version")
    parser.add_argument("--wheel", type=Path, default=None,
                        help="pySHAPE wheel to install (default: built from this checkout)")
    parser.add_argument("--out", type=Path, default=ROOT / "dist",
                        help="folder for the archive (default: dist)")
    args = parser.parse_args(argv)
    build(args.python, args.wheel, args.out, args.target, args.pbs_release)


if __name__ == "__main__":
    main()
