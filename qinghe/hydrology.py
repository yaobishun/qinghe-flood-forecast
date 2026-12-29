"""张力水和自由水按透水区水深计算，主循环负责折算流域平均水深。"""


def evaporate(rain, em, soil, p):
    """依次由当期降雨、上层、下层和深层供水。"""
    u, l, d = soil
    demand = p["K"]*em
    eu = min(demand, rain+u)
    left = demand-eu
    if l >= p["C"]*p["WLM"]:
        el = min(l, left*l/p["WLM"])
        ed = 0.
    else:
        el = min(l, p["C"]*left)
        ed = min(d, max(0., p["C"]*left-el))
    return eu+el+ed, (u-max(0.,eu-rain), l-el, d-ed)


def infiltrate(soil, water, p):
    """从上至下补水，初始单层超过容量时将多出的水向下转移。"""
    u, l, d = soil
    a = min(u+water,p["WUM"])
    b = min(l+(u+water-a),p["WLM"])
    c = d+(l+(u+water-a)-b)
    if c > p["WDM"]+1e-8:
        raise ValueError("土壤总蓄水超过 WM")
    return a,b,min(c,p["WDM"])


def capacity_curve(net, water, capacity, exponent):
    """按蓄水容量分布计算出流，复用于张力水、自由水。"""
    if net <= 0:
        return 0.
    upper = capacity*(1+exponent)
    vacancy = max(0., capacity-water)
    a = upper*(1-(vacancy/capacity)**(1/(1+exponent)))
    rest = max(0., 1-(net+a)/upper)
    return min(net,max(0.,net-vacancy+capacity*rest**(1+exponent)))


def runoff(net, water, p):
    wm = p["WUM"]+p["WLM"]+p["WDM"]
    r = capacity_curve(net,water,wm,p["B"])
    return r, r/net if net > 0 else 0.


def split_sources(r, fr, s, p):
    """学生版 v2 的自由水库。可出流水量不足时按比例缩减两路慢流。"""
    available = fr*capacity_curve(r,s,p["SM"],p["EX"])
    slow = (p["KI"]+p["KG"])*s*fr
    ratio = min(1., available/slow) if slow > 0 else 0.
    ri, rg = (p[k]*s*fr*ratio for k in ("KI","KG"))
    storage = s+r-available
    overflow = max(0.,storage-p["SM"])
    rs = max(0.,available-ri-rg)+overflow
    return rs,ri,rg,min(storage,p["SM"])
