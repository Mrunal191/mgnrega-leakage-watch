"""Central configuration. All values can be overridden with environment variables."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("MW_DATA_DIR", BACKEND_DIR / "data"))
DB_PATH = Path(os.getenv("MW_DB_PATH", DATA_DIR / "mgnrega_watch.db"))
RAW_DIR = DATA_DIR / "raw"          # scraper cache (HTML) - not committed
REPO_DIR = BACKEND_DIR.parent
DATASET_DIR = REPO_DIR / "dataset"
REAL_RAW_DIR = DATASET_DIR / "real" / "raw"           # official district aggregates (committed)
PRIVATE_DIR = DATASET_DIR / "private"                 # real worker-level files - NEVER committed

# Illustrative unskilled wage rate (Rs/day) used by the synthetic generator.
# Real notified wage rates differ by state and year - check the MoRD notification.
WAGE_RATE = int(os.getenv("MW_WAGE_RATE", "300"))
HOUSEHOLD_DAY_CAP = 100             # MGNREGA Sec. 3: 100 days per household per financial year

# Risk thresholds
FLAG_PERCENTILE = float(os.getenv("MW_FLAG_PERCENTILE", "95"))   # IF score percentile -> flagged
HIGH_RISK = 80                       # risk score bands (0-100)
MEDIUM_RISK = 60

# Local LLM (Ollama) for the Sahayak assistant
OLLAMA_URL = os.getenv("MW_OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("MW_OLLAMA_MODEL", "qwen2.5:3b-instruct")
OLLAMA_TIMEOUT = float(os.getenv("MW_OLLAMA_TIMEOUT", "120"))
LLM_ENABLED = os.getenv("MW_LLM_ENABLED", "1") == "1"

# Demo officer login (change in .env for any real deployment)
ADMIN_USER = os.getenv("MW_ADMIN_USER", "officer")
ADMIN_PASSWORD = os.getenv("MW_ADMIN_PASSWORD", "audit@123")
