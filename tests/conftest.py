import pytest


@pytest.fixture(autouse=True)
def reg_temporal(tmp_path, monkeypatch):
    """Cada prueba escribe su bitácora en una carpeta temporal, no en reg/ del proyecto."""
    monkeypatch.setenv("CODIFICAI_REG", str(tmp_path / "reg"))
