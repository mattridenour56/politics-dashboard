import sys
from pathlib import Path

# Let tests import pipeline modules the same way run_all.py does.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
