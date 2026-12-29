import pytest

from qinghe.data import DATA, HOLDOUT, TRAIN, load, read_event, rows


def test_input_independence():
    assert HOLDOUT not in TRAIN
    assert max(load(n).max_diff for n in TRAIN)<.051


@pytest.mark.parametrize("key,x",[
    ("时间","2023-06-22 00:00"),("时间",""),("蒸发皿EM(mm)","-999"),
    ("面雨量P(mm)","nan"),("P_青岭(mm)",""),("实测流量Q(m3/s)","-2.5"),
    ("P_石林(mm)","2.0")])
def test_bad_input(monkeypatch,key,x):
    data=rows(DATA/"events"/"event1.csv")
    data[1][key]=x
    monkeypatch.setattr("qinghe.data.rows",lambda path:data)
    with pytest.raises(ValueError,match="第3行"):
        read_event("bad.csv",{},historical=True)


def test_unobserved():
    e=read_event(DATA/"rain_example.csv",{})
    assert e.obs is None
    assert e.rain==load("event1").rain


def test_parameter_source(tmp_path, monkeypatch):
    from qinghe import data

    output = tmp_path / "results"
    monkeypatch.setattr(data, "OUT", output)
    assert data.parameter_dir() == data.CONFIGS
    output.mkdir()
    (output / "forecast.csv").touch()
    assert data.parameter_dir() == data.CONFIGS
    (output / "params.json").write_text("{}", encoding="utf-8")
    assert data.parameter_dir() == output
