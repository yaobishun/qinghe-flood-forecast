"""仅加载 event1~3。以三场等权的 1-DC 为损失，保存多起点搜索结果。"""
import json
import numpy as np
from scipy.optimize import least_squares
from .data import TRAIN, RANGES, INITIAL, OUT, load, save
from .engine import simulate
from .metrics import evaluate


def score(events, p):
    return float(np.mean([evaluate(e,simulate(e,p,False))["DC"] for e in events]))


def fit(output_dir=OUT):
    events = [load(n) for n in TRAIN]
    keys = list(INITIAL)
    low, high = (np.array(x) for x in zip(*(RANGES[k] for k in keys)))
    # S0 已知，不把已有自由水裁掉。X 的动态上界使河道权重非负。
    low[keys.index("SM")] = max(e.state["S"] for e in events)
    def decode(z):
        p = dict(zip(keys,map(float,low+(high-low)*z)))
        p["X"] = float(z[keys.index("X")]*min(RANGES["X"][1], events[0].dt/(2*p["KE"])))
        return p

    obs = [np.array(e.obs) for e in events]
    norm = [np.linalg.norm(y-y.mean()) for y in obs]
    log, candidates = [],[]
    rng = np.random.default_rng(2023)
    start = (np.array(list(INITIAL.values()))-low)/(high-low)
    for run, z0 in enumerate([start,np.full(len(keys),.5),*rng.uniform(.1,.9,(3,len(keys)))],1):
        best, calls = -np.inf, 0
        def residual(z):
            nonlocal best,calls
            p = decode(z)
            values = np.concatenate([(simulate(e,p,False)-y)/scale
                                     for e,y,scale in zip(events,obs,norm)])
            dc = 1-float(values@values)/len(events)
            calls += 1
            if dc > best + 1e-10:
                log.append(dict(run=run,call=calls,mean_DC=dc))
                best = dc
            return values
        sol = least_squares(residual,z0,bounds=(0,1),max_nfev=100,
                            ftol=1e-9,xtol=1e-9,gtol=1e-9)
        p = decode(sol.x)
        candidates.append(dict(run=run,mean_DC=score(events,p),calls=calls,status=sol.status,**p))
        print(f'起点 {run}  平均 DC {candidates[-1]["mean_DC"]:.8f}  调用 {calls}',flush=True)
    winner = max(candidates,key=lambda c:c["mean_DC"])
    params = {k:winner[k] for k in keys}
    save(output_dir/"candidates.csv", candidates)
    save(output_dir/"trace.csv", log)
    (output_dir/"params.json").write_text(json.dumps(params,indent=2),encoding="utf-8")
    return params
