# 设计决策与调用边界

```mermaid
flowchart LR
  UI[工作台 / API 客户端] --> HTTP[FastAPI 业务接口]
  HTTP --> B[应用服务 / 权限与流程]
  B --> DB[SQLite 存储适配器]
  B --> Client[模型 HTTP 客户端]
  Client --> Worker[独立计算服务]
  Worker --> Engine[新安江计算内核]
```

1. **接口先行**。业务与内部模型的路由在 contracts/routes.py 约定。先审阅 openapi.yaml 和 model-api.yaml。用 `python -m uvicorn contracts.mock:app` 启动独立模拟端。请求提供 Bearer 身份和 Idempotency-Key，提交异步任务后按返回编号查询。变更接口时用 `python -m contracts.mock` 生成新契约，一并评审差异。
2. **隔离计算**。业务服务持久化任务后返回 202，后台通过 HTTP 请求模型服务。模型只接受确定的计算输入，真实观测仅用于事后评价。部署时模型端口仅向内部网络提供。
3. **存储**。个人项目选用 SQLite 事务和 JSON 快照，单业务进程负责排班与任务恢复。高并发部署改为独立工作队列，将存储适配器替换为 PostgreSQL，时序与快照可分别迁移至时序库和对象存储，模型契约不变。
4. **可追溯性**。每次预报冻结输入、参数、模型版本和阈值。重放创建新任务，保留原记录。生产中的角色鉴权、消息投递和容灾能力需独立验证。
