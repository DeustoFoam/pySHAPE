# Contributing to pySHAPE

Bug reports, questions and pull requests are welcome on
[GitHub](https://github.com/DeustoFoam/pySHAPE/issues). For a bug, the issue
template asks for the pySHAPE version, the extras installed and, if possible, a
small file that shows the problem.

[docs/development.md](docs/development.md) explains how to install the
development tools, run the tests, regenerate the reference pages and where a
change goes; [docs/architecture.md](docs/architecture.md) describes the code.
In short, before opening a pull request:

```bash
python -m pip install -e ".[mesh,analysis,web,voxel,dev]"
python -m pytest -q tests
python tools/make_reference.py   # after changing a result key, signature, option or endpoint
```

and add a line to the "Unreleased" section of [CHANGELOG.md](CHANGELOG.md)
(Added, Changed or Fixed). pySHAPE is licensed under the GPL (see
[LICENSE](LICENSE)); contributions are accepted under the same licence, and
the attribution to SHAPE must be kept.
