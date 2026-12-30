"""Inspect every input row. Never repair observations or sort records silently."""

import csv
import io
import json
from datetime import datetime, timedelta
from math import isfinite

from qinghe.data import CONFIGS, DT, WEIGHTS

SETTINGS = json.loads((CONFIGS / "system.json").read_text(encoding="utf-8"))
P, EM, Q = "面雨量P(mm)", "蒸发皿EM(mm)", "实测流量Q(m3/s)"


def inspect(raw, state):
    issues = []

    def flag(line, column, reason):
        if len(issues) < 200:
            issues.append({"line": line, "field": column, "reason": reason})

    fields = {"WU", "WL", "WD", "S", "QS", "QI", "QG"}
    if (
        not fields <= set(state)
        or set(state) - fields - {"Q"}
        or any(not isfinite(v) or v < 0 for v in state.values())
    ):
        flag(0, "state", "初始状态不完整、存在多余字段或负值")
    table = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")), strict=True)
    result = {"time": [], "rain": [], "em": [], "obs": None, "stations": {}}
    try:
        cols = table.fieldnames or []
        if len(set(cols)) != len(cols):
            flag(1, "表头", "重复列")
        stations = set(cols) & set(WEIGHTS)
        required = {"时间", EM} | (set(WEIGHTS) if stations else {P})
        if required - set(cols):
            flag(1, "表头", "缺少 " + ", ".join(sorted(required - set(cols))))
            return result, issues
        if Q in cols:
            result["obs"] = []
        result["stations"] = {k: [] for k in stations}
        last = None
        missing_q = []
        for line, row in enumerate(table, 2):
            if line > 5001:
                flag(line, "csv", "一次最多 5000 个时段")
                break
            if None in row:
                flag(line, "csv", "字段数过多")
            stamp = (row.get("时间") or "").strip()
            try:
                instant = datetime.strptime(stamp, "%Y-%m-%d %H:%M")
                if last and instant - last != timedelta(hours=DT):
                    flag(
                        line,
                        "时间",
                        "乱序或时间重复" if instant <= last else "时段间隔异常",
                    )
                last = instant
                stamp = instant.strftime("%Y-%m-%d %H:%M")
            except ValueError:
                flag(line, "时间", "缺测或时间格式错误")
            values = {}
            for key in sorted((stations | {P, EM, Q}) & set(cols)):
                raw_value = (row.get(key) or "").strip()
                # Only a blank suffix of Q denotes future, unobserved time steps.
                if key == Q and not raw_value:
                    missing_q.append(line)
                    continue
                try:
                    v = float(raw_value)
                except ValueError:
                    flag(line, key, "非数字" if raw_value else "缺测空值")
                    continue
                if v == -999 or not isfinite(v):
                    flag(line, key, "缺测标记")
                elif v < 0:
                    flag(line, key, "负值")
                else:
                    values[key] = v
            weighted = None
            if stations and stations <= values.keys():
                weighted = sum(w * values[k] for k, w in WEIGHTS.items())
                if (
                    P in values
                    and abs(values[P] - weighted) > SETTINGS["rain_tolerance_mm"]
                ):
                    flag(line, P, "六站加权与面雨量不符")
            result["time"].append(stamp)
            result["rain"].append(values.get(P, weighted))
            result["em"].append(values.get(EM))
            for k in stations:
                result["stations"][k].append(values.get(k))
            if Q in cols:
                result["obs"].append(values.get(Q))
    except csv.Error:
        flag(table.line_num, "csv", "CSV 格式错误")
    if result["obs"] is not None:
        last_observed = max((i for i, v in enumerate(result["obs"], 2) if v is not None), default=0)
        if not last_observed:
            result["obs"] = None
        else:
            for i in missing_q:
                if i < last_observed:
                    flag(i, Q, "实测序列中间缺测")
    if not result["time"]:
        flag(1, "csv", "没有时段记录")
    return result, issues
