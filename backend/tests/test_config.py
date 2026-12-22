from app.config import load_settings


def test_railway_storage_wins_over_a_copied_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./ndr.db")
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)
    assert load_settings().database_path == "./ndr.db"
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", "/data")
    assert load_settings().database_path == "/data/ndr.db"
    monkeypatch.setenv("DATABASE_URL", "sqlite:////data/ndr.db")
    assert load_settings().database_path == "/data/ndr.db"
