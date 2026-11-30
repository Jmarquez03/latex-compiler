"""Entry point used by the launchers: python -I run.py <command> ..."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from latex_preview.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
