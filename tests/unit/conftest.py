from __future__ import annotations

from pathlib import Path

import pytest

from taas_pipeline.config import get_settings
from taas_pipeline.memory import LongTermMemory, SessionMemory

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "requirements"


@pytest.fixture()
def settings(tmp_path):
    return get_settings(taas_offline=True, taas_data_dir=str(tmp_path / "data"))


@pytest.fixture()
def memory(tmp_path):
    mem = LongTermMemory(tmp_path / "mem.db")
    yield mem
    mem.close()


@pytest.fixture()
def session():
    return SessionMemory(0)


@pytest.fixture()
def telecom_text():
    from taas_pipeline.tools.document_reader import read_document
    return read_document(SAMPLES / "cbu_telecom_prd.md")


@pytest.fixture()
def login_text():
    from taas_pipeline.tools.document_reader import read_document
    return read_document(SAMPLES / "login_prd.docx")
