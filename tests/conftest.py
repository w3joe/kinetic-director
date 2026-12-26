"""Every test uses private storage, even when the review service is running."""

from types import SimpleNamespace

import pytest

import director
import render
import studio


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch):
    home = tmp_path / "studio"
    assets = tmp_path / "assets"
    assets.mkdir()
    monkeypatch.setenv("KINETIC_HOME", str(home))
    for module in (director, render, studio):
        monkeypatch.setattr(module, "HOME", home)
        if hasattr(module, "ASSETS"):
            monkeypatch.setattr(module, "ASSETS", assets)
    monkeypatch.setattr(studio, "STATE", home / "state.json")
    monkeypatch.setenv("KINETIC_ENGINE", "CYCLES")
    monkeypatch.setenv("KINETIC_LOCK_DIR", str(tmp_path / "locks"))
    return SimpleNamespace(home=home, assets=assets)


@pytest.fixture
def take():
    return {
        "id": "0123456789ab",
        "asset": director.inspect_asset(),
        "shots": director.defaults(),
        "outputs": {},
    }
