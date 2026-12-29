# 二期功能与验收索引

课程第 4 讲的五项功能按下表检查。业务接口均以 `/api/v1` 为前缀。要复现实验，请参阅[测试记录](testing.md)。

| 要求 | 页面与接口 | 主要实现 | 验证重点 |
|---|---|---|---|
| M1 入库与质量控制，UC5 | 水文数据、值班消息，datasets、series、patrol | backend/quality.py、catalog.py | 保留原始数据、标记问题行、隔离异常、定时巡检 |
| M2 预报流水线，UC1 | 预报工作台，forecasts、内部 simulate 与 jobs | backend/service.py、client.py、model-service/app.py | 异步任务、幂等去重、模型超时、自动起报 |
| M3 结果与复盘，UC3 | 预报记录，chart.svg、errors.csv | backend/chart.py、frontend/src/Hydrograph.vue | 模拟与实测叠加、同批次比较、预报误差导出 |
| M4 方案版本，UC4 | 方案管理，schemes、versions、activate | backend/schemes.py | 参数范围、四场回归、历史版切换、停用归档 |
| M5 预报留痕 | 任务详情、值班日志，replay、audits | backend/schema.sql、storage.py、service.py | 输入快照、参数、模型、修正和操作人，原快照复算 |
| UC2 复核签发 | 复核签发，issue、product | backend/service.py | 值班长复核、未签发禁止获取产品、站内通知 |
| O1 滚动校正 | 工作台选择滚动校正 | model-service/app.py | 先输出预测，再更新下一步初态 |
| O2 超警通知 | 消息栏、值班日志 | backend/extensions.py | 读取教学阈值、站内消息、页面开启时桌面通知 |
| O3 集合预报 | 第二场选择集合预报 | backend/extensions.py | 15 组情景、逐时段分位区间、超阈数量 |
| O4 Web 工作台 | 登录后可用的六个页面 | frontend/src | 三角色操作、下载和小屏布局 |

为便于个人在一台电脑上运行，后端使用 Python 标准库 SQLite 事务和定时任务循环。数据库保留任务状态、原始 CSV 和 JSON 快照，避免移动目录后丢失引用。重启后重新排队未结束的任务。架构限制见[设计决策](architecture.md)和[运维说明](operations.md)。
