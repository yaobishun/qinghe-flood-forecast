# Qinghe Flood Forecasting System · 青河流域洪水预报系统

[![CI](https://github.com/yaobishun/qinghe-flood-forecast/actions/workflows/ci.yml/badge.svg)](https://github.com/yaobishun/qinghe-flood-forecast/actions)

在青河虚拟流域上，用新安江模型完成数据入库、降雨径流模拟、值班复核、产品签发与历史回放。所有数据均为教学样例，不可用于实际防汛决策。

![第二场集合预报、实测过程与分位区间](docs/images/forecast.png)

[登录页预览](docs/images/login.png) · [手机查看预报](docs/images/mobile-forecast.png)

## 运行

安装 Docker 和 Compose 后，在仓库根目录执行以下命令。

```sh
docker compose up --build -d --wait
```

打开 [预报工作台](http://127.0.0.1:8765) 或 [业务 API](http://127.0.0.1:8765/docs)。首次启动会下载镜像、前端和 Python 依赖。默认仅在本机开放 8765 端口。演示环境使用公开口令 `qinghe-demo`，切勿直接开放到公网。

| 角色 | 演示账号 | 操作 |
|---|---|---|
| 预报员 | forecaster | 导入或订正数据、制作预报、回放和导出 |
| 值班长 | chief | 复核并签发预报产品、查看误差与操作记录 |
| 管理员 | admin | 管理方案、选择参数版本、设置定时起报、归档与回滚 |

## 建议体验顺序

1. 用预报员登录。默认显示第二场的输入预览，点击“开始预报”。查看预报与实测叠加图、峰值、DC 和 RMSE，下载逐时段误差表。
2. 点击“快照回放”，系统从保存的降雨、蒸发、初始状态、参数与模型版本重新计算，生成新编号和最大流量差。差值为 0 表示两次计算的流量序列一致，预报精度仍要看与实测的比较。回放保留独立记录，不重复发出超警消息，不进入签发流程。
3. 在“水文数据”导入内置示例。将一个雨量值改为 -999，确认该批次被隔离，值班消息提示异常。订正后重新入库，正常数据可用于起报。
4. 切换到值班长，进入“复核签发”查看记录，填写复核意见，签发并下载 JSON 产品。未签发时访问产品接口会被拒绝。
5. 用管理员新建方案。设置起报间隔和变更说明，保存时校验四场回归。启用已保存版本，查看定时任务。启用旧版本即可回滚，间隔为 0 时关闭定时起报。

## 扩展功能

- **集合预报**。第二场提供 15 组降雨缩放和时移情景。并行计算各成员的洪峰、超阈数量和逐时段 P05、P50、P95。阴影表示情景分位范围，不能解释为实测洪水有 90% 的概率落在区间内。
- **滚动校正**。选择已获得实测的前 N 个时段。每一步先生成预报，再按配置增益更新下一步河道出口初态。每次校正记录原值、实测值和更新值。洪峰、峰现时间、超警判别和精度只统计预报期。第二场校正前 20 个时段后，预报期从 2023-07-21 00:00 开始，洪峰为 344.17 m³/s。
- **部分实测**。保留每行的时间、雨量、蒸发量，将未来时段的实测流量连续留空。系统从第一行空白流量开始预报。历史中间断测、负数和 -999 仍会被隔离。所有实测流量都为空时可模拟全场。
- **方案核对**。起报时检查页面上的方案和版本。如默认方案被替换或所选版本被改动，工作台保留原水文批次并展示变更，核对后可手动再次起报。
- **值班通知**。质控异常、超警、服务故障和签发写入站内消息。工作台每 10 秒轮询，在“值班日志”可授权页面开启期间的浏览器桌面通知。
- **交互工作台**。可缩放过程线、比较同批次预报、下载图表和误差表。用顶部的“舒展 / 紧凑”切换布局，浏览器记住这项偏好。在“预报记录”按编号、场次、方案、状态和起报日期筛选，支持跳页和每页 10、20、50、100 条。

## 架构与文档

| 目录 | 说明 |
|---|---|
| frontend | Vue 3、TypeScript、ECharts 构建的工作台 |
| backend | FastAPI 业务接口、SQLite 事务、持久化任务、权限、巡检和审计 |
| model-service | 内部 HTTP 计算服务，提供模拟、评价、独立率定任务 |
| qinghe | 新安江模型计算内核和一期命令行入口 |
| data、configs | 学习样例、观测场次、默认参数与阈值 |
| contracts、tests | 公开契约、模拟端、回归基准、接口与流程测试 |

参阅[需求规格](docs/requirements.md)、[架构与决策](docs/architecture.md)、[数据模型](docs/database.md)、[业务契约](docs/openapi.yaml)、[模型契约](docs/model-api.yaml)、[字段说明](docs/model.md)、[运维与备份](docs/operations.md)和[测试记录](docs/testing.md)。

## 本地开发与验证

在 Python 3.13 和 Node.js 24 环境下执行以下命令。前端编译产物由业务服务直接托管，开发时也可使用 `npm --prefix frontend run dev`。

```sh
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python scripts/serve.py
```

完成前端构建后可在仓库根目录执行下列检查。`--test` 和 `--browser` 均会启动独立服务和临时数据库。后者包含前者，还会用 Chrome 验证网页操作。

```sh
python -m pytest tests -q
python tests/regression.py
python scripts/serve.py --test
python scripts/serve.py --browser
```

GitHub Actions 检查静态错误、单元测试、契约一致性、回归、容器构建、真实 HTTP 业务流程与浏览器操作。直接运行 `python scripts/smoke.py` 或 `npm --prefix frontend run smoke` 会写入正在运行的实例，可能新增预报、导入样本、签发产品并切换方案。仅在独立测试环境中使用。

## 兼容一期

```sh
python main.py forecast --input data/rain_example.csv --state data/state_example.json
python main.py review
```

Windows 可双击 `查看结果.cmd` 查看离线回放。命令行初始使用 configs 中的默认参数，执行 fit 后优先采用 results 中的本地率定结果。业务系统的生效方案独立管理。前三场用于率定，第四场保留为独立检验场，禁止用检验场调参。
