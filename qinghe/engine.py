"""有状态的正向模拟，内核不读文件，也不使用实测流量。"""
from math import isfinite
from .hydrology import evaporate, infiltrate, runoff, split_sources
from .routing import reservoir, coefficients, channel

TOL = 1e-8
CHECKS = ("err_soil","err_free","err_slope","err_river","err_total")


def simulate(event, p, detail=True):
    init = event.state
    if len(event.rain) != len(event.em) or len(event.rain) != len(event.time) or not event.time:
        raise ValueError("雨量、蒸发与时间长度不一致或为空")
    if not all(isfinite(x) and x >= 0 for x in (*init.values(), *p.values(), *event.rain, *event.em)):
        raise ValueError("存在负数或非有限输入")
    if (not 0 <= p["IM"] < 1 or not 0 <= p["X"] <= .5 or p["KI"]+p["KG"]>1
            or not all(p[k]<1 for k in ("CS","CI","CG"))
            or min(p[k] for k in ("WUM","WLM","WDM","SM","KE")) <= 0
            or init["S"]>p["SM"] or min(event.area,event.dt)<=0):
        raise ValueError("参数或初始蓄水越界")
    u = event.area/(3.6*event.dt)
    soil = infiltrate(tuple(init[k] for k in ("WU","WL","WD")),0.,p)
    s = init["S"]
    qs,qi,qg = (init[k] for k in ("QS","QI","QG"))
    prev_in = qs+qi+qg
    prev_out = init.get("Q",prev_in)
    coeff = coefficients(p["KE"],p["X"],event.dt)
    im = p["IM"]
    perv = 1-im
    result = []
    for i,(rain,em) in enumerate(zip(event.rain,event.em)):
        w0,s0 = sum(soil),s
        evap,soil = evaporate(rain,em,soil,p)
        net = max(0.,rain-evap)
        rp,fr = runoff(net,w0,p)
        soil = infiltrate(soil,net-rp,p)
        rs,ri,rg,s = split_sources(rp,fr,s,p)
        rim = im*net
        rs,ri,rg = perv*rs+rim,perv*ri,perv*rg
        qs,hs = reservoir(rs,qs,p["CS"],u)
        qi,hi = reservoir(ri,qi,p["CI"],u)
        qg,hg = reservoir(rg,qg,p["CG"],u)
        inflow = qs+qi+qg
        q,dhc = channel(inflow,prev_in,prev_out,coeff,p["KE"],p["X"],event.dt,u)
        prev_in, prev_out = inflow, q
        e = perv*evap+im*min(rain,p["K"]*em)
        r = perv*rp+rim
        dw,ds = perv*(sum(soil)-w0),perv*(s-s0)
        dh = hs+hi+hg
        errors = (rain-e-r-dw, r-rs-ri-rg-ds, rs+ri+rg-inflow/u-dh,
                  (inflow-q)/u-dhc, rain-e-dw-ds-dh-dhc-q/u)
        if not all(isfinite(v) and abs(v)<TOL for v in errors) or min(q,rs,ri,rg,s,*soil) < -TOL:
            raise ArithmeticError(f"{event.name} 时段 {i+1} 收支异常 {errors}")
        if detail:
            result.append(dict(time=event.time[i].strftime("%Y-%m-%d %H:%M"), P=rain, EM=em, E=e,
                R=r,RIM=rim,FR=fr,WU=soil[0],WL=soil[1],WD=soil[2],W=sum(soil),S=s,
                RS=rs,RI=ri,RG=rg,QS=qs,QI=qi,QG=qg,Q_in=inflow,Q=q,
                dW=dw,dS=ds,dH=dh,dHc=dhc,Q_mm=q/u,**dict(zip(CHECKS,errors))))
        else:
            result.append(q)
    return result
