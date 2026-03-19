from __future__ import annotations

import json
from pathlib import Path

from live.state_store import JsonStateStore


def test_state_store_loads_bom(tmp_path: Path) -> None:
    payload = {"initial_balance": 10000.0, "day_key": "2026-02-16"}
    data = json.dumps(payload).encode("utf-8")
    bom = b"\xef\xbb\xbf"
    path = tmp_path / "state.json"
    path.write_bytes(bom + data)

    store = JsonStateStore(path)
    state = store.load()
    assert state.initial_balance == 10000.0
    assert state.day_key == "2026-02-16"
