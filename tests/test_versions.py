def test_version_pin_prevents_silent_changes_and_survives_retry(env):
    service, req = env
    original = req("GET", "schemes")[0]
    body = {"scheme":original["id"], "version":original["selected"], "dataset":"event2"}
    task = req("POST","forecasts",body,key="prior",code=202)
    config = original["versions"][0]["config"]
    config["params"]["K"] += .001
    req("POST","schemes/1/versions",config,"admin")
    req("POST","schemes/1/activate/2",role="admin")
    assert req("POST","forecasts",body,key="prior",code=202) == task
    conflict=req("POST","forecasts",body,code=409)
    assert "v2" in conflict["detail"]
    assert len(req("GET","forecasts")) == 1
    req("POST","forecasts",{"scheme":1},code=422)
    req("POST","forecasts",{"version":2},code=422)
    new = req("POST","forecasts",{**body,"version":2},code=202)
    assert service.detail(task["id"])["version"] == 1
    assert service.detail(new["id"])["version"] == 2
    assert service.detail(task["id"])["snapshot_hash"] != service.detail(new["id"])["snapshot_hash"]


def test_changed_default_or_archived_scheme_needs_confirmation(env):
    _, req = env
    body = {"scheme":1,"version":1,"require_active":True}
    conf = req("GET","schemes")[0]["versions"][0]["config"]
    req("POST","schemes",conf,"admin")
    req("POST","schemes/2/activate/1",role="admin")
    req("POST","forecasts",body,code=409)
    req("DELETE","schemes/1",role="admin")
    req("POST","forecasts",body,code=409)
    assert req("GET","forecasts")==[]
