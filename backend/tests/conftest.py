from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agent.pipeline import AeroSentinelPipeline
from app.agent.summarizer import generate_session_summary
from app.config import Settings
from app.db import Database
from app.main import create_app
from app.simulator import load_demo_session, load_zones


@pytest.fixture()
def zones():
    return load_zones()


@pytest.fixture()
def fallback_cfg() -> Settings:
    return Settings(llm_mode="fallback", gemini_api_key="")


@pytest.fixture()
def temp_db(tmp_path: Path):
    db_file = tmp_path / "test_aerosentinel.db"
    database = Database(f"sqlite:///{db_file.as_posix()}")
    database.init_db()
    try:
        yield database
    finally:
        database.close()


@pytest.fixture()
def seeded_db(temp_db: Database, fallback_cfg: Settings) -> Database:
    meta, frames, telemetry, _gt = load_demo_session()
    pipe = AeroSentinelPipeline(database=temp_db, cfg=fallback_cfg)
    pipe.process_session(
        session_id=meta["id"],
        session_name=meta["name"],
        mode="simulated",
        frames=frames,
        telemetry_stream=telemetry,
        llm_mode="fallback",
    )
    generate_session_summary(temp_db, meta["id"], mode_override="fallback", persist=True)
    return temp_db


@pytest.fixture()
def seeded_client(tmp_path: Path):
    db_file = tmp_path / "api_test.db"
    database = Database(f"sqlite:///{db_file.as_posix()}")
    cfg = Settings(llm_mode="fallback", gemini_api_key="", database_url=database.database_url)
    app = create_app(database=database, cfg=cfg, auto_seed=True)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        database.close()
