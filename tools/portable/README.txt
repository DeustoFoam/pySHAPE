pySHAPE, portable for Windows
=============================

Particle shape analysis in your browser (pySHAPE, https://github.com/DeustoFoam/pySHAPE).
Nothing to install: this folder contains its own Python.

Start
  Double-click start.bat. A window opens and, a few seconds later, pySHAPE opens
  in your browser (address http://127.0.0.1:8000, or the next free port; the
  window says which). Keep the window open while you use pySHAPE; close it to stop.

  Everything runs on this computer: files are analysed here and never uploaded
  anywhere. The server only accepts connections from this computer.

Notes
  - The folder can be anywhere (Desktop, a USB stick). The Scan page keeps its
    temporary files in .pyshape-temp inside this folder.
  - If Windows SmartScreen or your IT policy blocks python.exe, this package cannot
    run until it is allowed; install pySHAPE with pip instead (see the README on
    GitHub).
  - Options: start.bat --port 8100 (a fixed port), start.bat --no-browser.

Cite pySHAPE as described in the README on GitHub (Zenodo DOI 10.5281/zenodo.24004678).
