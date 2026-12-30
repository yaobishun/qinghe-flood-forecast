# 本地运行与运维

本项目使用虚拟数据，仅供课堂演示。默认在本机回环地址开放业务端口，内部模型只在 Compose 网络监听。预报服务采用单进程调度，不要对同一数据库运行多个调度进程。

## 启动

在仓库根目录执行 `docker compose up --build -d --wait`，随后访问 http://127.0.0.1:8765/docs 。`docker compose ps` 查看两个服务的健康状态。端口冲突可在未提交的 .env 中设置 QH_PORT。模型端点定义见 [model-api.yaml](model-api.yaml)，业务端点见 [openapi.yaml](openapi.yaml)。

可在本地 Python 3.13 环境执行 `python -m pip install -r requirements.txt`，再用 `python scripts/serve.py` 在 8101 和 8765 启动两个服务。执行 `python scripts/serve.py --test` 可用临时数据库和两个独立端口验证全流程。前端构建后执行 `python scripts/serve.py --browser` 可同时检查页面和接口，使用本机 Chrome 和临时数据库。

## 角色与试用

演示账号 forecaster（预报员）、chief（值班长）和 admin（管理员）共用公开的课堂口令 `qinghe-demo`。仅用于本地演示。为每个角色单独设置 QH_FORECASTER_PASSWORD、QH_CHIEF_PASSWORD、QH_ADMIN_PASSWORD，同时设置 QH_DEMO=0 可关闭默认口令。环境变量变更后重建业务容器。此原型没有面向公网的身份管理或高可用保障。

通过 POST /api/v1/login 换取令牌。除登录和健康检查外，业务请求带 Authorization: Bearer 令牌。变更数据或提交任务时附 Idempotency-Key，网络重试复用原值，新操作使用新值。重复键携带不同内容会被拒绝。更新数据以新批次导入，修正方案以新版本存储。签发后在站内值班消息栏查看通知。

## 起报和查阅记录

- 指定方案时，POST `/api/v1/forecasts` 同时传 `scheme` 和 `version`。跟随默认方案的页面还传 `require_active=true`。版本失配或方案已归档返回 409，刷新配置并核对后用新请求起报。两个字段都省略时使用当前生效方案。
- GET `/api/v1/forecasts/page?page=1&page_size=10` 返回 items、total、page、page_size 和 anchor。继续翻页携带相同的 anchor 和过滤条件，避免新起报插到前面造成错位。点“获取最新”回到首页。支持 q、status、start、end、dataset 和 review。日期为北京时间，含起止当天。原列表接口仍默认返回最近 100 条。
- 成功任务的快照回放可用于比对，禁止再次签发或发送超警消息。失败的正式任务可按快照重试，仍接受预警与签发检查。旧版滚动结果保留原统计，需重新起报后才可签发新产品。

## 运行与故障演练

- 业务数据库位于命名卷 qinghe-db。停止服务可用 `docker compose stop`，再用 `docker compose start`。不要移除含历史记录的卷。
- 备份时先执行 `docker compose exec web python -c "import sqlite3; sqlite3.connect('runtime/qinghe.db').backup(sqlite3.connect('/tmp/qinghe-backup.db'))"`，再用 `docker compose cp web:/tmp/qinghe-backup.db ./runtime-backup.db` 导出。恢复前停写，保留原卷，使用新卷从备份创建数据库文件，确保运行用户 UID 10001 有读写权限。单独保留所用版本的源码和镜像。
- `docker compose logs --tail=80 web model` 用于检查请求失败。模拟中断时只停止本项目 model 服务，提交一场新预报，确认历史可查、任务失败可见。恢复服务后按快照重试，失败记录仍然保留。
- 监控接口 /api/v1/monitor 显示最新巡检、计算服务状态和近 30 个有任务的自然日统计。默认每分钟巡检。业务时间使用北京时间，CSV 使用本地时段标签。
- 修改 configs 中的默认参数和阈值后重建镜像。已有方案不会被覆盖。新方案或新版本必须通过四场回归，切换时可指定旧版本。调度间隔为分钟，0 表示关闭。当前仅运行已注册的 XAJ 版本，切换模型实现需先部署相应的模型镜像及版本配置。若缺少对应模型，旧任务回放应保留失败记录并恢复原版本后重试。
