import sys
from pathlib import Path

import pytest

from core import config

_STORAGE_NAMES = ("STORAGE_DIR", "UPLOADS_DIR", "OUTPUTS_DIR", "TEMP_DIR", "QUIZ_DIR")
_OWN_MODULES = ("core", "app", "test_", "tests")


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("storage")
    fake = {name: root / Path(getattr(config, name)).relative_to(config.STORAGE_DIR) for name in _STORAGE_NAMES}
    for path in fake.values():
        path.mkdir(parents=True, exist_ok=True)

    for mod_name, mod in list(sys.modules.items()):
        if mod is None or not mod_name.startswith(_OWN_MODULES):
            continue
        for name, path in fake.items():
            if isinstance(getattr(mod, name, None), Path):
                monkeypatch.setattr(mod, name, path)

    from core import ai_engine, gdrive_manager, history_manager
    monkeypatch.setattr(history_manager, "DB_PATH", root / "clipforge_v2.db")
    monkeypatch.setattr(config, "QUIZ_USED_FILE", fake["QUIZ_DIR"] / "used_questions.json")
    monkeypatch.setattr(gdrive_manager, "CONFIG_FILE", root / "gdrive_config.json")
    monkeypatch.setattr(gdrive_manager, "TOKEN_FILE", root / "gdrive_token.json")
    monkeypatch.setattr(ai_engine.MultiModelAIEngine, "_instance", None)
    monkeypatch.setenv("CLIPFORGE_OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    yield root
