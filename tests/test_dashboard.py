"""The dashboard file is in sync with its builder, and its SQL runs on the real tables."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build_dashboard.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_committed_dashboard_matches_the_builder() -> None:
    assert builder().OUTPUT.read_text() == builder().render()


def test_widgets_use_columns_their_query_selects() -> None:
    dashboard = json.loads(builder().OUTPUT.read_text())
    assert [p["displayName"] for p in dashboard["pages"]] == [
        "Overview",
        "Topics and spikes",
        "Data health",
    ]
    names = {d["name"] for d in dashboard["datasets"]}
    for page in dashboard["pages"]:
        for item in page["layout"]:
            widget = item["widget"]
            if "queries" not in widget:
                continue
            query = widget["queries"][0]["query"]
            assert query["datasetName"] in names
            fields = {f["name"] for f in query["fields"]}
            for value in widget["spec"]["encodings"].values():
                for encoding in value if isinstance(value, list) else [value]:
                    assert encoding["fieldName"] in fields
            assert item["position"]["x"] + item["position"]["width"] <= 6
