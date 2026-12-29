"""从项目目录运行 python main.py --help。"""
import argparse
import json
from pathlib import Path
from qinghe.data import OUT, THRESHOLDS, parameter_dir, read_event, save
from qinghe.engine import simulate


def main():
    parser = argparse.ArgumentParser(description="青河流域洪水预报系统 · 课程实践")
    parser.add_argument("action", choices=["all","fit","review","forecast"],default="review",nargs="?")
    parser.add_argument("--input",type=Path,help="包含时间、雨量、蒸发的 CSV")
    parser.add_argument("--state",type=Path,help="初始状态 JSON")
    parser.add_argument("--params",type=Path,default=parameter_dir()/"params.json",help="预报参数 JSON")
    parser.add_argument("--out",type=Path,default=OUT/"forecast.csv",help="预报输出 CSV")
    args = parser.parse_args()
    if args.action == "forecast":
        if not args.input or not args.state:
            parser.error("forecast 需要 --input 与 --state")
        event = read_event(args.input,json.loads(args.state.read_text(encoding="utf-8-sig")))
        series = simulate(event,json.loads(args.params.read_text(encoding="utf-8-sig")))
        peak = max(series,key=lambda r:r["Q"])
        save(args.out,series)
        level = ["未达警戒","达到警戒","达到保证"][sum(peak["Q"]>=v for v in THRESHOLDS)]
        print(f'教学情景  洪峰 {peak["Q"]:.2f} m³/s  {peak["time"]}  {level}  {args.out}')
        return
    if args.action in ("all","fit"):
        from qinghe.calibration import fit
        fit()
    if args.action in ("all","review"):
        from qinghe.analysis import diagnose
        from qinghe.plots import draw
        draw(diagnose())


if __name__=="__main__":
    main()
