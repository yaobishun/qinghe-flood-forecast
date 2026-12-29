import pytest
from fastapi import HTTPException

from backend.catalog import SYSTEM, Catalog, valid_data
from backend.storage import Store
from contracts.routes import Dataset
from qinghe.data import DATA, load


def test_import(tmp_path):
    c = Catalog()
    c.store = Store(tmp_path / "test.db")
    c.seed()
    assert len(c.datasets()) == 5 and not any(x["issues"] for x in c.datasets())
    raw = (DATA / "events/event1.csv").read_text(encoding="utf-8-sig")
    lines = raw.splitlines()
    cells = lines[2].split(",")
    cells[:4] = [lines[1].split(",")[0], "", "-999", "-1"]
    lines[2] = ",".join(cells)
    data = Dataset(csv="\n".join(lines), state=load("event1").state, name="质控")
    user = dict(username="forecaster", role="forecaster")
    result = c.upload(user, "key", data)
    assert result == c.upload(user, "key", data)
    assert {i["reason"] for i in result["issues"]} == {
        "乱序或时间重复",
        "缺测空值",
        "缺测标记",
        "负值",
        "时段间隔异常",
    }
    assert c.patrol(SYSTEM, "scan") == {"checked": 6, "bad": 1}
    assert len(c.alerts()) == 1
    with c.store.open() as db, pytest.raises(HTTPException):
        valid_data(db, result["id"])
    assert len(c.series("青岭", "event1", "", "")) == 40
