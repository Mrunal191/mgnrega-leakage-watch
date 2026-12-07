import os
import tempfile
from pathlib import Path

import pytest

# Point the app at a throwaway database BEFORE any app module is imported.
_TMP = Path(tempfile.mkdtemp(prefix="mw_test_"))
os.environ["MW_DB_PATH"] = str(_TMP / "test.db")
os.environ["MW_DATA_DIR"] = str(_TMP)
os.environ["MW_LLM_ENABLED"] = "0"


@pytest.fixture(scope="session")
def small_tables():
    from app.data.generate import generate
    return generate(seed=11, n_districts=2, blocks_per_district=2, gps_per_block=4, n_rings=3)


@pytest.fixture(scope="session")
def pipeline_meta(small_tables):
    from app.pipeline.run import run
    return run(tables={k: v.copy() for k, v in small_tables.items()}, verbose=False)


@pytest.fixture(scope="session")
def client(pipeline_meta):
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)
