import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from sortaquant import config_problem

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import explore  # noqa: E402


def _renderer() -> Any:
    spec = importlib.util.spec_from_file_location(
        "render_exploratory", ROOT / "scripts" / "render_exploratory.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_configuration_of_the_grid_can_run() -> None:
    configs = explore.grid()
    assert len(configs) == 5 * 3 * 3 * 2
    for name, config in configs.items():
        assert config_problem(json.dumps(config)) is None, name


def test_the_document_and_charts_are_what_the_files_give() -> None:
    renderer = _renderer()
    for name, text in renderer.render().items():
        assert (ROOT / "docs" / name).read_text() == text, (
            f"docs/{name} is out of date: run scripts/render_exploratory.py"
        )


def test_the_grid_and_the_legacy_chunk_file_describe_the_same_sessions() -> None:
    grid = json.loads((ROOT / "docs" / "exploratory-grid.json").read_text())
    legacy = json.loads((ROOT / "docs" / "exploratory.json").read_text())
    headline = grid["chunks"]["plain-strict-100ms-free"]
    assert [c["maker_fills"] for c in legacy["chunks"]] == [c["maker"]["n"] for c in headline]


def test_the_sensitivity_run_repeats_the_headline_exactly() -> None:
    grid = json.loads((ROOT / "docs" / "exploratory-grid.json").read_text())
    sens = json.loads((ROOT / "docs" / "exploratory-sensitivity.json").read_text())
    assert sens["chunks"]["plain"] == grid["chunks"]["plain-strict-100ms-free"]
    assert sens["first_us"] == grid["first_us"] and sens["chunk_messages"] == grid["chunk_messages"]


def test_the_order_limit_holds_in_every_stretch_of_the_headline_run() -> None:
    grid = json.loads((ROOT / "docs" / "exploratory-grid.json").read_text())
    for chunk in grid["chunks"]["plain-strict-100ms-free"]:
        assert chunk["orders"] <= 100 * (grid["chunk_us"] // 10_000_000) + 100
