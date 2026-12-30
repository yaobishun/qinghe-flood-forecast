"""HTTP contracts shared by the working server and the fixture server."""

from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import Response
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr

PREFIX = "/api/v1"
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)]
Name = Annotated[str, Field(min_length=1, max_length=80)]
Status = Literal["queued", "running", "done", "failed"]


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Login(Input):
    username: Name
    password: SecretStr


class Dataset(Input):
    name: Name
    csv: str = Field(min_length=1, max_length=2_000_000)
    state: dict[str, float]


class Scheme(Input):
    name: Name
    params: dict[str, float]
    model: Name
    dataset: Name
    interval_minutes: int = Field(0, ge=0, le=10080)
    note: str = Field("", max_length=300)


class Forecast(Input):
    ensemble: bool = False
    correct_until: int = Field(
        0, ge=0, le=4999, description="用前 N 个时段的实测修正下一时段初态"
    )
    scheme: int | None = Field(None, ge=1, description="指定方案时须一并提交页面显示的版本号")
    version: int | None = Field(None, ge=1, description="预期方案版本，已切换则返回 409")
    require_active: bool = Field(False, description="起报时确认所选方案仍是默认方案")
    dataset: str | None = None


class HistoryPage(BaseModel):
    items: list[dict]
    page: int
    page_size: int
    total: int
    anchor: int


class Review(Input):
    comment: str = Field(min_length=1, max_length=300)


class Receipt(BaseModel):
    id: str
    status: Status


class Job(Receipt):
    result: dict | None = None
    error: str | None = None


class Scenario(Input):
    correct_until: int = Field(0, ge=0, le=4999)
    gain: float | None = Field(None, ge=0, le=1)
    time: list[str] = Field(min_length=1, max_length=5000)
    rain: list[float]
    em: list[float]
    obs: list[float | None] | None = Field(None, description="与时间等长，仅末尾未来时段可连续为 null")
    state: dict[str, float]
    params: dict[str, float]
    model: Name
    dt: float = Field(gt=0)
    area: float = Field(gt=0)


class Evaluation(Input):
    obs: list[float]
    sim: list[float]
    time: list[str]
    dt: float = Field(gt=0)


def server(name):
    return FastAPI(
        title="青河流域 · " + name,
        version="1.0.0",
        responses={
            409: {"description": "状态冲突或重复键对应不同内容"},
            403: {"description": "角色无权执行此操作"},
        },
    )


