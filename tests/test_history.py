from datetime import date


def test_page_beyond_first_hundred_with_stable_anchor(env):
    s, req = env
    ids = [
        req(
            "POST", "forecasts", {"dataset": "event1" if i == 0 else "event2"}, code=202
        )["id"]
        for i in range(113)
    ]
    assert len(req("GET", "forecasts")) == 100
    route = "forecasts/page?page_size=10"
    first = req("GET", route)
    assert first["total"] == 113
    req("POST", "forecasts", {}, code=202)
    seen = []
    for n in range(1, 13):
        data = req("GET", route + f"&page={n}&anchor={first['anchor']}")
        seen.extend(x["id"] for x in data["items"])
    assert seen == ids[::-1]
    assert req("GET", route + "&q=" + ids[0])["items"][0]["id"] == ids[0]
    assert req("GET", route + "&q=event1")["total"] == 1
    assert req("GET", route + "&q=not-found")["total"] == 0
    assert req("GET", route + "&page=999")["page"] == 12
    req("GET", route + "&page=0", code=422)
    req("GET", route + "&start=2026-06-01&end=2026-05-01", code=422)
    d = date.fromisoformat(s.detail(ids[0])["created"][:10])
    assert req("GET", route + f"&start={d}&end={d}&q={ids[0]}")["total"] == 1


def test_end_date_includes_last_second_with_timezone(env):
    service, req = env
    for when in ["2026-10-03T23:59:59+08:00", "2026-10-04T00:00:00+08:00"]:
        fid = req("POST", "forecasts", {}, code=202)["id"]
        with service.store.open(True) as db:
            db.execute("UPDATE forecasts SET created=? WHERE id=?", (when, fid))
    data = req("GET", "forecasts/page?start=2026-10-03&end=2026-10-03")
    assert data["total"] == 1
    assert data["items"][0]["created"] == "2026-10-03T23:59:59+08:00"


def test_signoff_filter_and_count_exclude_replays(env):
    service, req = env
    fid = req("POST", "forecasts", {}, code=202)["id"]
    service.process_one()
    req("POST", "forecasts/" + fid + "/replay", code=202)
    service.process_one()
    assert req("GET", "forecasts/page?review=true")["total"] == 1
    assert req("GET", "forecasts/page?status=replay")["total"] == 1
    assert req("GET", "monitor")["pending"] == 1
    req("POST", "forecasts/" + fid + "/issue", {"comment": "通过"}, "chief")
    assert req("GET", "forecasts/page?status=issued")["total"] == 1
    assert req("GET", "forecasts/page?status=pending")["total"] == 0
    assert req("GET", "monitor")["pending"] == 0
