"""按一期固定参数重算四场洪水，供本地及课程 CI 模板调用。"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qinghe.data import load, rows
from qinghe.engine import simulate
from qinghe.metrics import evaluate

GOLDEN = ROOT / "tests" / "golden"
EVENTS = ("event1", "event2", "event3", "event4")
MAX_DC_DROP = 0.01


def main():
    params = json.loads((GOLDEN / "params.json").read_text(encoding="utf-8-sig"))
    fitted = [r for r in rows(GOLDEN / "scores.csv") if r["params"] == "fitted"]
    expected = {r["event"]: float(r["DC"]) for r in fitted}
    if len(fitted) != len(EVENTS) or set(expected) != set(EVENTS):
        raise ValueError("Expected one fitted baseline per historical event")
    failed = False
    for name in EVENTS:
        event = load(name)
        metrics = evaluate(event, simulate(event, params, detail=False))
        dc, rmse = metrics["DC"], metrics["RMSE"]
        ok = (all(math.isfinite(x) for x in (dc, rmse, expected[name]))
              and dc >= expected[name] - MAX_DC_DROP)
        print(f"{name}  DC={dc:.6f}  RMSE={rmse:.3f}  "
              f"delta_DC={dc-expected[name]:+.8f}  {'PASS' if ok else 'FAIL'}")
        failed |= not ok
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
