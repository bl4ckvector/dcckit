"""Put the FrameRangeManager package root on sys.path so `framerange_manager`
(and its bundled `utils`) import when running pytest from anywhere."""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
