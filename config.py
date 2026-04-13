"""
Configuration for the log anomaly detection system.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ──────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent
ANOMALY_RULES_PATH = PROJECT_ROOT / "anomaly_detection.md"
SAMPLE_INPUT_PATH = PROJECT_ROOT / "sample_input.json"

# ── Gemini ─────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-2.5-flash"

# ── Thresholds (defaults; overridden by anomaly_detection.md) ──────────
DEFAULT_SPIKE_MULTIPLIER = 2.0        # flag if count >= baseline * this
DEFAULT_NEW_ERROR_MIN_COUNT = 3       # flag new errors only above this count
DEFAULT_RPS_TOLERANCE = 0.3           # allow 30 % RPS-proportional growth
DEFAULT_CONFIDENCE_LOW_THRESHOLD = 0.4
