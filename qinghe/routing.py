"""流量一律为 m³/s。蓄水及平衡残差折回 mm。"""


def reservoir(in_mm, previous, c, u):
    q = c*previous+(1-c)*in_mm*u
    # 线性递推与时段末库容 H=C/(1-C)·Q/U 配对。
    change = (q-previous)*c/((1-c)*u)
    return q, change


def coefficients(ke, x, dt):
    den = ke*(1-x)+dt/2
    weights = ((dt/2-ke*x)/den,(dt/2+ke*x)/den,(ke*(1-x)-dt/2)/den)
    if min(weights) < -1e-12 or abs(sum(weights)-1) > 1e-12:
        raise ValueError("河道演算系数不满足非负及归一约束")
    return weights


def channel(inflow, prev_in, prev_out, weights, ke, x, dt, u):
    c0,c1,c2 = weights
    out = c0*inflow+c1*prev_in+c2*prev_out
    # 马斯京根用梯形积分。加半时段端点修正，使储量与上游矩形积分配套。
    delta = ke/dt*(x*(inflow-prev_in)+(1-x)*(out-prev_out))
    delta += .5*((inflow-out)-(prev_in-prev_out))
    return out, delta/u
