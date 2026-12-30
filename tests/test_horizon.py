import csv
import io
import pytest


def test_peak_metrics_and_alerts_only_after_cutoff(env):
    service, req = env
    fid = req("POST", "forecasts", {"dataset": "event2", "correct_until": 20}, code=202)["id"]
    service.process_one()
    record = service.detail(fid)
    result = record["result"]
    assert result["forecast_count"] == 20
    assert result["forecast_start"] == "2023-07-21 00:00"
    assert result["peak"] == pytest.approx(344.16956, abs=1e-4)
    assert max(x["Q"] for x in result["series"][:20]) > 860
    assert result["peak_time"] >= result["forecast_start"]
    assert result["metrics"]["peak_sim"] == result["peak"]
    assert result["metrics"]["peak_obs"] == max(record["snapshot"]["input"]["obs"][20:])
    assert not service.alerts()
    table = list(csv.reader(io.StringIO(service.export(fid))))
    assert table[20][-1] == "校正期" and not table[20][-2]
    assert table[21][-1] == "预报期" and table[21][-2]
    assert req("GET","forecasts")[0]["peak"] == result["peak"]


def test_single_future_sample(env):
    service, req = env
    fid = req("POST","forecasts",{"dataset":"event2","correct_until":39},code=202)["id"]
    service.process_one()
    result = service.detail(fid)["result"]
    assert result["forecast_count"] == 1 and result["metrics"] is None
    assert result["peak"] == result["series"][-1]["Q"]
