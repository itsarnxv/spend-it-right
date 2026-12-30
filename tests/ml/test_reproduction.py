import json
import os
import shutil
import subprocess
import sys

import pytest

from scripts import reproduce_results as replay


def test_standard_library_replay_and_mismatch(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copyfile(replay.ROOT / "scripts/reproduce_results.py", scripts / "reproduce_results.py")
    results = tmp_path / "results"
    results.mkdir()
    for name in ("predictions.json", "validation.json", "metrics.json"):
        shutil.copyfile(replay.RESULTS / name, results / name)

    def run():
        return subprocess.run(
            [sys.executable, "-I", "-S", "scripts/reproduce_results.py"],
            cwd=tmp_path,
            env={k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH") if k in os.environ},
            capture_output=True,
            text=True,
            timeout=30,
        )

    output = tmp_path / "output/reproduce/metrics.json"
    result = run()
    assert result.returncode == 0, result.stdout + result.stderr
    assert replay.load(output)["mismatches"] == []
    forecasts = results / "predictions.json"
    data = replay.load(forecasts)
    first = next(iter(data["dates"].values()))
    first["models"]["ARIMA"][1][0] += 5000
    forecasts.write_text(json.dumps(data), encoding="utf-8")
    assert run().returncode == 1
    assert replay.load(output)["mismatches"] == ["Trend ARIMA"]


def test_rejects_private_sources_and_invalid_plans():
    with pytest.raises(ValueError, match="synthetic"):
        replay.calculate({"source": "OAUTH_VERIFIED"}, {}, {})
    pool = {i: [9000, 5000, None] for i in range(4)}
    posts = dict.fromkeys(pool, 1)
    with pytest.raises(ValueError, match="budget cap"):
        replay.allocation(pool, posts, 19999)
    pool[1][-1] = "AVOID_LIST_CONFLICT"
    with pytest.raises(ValueError, match="Excluded"):
        replay.allocation(pool, posts, 20000)
