# Qinghe Flood Forecasting System

青河流域洪水预报系统。当前版本可运行新安江模型，按 6 小时时段模拟洪水、回放四场历史过程，并用独立检验场评估预报误差。数据来自课程虚拟流域，仅供教学。

## 快速运行

在项目根目录打开 PowerShell，使用 Python 3.13。已有依赖可跳过第一条命令。

```powershell
py -3.13 -m pip install -r requirements.txt
py -3.13 main.py forecast --input data/rain_example.csv --state data/state_example.json
py -3.13 main.py review
```

第一条预报命令读取雨量、蒸发和期初状态，把结果写入 `results/forecast.csv`。示例洪峰为 270.36 m³/s，出现在 2023 年 6 月 25 日 06 时。

历史回放命令会生成 `results/青河洪水过程.html`、指标表和配图。Windows 下可双击 `查看结果.cmd`，页面缺失时脚本会先生成一次。修改参数后请重新运行 `review` 刷新页面。其他系统可在相应虚拟环境中用 `python` 替换 `py -3.13`，绘图需要可用的中文字体。

## 参数与结果

首次运行使用 `configs/params.json` 和同目录下的 `candidates.csv`。需要重新率定时可运行 `py -3.13 main.py fit`，或用 `py -3.13 main.py all` 连续执行率定和回放。

重新率定会将新的参数、候选解和搜索记录写入 `results/`。此后预报和回放优先读取这套参数。手动预报可通过 `--params configs/params.json` 指定原始版本。要完全恢复默认配置，先备份并移走本地 `results/` 目录。自定义率定结果请另行保存，该目录已加入 Git 忽略列表。

## 验证

```powershell
py -3.13 -m pytest tests -q
py -3.13 tests/regression.py
```

Windows 下也可以运行 `.\scripts\check.ps1` 一次执行以上两项检查。前三场用于率定，第四场独立检验。回归检查只读取 `tests/golden/` 中冻结的参数和评分，任何一场的 DC 比对应基准下降超过 0.01 就会失败。GitHub Actions 配置位于 `.github/workflows/ci.yml`。

## 目录

| 位置 | 用途 |
| --- | --- |
| `main.py`、`qinghe/` | 命令行入口、模型计算、率定、评估和离线回放 |
| `configs/` | 默认参数、候选解、参数范围和教学警戒阈值 |
| `data/` | 流域信息、历史场次、情景数据和预报示例 |
| `tests/` | 单元测试、回归检查和固定基准 |
| `docs/` | [模型输入输出说明](docs/model.md)和[二期开发清单](docs/PREPARATION.md) |
| `results/` | 按需生成的本地结果，首次运行会自动创建 |

二期计划把模型接入独立 HTTP 服务，接入数据质控、方案管理、签发和回放。当前运行命令使用本地模型，不需要数据库或在线服务。
