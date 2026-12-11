# Installation

Choose the first way that fits:

| You have | Do | Section |
| --- | --- | --- |
| Windows or Linux, and no Python (or you may not install it) | Unpack the portable archive, start `start.bat` or `./start.sh` | [Portable archive](#portable-archive-windows-or-linux-no-python) |
| Python 3.12 or later | One `pip install` command; git is not needed | [With Python](#with-python-one-command) |
| A `.zip` or `.tar.gz` of the source, already downloaded | `pip install` the file | [From a downloaded archive](#from-a-downloaded-archive-zip-or-targz) |
| Plans to change the code, or to run the examples and tests | `git clone`, then an editable install | [From a git clone](#from-a-git-clone) |

Every way gives the browser interface; all but the portable archive also give the
command-line tools and the Python library. Then [run the browser interface](#run-the-browser-interface).

**Not `pip install pyshape`.** On PyPI pySHAPE is
[`pyshape-particles`](https://pypi.org/project/pyshape-particles/); `pyshape` there is an
unrelated project. The Python import name of pySHAPE is `pyshape`.

## Portable archive (Windows or Linux, no Python)

Each [release](https://github.com/DeustoFoam/pySHAPE/releases) has two portable archives,
each with its own Python and pySHAPE with its `web`, `analysis`, `mesh` and `voxel`
extras. No installation, administrator rights, pip or internet are needed.

**Windows:** `pySHAPE-<version>-windows-python<version>.zip` (about 90 MB; 240 MB
unpacked), with the official embeddable Python for Windows. Unzip it anywhere (Desktop,
USB stick) and double-click `start.bat`: the browser interface opens. It still runs
`python.exe`, so computers whose software policy blocks it block the zip too.

**Linux (x86-64, glibc 2.28 or later: Ubuntu 20.04, Debian 10, RHEL 8 and newer):**
`pySHAPE-<version>-linux-x86_64-python<version>.tar.gz` (about 110 MB; 360 MB unpacked),
with a standalone CPython of [python-build-standalone](https://github.com/astral-sh/python-build-standalone).
Unpack it anywhere and run `start.sh` in a terminal:

```bash
tar xzf pySHAPE-0.4.2-linux-x86_64-python3.14.11.tar.gz
cd pySHAPE-0.4.2-linux-x86_64-python3.14.11
./start.sh
```

Started from a file manager instead, `start.sh` opens a terminal itself. Over SSH, without
a graphical session, open the address it prints in a browser after forwarding the port
(`ssh -L 8000:127.0.0.1:8000 host`).

The archives start the browser interface; for the command-line tools and your own Python
scripts, install pySHAPE [with Python](#with-python-one-command). They are built, and
tested by starting them and analysing a particle, by the workflow
`.github/workflows/portable.yml` (`python tools/portable/build.py --target windows` or
`--target linux` builds one on any computer; a release is built on its own system).

## With Python: one command

Python 3.12 or later is required (tested on 3.12, 3.14 and 3.15). In a terminal, create a
virtual environment once, activate it, and install the release with every extra:

```bash
python3 -m venv .venv          # once; Windows: python -m venv .venv
. .venv/bin/activate           # Windows: .venv\Scripts\activate
python -m pip install "pyshape-particles[full]"
pyshape-web                    # opens the browser interface
```

In every new terminal, activate the environment again (the second line) before using
pySHAPE. pip downloads the latest release from PyPI and installs it with its dependencies;
`"pyshape-particles[...]==0.4.2"` installs a given one (from 0.4.2, the first on PyPI).

The virtual environment keeps pySHAPE and its dependencies apart from other Python
software. On Debian, Ubuntu and other systems whose Python is managed by the system,
`pip install` outside one fails with `error: externally-managed-environment` (PEP 668);
there, creating it may first need `sudo apt install python3-full`.

On Python 3.15 the solid-union backend (`manifold3d`) has no binary wheel yet, so
multi-component particles need Python 3.12 to 3.14 for now.

## From a downloaded archive (.zip or .tar.gz)

A release's **Source code (zip)** or **Source code (tar.gz)**, or **Code > Download ZIP**
on the [repository](https://github.com/DeustoFoam/pySHAPE) page (the `main` branch, the
code since the last release), is installed without unpacking it. With the environment
active (see [With Python](#with-python-one-command)), in the folder of the file:

```bash
python -m pip install "pySHAPE-0.4.2.zip[full]"
```

The name in quotes is the file's name, followed by the extras. If the archive is already
unpacked, install the folder that holds `pyproject.toml`:

```bash
cd pySHAPE-0.4.2
python -m pip install ".[full]"
```

## From a git clone

To change the code, or to run the [examples](examples.md) and the tests, which need the
files of the repository:

```bash
git clone https://github.com/DeustoFoam/pySHAPE.git
cd pySHAPE
python -m pip install -e ".[full,dev]"
```

With `-e` (editable) Python reads the code from the clone, so changes, and `git pull`,
take effect without installing again. `python -m pip install -r requirements.txt` installs
the same dependencies without pySHAPE. [Development](development.md) covers the tests and
the documentation.

Another project can depend on a release through git as well:
`"pyshape-particles[mesh,analysis] @ git+https://github.com/DeustoFoam/pySHAPE.git@v0.4.2"`. Pin a
release tag or commit, not a moving branch, for reproducible installations.

## Extras

The core library needs only NumPy, and does not import FastAPI or SciPy at startup. The
commands above install `full`, which is every extra but `dev`; name only those you need
(`"pyshape-particles[web,analysis]"`), or add one later by running the command with it:

| Extra | Purpose |
| --- | --- |
| `mesh` | Trimesh loaders and Manifold solid unions for multi-sphere/multi-component particles; some file formats need additional trimesh dependencies |
| `analysis` | SciPy convex-hull volume and convexity |
| `web` | FastAPI, Uvicorn, multipart uploads, the bundled HTML viewer, and the multi-component union backend |
| `voxel` | scikit-image, tifffile and SciPy for µCT scans and labelled 3D images (`pyshape-voxel`, the Scan page) |
| `full` | `web`, `mesh`, `analysis` and `voxel` together |
| `dev` | Pytest, HTTP test client, and build tooling |

## Run the browser interface

With the environment active:

```bash
pyshape-web              # or: python -m pyshape.web; opens http://127.0.0.1:8000
```

![The Single particle page of the browser interface](images/web-single.png)

The interface opens in your browser once the server is ready, and the window
that started it says where it runs: keep that window open while you use the
interface, and press Ctrl+C there to stop it. If port 8000 is in use, the first
free port after it is used and named in that message.

The command works from any folder. Do not run the file directly
(`python pyshape/web.py`): it is part of the package and fails with
`attempted relative import with no known parent package`.

The install also creates the commands `pyshape-batch`, `pyshape-voxel` and
`pyshape-repair` (see [Command-line tools](cli.md)); `pyshape` alone lists them all. If pip
warns that its `Scripts` folder "is not on PATH", either add that folder to
PATH or use `python -m pyshape.web` and the other `python -m` forms. If a package of the `web`
extra is missing, the command names it and gives the line that installs it
into the Python that ran it. Other problems: [Troubleshooting](troubleshooting.md).

## Updating

Update pySHAPE where it is installed: the virtual environment, the other packages
and your files stay as they are, so there is no need to delete `.venv` or reinstall.
The version installed is in the banner of the browser pages, or:

```bash
python -c "import pyshape; print(pyshape.__version__)"
```

**From 0.4.1 or earlier.** The distribution was then called `pyshape`. Remove it before
installing `pyshape-particles`: both provide the same files, so with the two installed,
removing one later breaks the other.

```bash
python -m pip uninstall pyshape
```

For an editable installation of a git clone, run the `pip install -e ".[...]"` line again
afterwards.

**Installed with one command.** With the environment active:

```bash
python -m pip install --upgrade "pyshape-particles[full]"
```

pip replaces pySHAPE and adds any new dependency; the others are kept.

**Installed from an archive.** Run the same `pip install` with the new archive and
`--upgrade`. An archive of the `main` branch carries the version number of the last release
until the next one, so pip reports it as already installed and keeps the old code: add
`--force-reinstall --no-deps` to replace pySHAPE alone.

**From a git clone.** `git pull`, then, for an editable installation
(`pip install -e`), nothing else: the code is read from the clone. Run the
`pip install -e ".[...]"` line again only when the release notes add a dependency or a
command. A non-editable installation (`pip install .`) is updated by running
`python -m pip install ".[full]"` again; from a folder, pip always
reinstalls.

**Portable archive.** Unpack the new archive and delete the old folder. It keeps
nothing of yours: results are downloaded through the browser, and its `.pyshape-temp`
folder holds only temporary files of the Scan page.

What changed in each version is in the [Changelog](changelog.md). Stop the browser
interface (Ctrl+C in its window) before updating, and start it again afterwards.
