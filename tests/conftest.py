import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "latex-preview" / "scripts"))

FIXTURES = ROOT / "tests" / "fixtures"
