"""Allow ``python -m photon``."""

from __future__ import annotations

import sys

from photon.cli import main

if __name__ == "__main__":
    sys.exit(main())
