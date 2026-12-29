"""计算固定参数下的结果、分段误差、敏感性与多解对比。"""
import json
from pathlib import Path
import numpy as np
from .data import (
    OUT, TRAIN, HOLDOUT, INITIAL, RANGES, THRESHOLDS, load, parameter_dir, rows, save,
)
from .metrics import evaluate
from .calibration import score
from .engine import simulate, CHECKS


def sensitivity(train, p):
    # 按给定参考区间的 5% 扰动，接近物理边界时截到允许端点。
    base = score(train, p)
    result = []
    for k,(lo,hi) in RANGES.items():
        step = (hi-lo)*.05
        if k == "SM":
            lo = max(e.state["S"] for e in train)
        if k in ("KE","X"):
            hi = min(hi,train[0].dt/(2*p["X" if k=="KE" else "KE"]))
        a,b = max(lo,p[k]-step), min(hi,p[k]+step)
        left = score(train,{**p,k:a})
        right = score(train,{**p,k:b})
        result.append(dict(parameter=k,minus=a,base=p[k],plus=b,dc_minus=left,dc_plus=right,
                           delta_minus=base-left,delta_plus=base-right,
                           max_change=max(abs(base-left),abs(base-right))))
    return sorted(result,key=lambda r:-r["max_change"])


def compare(train, candidates):
    records = []
    for row in rows(candidates):
        alt = {k:float(row[k]) for k in INITIAL}
        values = [simulate(e,alt,False) for e in train]
        dcs = [evaluate(e,q)["DC"] for e,q in zip(train,values)]
        records.append(dict(run=row["run"],mean_DC=float(np.mean(dcs)),WM=sum(alt[k] for k in
                           ("WUM","WLM","WDM")),EX=alt["EX"],KI=alt["KI"],KE=alt["KE"],
                           peak2=max(values[1]),DC1=dcs[0],DC2=dcs[1],DC3=dcs[2]))
    save(OUT/"equifinality.csv",records)


def diagnose():
    source = parameter_dir()
    candidates = source / "candidates.csv"
    if not candidates.is_file():
        raise FileNotFoundError(f"找不到与 {source / 'params.json'} 配套的 {candidates}，请恢复文件或重新率定。")
    p = json.loads((source / "params.json").read_text(encoding="utf-8-sig"))
    train = [load(n) for n in TRAIN]
    save(OUT/"sensitivity.csv", sensitivity(train,p))
    compare(train, candidates)
    scores, balances, bundle = [],[],[]
    for e in train+[load(HOLDOUT)]:
        old = simulate(e,INITIAL,False)
        detail = simulate(e,p)
        q = [r["Q"] for r in detail]
        for label,seq in (("initial",old),("fitted",q)):
            scores.append(dict(event=e.name,params=label,**evaluate(e,seq)))
        for i,r in enumerate(detail):
            r.update(obs=e.obs[i],initial=old[i],error=r["Q"]-e.obs[i])
        save(OUT/(e.name+".csv"),detail)
        balances.append(dict(event=e.name,max_rain_diff=e.max_diff,
            **{k:sum(r[k] for r in detail) for k in ("P","E","R","dW","dS","dH","dHc","Q_mm")},
            **{k:max(abs(r[k]) for r in detail) for k in CHECKS}))
        print(f'{e.name}  DC={scores[-1]["DC"]:.6f}  RMSE={scores[-1]["RMSE"]:.3f} m³/s'
              f'  最大总残差={balances[-1]["err_total"]:.2e} mm')
        bundle.append(dict(name=e.name,score=scores[-1],baseline=scores[-2],series=[
            {k:r[k] for k in ("time","P","EM","obs","initial","Q","error","Q_in")} for r in detail]))
    save(OUT/"scores.csv",scores)
    save(OUT/"balance.csv",balances)
    errors = np.array([r["error"] for r in detail])
    periods = []
    for a,b in [(1,8),(9,11),(12,15),(16,24),(25,40)]:
        v = errors[a-1:b]
        periods.append(dict(start=a,end=b,bias=v.mean(),RMSE=np.sqrt(np.mean(v**2)),
                            SSE_pct=100*(v@v)/(errors@errors)))
    save(OUT/"error_periods.csv", periods)
    html = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    (OUT/"青河洪水过程.html").write_text(html.replace("__DATA__",json.dumps(bundle))
                                      .replace("__THRESHOLDS__",json.dumps(THRESHOLDS)),encoding="utf-8")
    return bundle
