#!/usr/bin/env python3
"""YakHack setup wizard. See setup_wizard/cli.py, or run with --help."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from setup_wizard.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
