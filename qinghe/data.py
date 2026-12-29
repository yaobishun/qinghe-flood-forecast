"""只在数据层接触随课 CSV，输入时间为时段标签，流量列可省略。"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import csv
from pathlib import Path
from math import isfinite
import re

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CONFIGS = ROOT / "configs"
OUT = ROOT / "results"
TRAIN = ("event1", "event2", "event3")
HOLDOUT = "event4"


def parameter_dir():
    """优先使用本地率定结果，未率定时使用项目自带参数。"""
    return OUT if (OUT / "params.json").is_file() else CONFIGS


def rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, records):
    records = list(records)
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)


basin = {r["项目"]: r["取值"] for r in rows(DATA / "basin_info.csv")}
AREA = float(basin["流域面积 F"])
DT = float(basin["数据时段长 Δt"])
WEIGHTS = {f"P_{s}(mm)": float(w) for s,w in re.findall(r"([一-龥]+)([0-9.]+)", basin["泰森权重"])}
if len(WEIGHTS) != int(basin["雨量站数量"]) or abs(sum(WEIGHTS.values())-1) > 1e-10:
    raise ValueError("雨量站数量或权重有误")
PARAM_ROWS = rows(CONFIGS / "params_initial.csv")
INITIAL = {r["参数"]: float(r["参数值"]) for r in PARAM_ROWS}
RANGES = {r["参数"]: tuple(map(float,r["参考范围"].split("~"))) for r in PARAM_ROWS}
INDEX = {r["场次编号"]: r for r in rows(DATA / "events_index.csv")}
THRESHOLDS = [float(r["相应流量(m³/s)"]) for r in rows(CONFIGS / "防汛特征值.csv")]


@dataclass(frozen=True)
class Event:
    name: str
    time: tuple
    rain: tuple
    em: tuple
    obs: tuple | None
    state: dict
    max_diff: float
    area: float = AREA
    dt: float = DT


def number(value, line, name):
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"第{line}行 {name} 缺失或非数字") from None
    if not isfinite(x) or x < 0:
        raise ValueError(f"第{line}行 {name} 负值或缺测 {value}")
    return x


def read_event(path, state, name="forecast", historical=False):
    data = rows(path)
    if not data:
        raise ValueError("空数据")
    cols = set(data[0])
    p, em, q = "面雨量P(mm)", "蒸发皿EM(mm)", "实测流量Q(m3/s)"
    required = {"时间", em}
    if historical:
        required |= {p, q} | WEIGHTS.keys()
    if not required <= cols:
        raise ValueError(f"缺少列 {required-cols}")
    stations = set(WEIGHTS) & cols
    if (stations and stations != set(WEIGHTS)) or (not stations and p not in cols):
        raise ValueError("请提供面雨量或完整六站序列")
    time, rain, evap, obs, differences = [], [], [], [], []
    for i, r in enumerate(data, 2):
        try:
            t = datetime.strptime(r["时间"], "%Y-%m-%d %H:%M")
        except (ValueError,TypeError):
            raise ValueError(f"第{i}行 时间格式错误") from None
        if time and t-time[-1] != timedelta(hours=DT):
            raise ValueError(f"第{i}行 时间乱序或间隔异常")
        time.append(t)
        if stations:
            weighted = sum(number(r[k], i, k)*w for k,w in WEIGHTS.items())
            if p in cols:
                delta = abs(number(r[p], i, p)-weighted)
                if delta > 0.051:
                    raise ValueError(f"第{i}行 面雨量与六站加权值不符")
                differences.append(delta)
        rain.append(number(r[p], i, p) if p in cols else weighted)
        evap.append(number(r[em], i, em))
        if q in cols:
            obs.append(number(r[q], i, q))
    return Event(name, tuple(time), tuple(rain), tuple(evap), tuple(obs) or None,
                 state, max(differences,default=0.0))


def load(name):
    r = INDEX[name]
    state = {k: number(r[f"初始{k}({'m³/s' if k.startswith('Q') else 'mm'})"],name,k)
             for k in ("WU","WL","WD","S","QS","QI","QG")}
    e = read_event(DATA / "events" / (name+".csv"), state, name, True)
    if (len(e.time) != int(r["时段数"]) or e.time[0] != datetime.fromisoformat(r["起始时间"])
            or e.time[-1] != datetime.fromisoformat(r["结束时间"])):
        raise ValueError(f"{name} 时段与索引不一致")
    return e
