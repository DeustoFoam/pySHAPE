pySHAPE, portable for Linux (x86-64)
====================================

Particle shape analysis in your browser (pySHAPE, https://github.com/DeustoFoam/pySHAPE).
Nothing to install: this folder contains its own Python.

Start
  In a terminal, in this folder:

      ./start.sh

  A few seconds later pySHAPE opens in your browser (address http://127.0.0.1:8000,
  or the next free port; the terminal says which). Keep the terminal open while you use
  pySHAPE; press Ctrl+C there to stop it. Started from a file manager, start.sh opens
  a terminal itself (x-terminal-emulator, gnome-terminal, konsole or xterm).

  Everything runs on this computer: files are analysed here and never uploaded
  anywhere. The server only accepts connections from this computer.

Notes
  - Needs a 64-bit (x86-64) Linux with glibc 2.28 or later (2018 onwards: Ubuntu 20.04,
    Debian 10, RHEL 8 and newer). The Python is python-build-standalone
    (https://github.com/astral-sh/python-build-standalone).
  - The folder can be anywhere (home folder, a USB stick formatted for Linux). The Scan
    page keeps its temporary files in .pyshape-temp inside this folder.
  - Without a graphical session (e.g. over SSH), open the address the terminal gives
    in a browser; with SSH, forward the port first (ssh -L 8000:127.0.0.1:8000 host).
  - Options: ./start.sh --port 8100 (a fixed port), ./start.sh --no-browser.

Cite pySHAPE as described in the README on GitHub (Zenodo DOI 10.5281/zenodo.24004678).
