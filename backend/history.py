"""Paged forecast queries. All filters are applied before LIMIT and OFFSET."""

from fastapi import HTTPException

SUMMARY = """SELECT f.id,dataset,scheme,version,source,purpose,actor,created,status,error,duration,
    json_extract(snapshot,'$.name') AS name,json_extract(snapshot,'$.scheme.name') AS scheme_name,
    json_extract(result,'$.peak') AS peak,json_extract(result,'$.metrics.DC') AS dc,
    json_extract(result,'$.metrics.RMSE') AS rmse, p.fid IS NOT NULL AS issued"""
JOIN = " FROM forecasts f LEFT JOIN products p ON f.id=p.fid "
REVIEW = "f.status='done' AND f.purpose!='replay'"
PENDING = REVIEW + " AND p.fid IS NULL"


def pending_count(db):
    return db.execute("SELECT COUNT(*)" + JOIN + "WHERE " + PENDING).fetchone()[0]


def history_page(
    store,
    page,
    size,
    q="",
    status="all",
    review=False,
    start=None,
    end=None,
    dataset=None,
    anchor=None,
):
    if start and end and start > end:
        raise HTTPException(422, "开始日期应不晚于结束日期")
    with store.open() as db:
        db.execute("BEGIN")
        # Pin the newest row on page one so later inserts cannot shift subsequent pages.
        if anchor is None:
            anchor = db.execute(
                "SELECT COALESCE(MAX(rowid),0) FROM forecasts"
            ).fetchone()[0]
        conditions = ["f.rowid<=?"]
        args = [anchor]
        if review:
            conditions.append(REVIEW)
        if status == "pending":
            conditions.append(PENDING)
        elif status == "issued":
            conditions.append("p.fid IS NOT NULL")
        elif status == "replay":
            conditions.append("f.purpose='replay'")
        elif status != "all":
            conditions.append("f.status=?")
            args.append(status)
        if dataset:
            conditions.append("f.dataset=?")
            args.append(dataset)
        if start:
            conditions.append("f.created>=?")
            args.append(start.isoformat())
        if end:
            conditions.append("substr(f.created,1,10)<=?")
            args.append(end.isoformat())
        if q.strip():
            conditions.append("""instr(lower(f.id || ' ' || f.dataset || ' ' ||
                json_extract(f.snapshot,'$.name') || ' ' || json_extract(f.snapshot,'$.scheme.name')),
                lower(?))>0""")
            args.append(q.strip())
        scope = JOIN + "WHERE " + " AND ".join(conditions)
        total = db.execute("SELECT COUNT(*)" + scope, args).fetchone()[0]
        page = min(page, max(1, (total + size - 1) // size))
        items = db.execute(
            SUMMARY + scope + " ORDER BY f.rowid DESC LIMIT ? OFFSET ?",
            [*args, size, (page - 1) * size],
        )
        return {
            "items": [dict(row) for row in items],
            "total": total,
            "page": page,
            "page_size": size,
            "anchor": anchor,
        }
