# 数据库设计

```mermaid
erDiagram
  datasets ||--o{ versions : supplies
  schemes ||--|{ versions : contains
  versions ||--o{ forecasts : selects
  datasets ||--o{ forecasts : snapshots
  forecasts ||--o| products : issues
  forecasts ||--o{ forecasts : replays
  datasets ||--o{ alerts : flags
```

|实体|持久化约束|
|---|---|
|datasets|原 CSV、初始状态、序列、质控问题和入库时间，按编号读取。修订产生新批次。|
|schemes、versions|方案有启用状态与当前版本，版本按方案编号和版本号唯一，历史参数只读。|
|forecasts|任务编号、原任务、用途 purpose（forecast、replay 或 retry）、提交人、时间、状态、输入快照、计算结果及错误。queued → running → done 或 failed。|
|products|以任务编号为主键，一场预报最多签发一次。|
|audits、alerts|操作时间、对象、操作人与详情。历史操作只追加。站内告警按业务键去重。回放不生成新的洪峰告警。|
|requests、sessions|写操作按用户和幂等键去重并比对请求内容。登录令牌仅保存摘要，设过期时间。|

升级时自动增加任务用途列。旧记录缺少回放与重试的明确区分，有来源的旧任务统一按回放保留。已签发的产品仍可查阅。系统还会对过去隔离的批次按新的实测规则复查一次，原始 CSV 和已保存的预报快照保持不变。
