"""The portable archives' build helpers and launchers (issue #12); no download."""
import importlib.util
import io
import tarfile

import pytest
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


def test_start_sh():
    raw = (PORTABLE / "start.sh").read_bytes()
    assert b"\r" not in raw and raw.startswith(b"#!/bin/sh\n")  # Unix line ends, any checkout
    text = raw.decode("ascii")
    assert '"$here/python/bin/python3" -I -m pyshape.web "$@"' in text  # only its own packages
    assert 'cd "$here"' in text  # .pyshape-temp next to start.sh
    assert 'PYSHAPE_START_COMMAND="./start.sh' in text  # named in the start-up message
    assert "PYSHAPE_IN_TERMINAL" in text  # opens a terminal once, not in a loop
    assert b"\r" not in (PORTABLE / "README-linux.txt").read_bytes()


def test_standalone_python_version_is_chosen_from_the_release():
    build = _build_module()
    tag = "20261210"
    names = [build.pbs_asset(v, tag) for v in ("3.13.18", "3.14.9", "3.14.11", "3.16.0a2")]
    names += ["cpython-3.14.11+20261210-x86_64-unknown-linux-gnu-install_only.tar.gz",
              "cpython-3.14.11+20261210-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz",
              "SHA256SUMS"]
    assert build.pick_pbs_version("3.14", names, tag) == "3.14.11"
    assert build.pick_pbs_version("3.14.9", names, tag) == "3.14.9"
    assert build.pick_pbs_version("3.13", names, tag) == "3.13.18"
    for missing in ("3.16", "3.12", "3.14.2"):  # 3.16: only a pre-release
        with pytest.raises(SystemExit):
            build.pick_pbs_version(missing, names, tag)


def test_prereleases_get_a_constraint(tmp_path):
    build = _build_module()
    for info in ("numpy-2.6.0rc1", "scipy-1.18.1", "foo-1.0b2", "bar-2.dev3", "pyshape-0.4.1"):
        (tmp_path / f"{info}.dist-info").mkdir()
    assert build.prerelease_constraints(tmp_path) == [
        "bar<2.dev0", "foo<1.0.dev0", "numpy<2.6.0.dev0"]


def test_linux_tar_layout_and_modes(tmp_path):
    build = _build_module()
    python_tgz = tmp_path / "python.tar.gz"
    with tarfile.open(python_tgz, "w:gz") as fake:
        for name, mode, data in (("python/bin/python3.14", 0o775, b"ELF"),
                                 ("python/lib/python3.14/site-packages/README.txt", 0o664, b"x")):
            member = tarfile.TarInfo(name)
            member.mode, member.size = mode, len(data)
            fake.addfile(member, io.BytesIO(data))
        link = tarfile.TarInfo("python/bin/python3")
        link.type, link.linkname = tarfile.SYMTYPE, "python3.14"
        fake.addfile(link)
        hard = tarfile.TarInfo("python/bin/python3.14-copy")
        hard.type, hard.linkname = tarfile.LNKTYPE, "python/bin/python3.14"
        fake.addfile(hard)
    site = tmp_path / "site-packages"
    for name in ("pkg/__init__.py", "pkg/_core.cpython-314-x86_64-linux-gnu.so",
                 "pkg/__pycache__/__init__.cpython-314.pyc"):
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_bytes(b"")
    target = tmp_path / "out.tar.gz"
    build.write_linux_tar(target, "pySHAPE-0", python_tgz, site, "3.14.11")
    with tarfile.open(target) as bundle:
        members = {m.name: m for m in bundle.getmembers()}
        start = bundle.extractfile("pySHAPE-0/start.sh").read()
    sp = "pySHAPE-0/python/lib/python3.14/site-packages/"
    assert members["pySHAPE-0/python/bin/python3.14"].mode == 0o775  # kept from the source
    assert members["pySHAPE-0/python/bin/python3"].linkname == "python3.14"  # relative: kept
    assert members["pySHAPE-0/python/bin/python3.14-copy"].linkname == "pySHAPE-0/python/bin/python3.14"
    assert members[sp + "README.txt"].isfile()
    assert members[sp + "pkg"].isdir() and members[sp + "pkg/__init__.py"].mode == 0o644
    assert members[sp + "pkg/_core.cpython-314-x86_64-linux-gnu.so"].mode == 0o755
    assert not any("__pycache__" in name for name in members)
    assert members["pySHAPE-0/start.sh"].mode == 0o755 and b"\r" not in start
    assert members["pySHAPE-0/README.txt"].mode == 0o644
    added = [m for name, m in members.items() if "/python/bin/" not in name and not name.endswith("site-packages/README.txt")]
    assert all(m.mtime > 0 for m in added)  # not 1970
