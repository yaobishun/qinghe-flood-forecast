def test_flood_alert_and_publication_are_not_repeated(env):
    service, req = env
    fid = req("POST", "forecasts", {"dataset": "event2"}, code=202)["id"]
    service.process_one()
    original = service.alerts()
    assert len(original) == 1 and original[0]["kind"] == "超警"
    for _ in range(2):
        fid = req("POST", f"forecasts/{fid}/replay", code=202)["id"]
        service.process_one()
        d = service.detail(fid)
        assert d["purpose"] == "replay"
        assert d["result"]["replay_max_diff"] == 0
        req("POST", f"forecasts/{fid}/issue", {"comment":"已核对"}, "chief", code=409)
        assert service.alerts() == original


def test_retry_is_not_a_historical_replay(env, monkeypatch):
    service, req = env
    fid = req("POST","forecasts",{"dataset":"event2"},code=202)["id"]
    with monkeypatch.context() as m:
        def offline(*_):
            raise TimeoutError()
        m.setattr(service.client,"run",offline)
        service.process_one()
    uid = req("POST",f"forecasts/{fid}/replay",code=202)["id"]
    service.process_one()
    assert service.detail(uid)["purpose"] == "retry"
    assert sum(a["kind"]=="超警" for a in service.alerts())==1
    req("POST",f"forecasts/{uid}/issue",{"comment":"确认重试结果"},"chief")