def business(ops, lifespan=None):
    app = server("预报业务")
    if lifespan:
        app.router.lifespan_context = lifespan

    def identity(auth=Depends(HTTPBearer(auto_error=False))):
        if not auth:
            raise HTTPException(401, "请先登录")
        return ops.identify(auth.credentials)

    User = Annotated[dict, Depends(identity)]

    @app.get("/health")
    def health() -> dict:
        return ops.health()

    @app.post(PREFIX + "/login")
    def login(data: Login) -> dict:
        return ops.login(data)

    @app.post(PREFIX + "/logout")
    def logout(user: User) -> dict:
        return ops.logout(user)

    @app.get(PREFIX + "/overview")
    def overview(user: User) -> dict:
        return ops.overview()

    @app.get(PREFIX + "/datasets")
    def datasets(user: User) -> list[dict]:
        return ops.datasets()

    @app.post(PREFIX + "/datasets")
    def upload(data: Dataset, user: User, key: Key) -> dict:
        """UTF-8 CSV 正文和期初状态。异常数据保存质控清单并隔离。"""
        return ops.upload(user, key, data)

    @app.get(PREFIX + "/datasets/{dataset}")
    def dataset(dataset: str, user: User) -> dict:
        return ops.dataset(dataset)

    @app.get(PREFIX + "/series/{station}")
    def series(
        station: str, dataset: str, user: User, start: str = "", end: str = ""
    ) -> list[dict]:
        return ops.series(station, dataset, start, end)

    @app.get(PREFIX + "/schemes")
    def schemes(user: User) -> list[dict]:
        return ops.schemes()

    @app.post(PREFIX + "/schemes")
    def create_scheme(data: Scheme, user: User, key: Key) -> dict:
        return ops.write_scheme(user, key, data, None)

    @app.post(PREFIX + "/schemes/{sid}/versions")
    def revise_scheme(sid: int, data: Scheme, user: User, key: Key) -> dict:
        return ops.write_scheme(user, key, data, sid)

    @app.post(PREFIX + "/schemes/{sid}/activate/{version}")
    def activate(sid: int, version: int, user: User, key: Key) -> dict:
        """启用指定的历史或新版本。"""
        return ops.activate(user, key, sid, version)

    @app.delete(PREFIX + "/schemes/{sid}")
    def archive(sid: int, user: User, key: Key) -> dict:
        return ops.archive(user, key, sid)

    @app.get(PREFIX + "/forecasts")
    def forecasts(user: User, limit: int = Query(100, ge=1, le=500)) -> list[dict]:
        return ops.forecasts(limit)

    @app.post(PREFIX + "/forecasts", status_code=202)
    def forecast(data: Forecast, user: User, key: Key) -> Receipt:
        """返回任务编号，轮询 GET /forecasts/{fid} 获取计算结果。"""
        return ops.submit(user, key, data)

    @app.get(PREFIX + "/forecasts/page")
    def history(
        user: User,
        page: int = Query(1, ge=1),
        page_size: int = Query(10, ge=1, le=100),
        q: str = Query("", max_length=100),
        status: Literal["all","pending","issued","failed","queued","running","done","replay"]="all",
        review: bool=False,
        start: date | None=None,
        end: date | None=None,
        dataset: str | None=None,
        anchor: int | None=Query(None, ge=0, le=9223372036854775807),
    ) -> HistoryPage:
        """过滤后分页。连续翻页传入首页的 anchor，避免新增记录挤动已读页面。"""
        return ops.history(page,page_size,q,status,review,start,end,dataset,anchor)

    @app.get(PREFIX + "/forecasts/{fid}")
    def inspect_forecast(fid: str, user: User) -> dict:
        return ops.detail(fid)

    @app.post(PREFIX + "/forecasts/{fid}/replay", status_code=202)
    def replay(fid: str, user: User, key: Key) -> Receipt:
        return ops.replay(user, key, fid)

    @app.post(PREFIX + "/forecasts/{fid}/issue")
    def issue(fid: str, data: Review, user: User, key: Key) -> dict:
        return ops.issue(user, key, fid, data.comment)

    @app.get(PREFIX + "/forecasts/{fid}/product")
    def product(fid: str, user: User) -> dict:
        return ops.product(fid)

    @app.get(
        PREFIX + "/forecasts/{fid}/errors.csv",
        response_class=Response,
        responses={200: {"content": {"text/csv": {}}}},
    )
    def export_errors(fid: str, user: User):
        return Response(
            ops.export(fid),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="errors.csv"'},
        )

    @app.get(
        PREFIX + "/forecasts/{fid}/chart.svg",
        response_class=Response,
        responses={200: {"content": {"image/svg+xml": {}}}},
    )
    def hydrograph(fid: str, user: User):
        """下载预报与实测叠加过程线。"""
        return Response(ops.chart(fid), media_type="image/svg+xml")

    @app.get(PREFIX + "/audits")
    def audits(
        user: User,
        actor: str = "",
        start: str = "",
        end: str = "",
        limit: int = Query(200, ge=1, le=1000),
    ) -> list[dict]:
        return ops.audits(actor, start, end, limit)

    @app.get(PREFIX + "/alerts")
    def alerts(user: User) -> list[dict]:
        return ops.alerts()

    @app.post(PREFIX + "/patrol")
    def patrol(user: User, key: Key) -> dict:
        return ops.patrol(user, key)

    @app.get(PREFIX + "/monitor")
    def monitor(user: User) -> dict:
        return ops.monitor()

    return app


def model(ops):
    app = server("模型计算")

    @app.get("/health")
    def health() -> dict:
        return ops.health()

    @app.get(PREFIX + "/version")
    def version() -> dict:
        return ops.health()

    @app.post(PREFIX + "/simulate", status_code=202)
    def simulate(data: Scenario, key: Key) -> Receipt:
        return ops.enqueue("simulate", data, key)

    @app.post(PREFIX + "/evaluate", status_code=202)
    def evaluate(data: Evaluation, key: Key) -> Receipt:
        return ops.enqueue("evaluate", data, key)

    @app.post(PREFIX + "/calibrate", status_code=202)
    def calibrate(key: Key) -> Receipt:
        return ops.enqueue("calibrate", None, key)

    @app.get(PREFIX + "/jobs/{job_id}")
    def job(job_id: str) -> Job:
        return ops.job(job_id)

    return app
