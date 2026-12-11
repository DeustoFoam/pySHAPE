"""``python -m pyshape``: the same as the ``pyshape`` command."""
import sys

from .cli import main

sys.exit(main())
