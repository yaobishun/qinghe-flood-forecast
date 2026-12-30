import csv
import io
import pytest


def upload(r, n, gap=None, bad=None):
    d = r("GET","datasets/event2")
    lines = d["raw"].splitlines()
    for i in range(1,len(lines)):
        cells = lines[i].split(",")
        if i > n or i == gap:
            cells[-1] = ""
        if i == 31 and bad is not None:
            cells[bad[0]] = bad[1]
        lines[i] = ",".join(cells)
    return r("POST","datasets",{"name":"部分实测", "state":d["state"],"csv":"\n".join(lines)})


def test_missing_future_q_is_not_zero_or_gap(env):
    s,r = env
    data = upload(r,20)
    assert data["issues"] == []
    assert r("GET","datasets")[0]["observed"] == 20
    base = {"dataset":data["id"]}
    r("POST","forecasts",{**base,"correct_until":21},code=422)
    for n in (0, 20):
        uid = r("POST","forecasts",{**base,"correct_until":n},code=202)["id"]
        assert s.process_one()
        res = s.detail(uid)["result"]
        assert res["forecast_count"] == 20 and res["observed_count"] == 20
        assert res["metrics"] is None
        assert bool(res["observed_metrics"]) == (n==0)
        assert res["peak"] == max(v["Q"] for v in res["series"][20:])
        assert res["peak"] < 500 and s.alerts()==[]
        out = list(csv.reader(io.StringIO(s.export(uid))))
        assert out[21][3:7] == [""]*4 and out[20][3]
        assert "预报开始" in s.chart(uid)
    assert r("POST","patrol",{})["bad"] == 0


@pytest.mark.parametrize("gap,bad",[(8,None),(1,None),(None,(1,"-999")),(None,(-2,"")),(None,(-1,"-999"))])
def test_interior_gap_bad_quantity_or_missing_forcing_remains_isolated(env,gap,bad):
    _,r=env
    item=upload(r,20,gap,bad)
    assert item["issues"]
    r("POST","forecasts",{"dataset":item["id"]},code=422)
