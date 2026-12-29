import json
from dataclasses import replace

import pytest

from qinghe.data import CONFIGS, HOLDOUT, INITIAL, TRAIN, load
from qinghe.engine import CHECKS, TOL, simulate
from qinghe.hydrology import evaporate, infiltrate, runoff, split_sources
from qinghe.metrics import evaluate
from qinghe.routing import channel, coefficients, reservoir


def test_no_water():
    e = load("event1")
    zero = (0.,)*40
    dry = replace(e,rain=zero,em=zero,state=dict.fromkeys(e.state,0.))
    assert all(r[k]==0 for r in simulate(dry,INITIAL) for k in ("E","R","Q","S","W"))


@pytest.mark.parametrize("soil,expected", [
    ((6,0,0),4.5), ((1,30,0),1+3.5*30/70), ((1,2,0),1.7),
    ((1,.1,3),1.7), ((1,.1,.05),1.15)])
def test_layer_demand(soil,expected):
    e,end = evaporate(0,5,soil,{**INITIAL,"K":.9})
    assert e==pytest.approx(expected)
    assert sum(end)+e==pytest.approx(sum(soil))


def test_initial_redistribution():
    assert infiltrate((20,1.8,0),0,INITIAL)==pytest.approx((15,6.8,0))


def test_capacity():
    p = {**INITIAL,"B":.3,"WUM":20,"WLM":60,"WDM":20}
    net = 16
    a = 130*(1-.2**(1/1.3))
    expected = net-20+100*(1-(net+a)/130)**1.3
    assert runoff(net,80,p)==pytest.approx((expected,expected/net))
    assert runoff(16,100,p)==pytest.approx((16,1))
    assert runoff(0,100,p)==(0,0)


def test_storage_overflow():
    rs,ri,rg,s=split_sources(100,.7,25,INITIAL)
    assert sum((rs,ri,rg,s))==pytest.approx(125)
    assert s == INITIAL["SM"]


def test_storm():
    e = replace(load("event2"),rain=(1000.,)*40)
    output = simulate(e,INITIAL)
    assert all(0<=r["W"]<=110 and 0<=r["S"]<=35 and r["Q"]>=0 for r in output)


def test_pulse():
    q,h = reservoir(1,0,.7,100)
    assert q==pytest.approx(30)
    assert h==pytest.approx(.7)
    total = q
    for _ in range(100):
        prev=q
        q,_=reservoir(0,q,.7,100)
        assert q==pytest.approx(.7*prev)
        total+=q
    assert total/100==pytest.approx(1,abs=1e-12)


def test_river():
    weights=coefficients(9,.25,6)
    assert sum(weights)==pytest.approx(1)
    assert channel(60,60,60,weights,9,.25,6,100)==pytest.approx((60,0))
    with pytest.raises(ValueError):
        coefficients(18,.4,6)


@pytest.mark.parametrize("name",(*TRAIN,HOLDOUT))
def test_historical_balance_and_accuracy(name):
    e=load(name)
    p = json.loads((CONFIGS / "params.json").read_text(encoding="utf-8"))
    detail=simulate(e,p)
    assert max(abs(r[k]) for r in detail for k in CHECKS)<TOL
    storage=sum(r[k] for r in detail for k in ("dW","dS","dH","dHc"))
    assert sum(e.rain)-sum(r["E"]+r["Q_mm"] for r in detail)==pytest.approx(storage,abs=TOL)
    q=[r["Q"] for r in detail]
    scores=evaluate(e,q)
    assert scores["DC"] >= (.85 if name==HOLDOUT else .98)
    assert simulate(replace(e,obs=None),p,False)==q


def test_split_run_resume():
    e=load("event3")
    first=simulate(replace(e,rain=e.rain[:15],em=e.em[:15],time=e.time[:15]),INITIAL)
    saved={k:first[-1][k] for k in (*e.state,"Q")}
    last=simulate(replace(e,rain=e.rain[15:],em=e.em[15:],time=e.time[15:],state=saved),INITIAL)
    assert [r["Q"] for r in first+last]==pytest.approx(simulate(e,INITIAL,False))


def test_constant_observation():
    with pytest.raises(ValueError):
        evaluate(replace(load("event1"),obs=(1.,)*40),[1.]*40)
