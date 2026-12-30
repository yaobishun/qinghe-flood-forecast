# 模型输入输出说明

## 输入

预报以 `data/rain_example.csv` 和 `data/state_example.json` 为样例。CSV 使用 UTF-8 编码，时间格式为 `YYYY-MM-DD HH:MM`，相邻时段固定相差 6 小时。蒸发皿蒸发量和雨量以毫米为单位。可以输入面雨量，也可以输入完整的六站雨量。两者同时提供时，程序按 `data/basin_info.csv` 中的泰森权重核对。一期常规模拟使用实测流量评价结果。二期工作台还可选择前 N 个有实测的时段进行滚动校正，校正只影响后续的模拟。

二期 CSV 的实测列为 `实测流量Q(m3/s)`。未来的流量可从某个时段开始连续留空，保留行尾分隔符，时间、降雨、蒸发仍须完整。部分实测时以首个空白时段为预报起点，全场有实测的滚动试验从第 N+1 个时段起算。预报期缺少实测时，精度指标为空，历史未校正段的评价单列。误差表末列区分各时段。

初始状态中的 WU、WL、WD 分别为上、中、下层土壤蓄水量，S 为自由水蓄量，单位均为 mm。QS、QI、QG 为三路初始流量，单位为 m³/s。续算时可带上上一时段出口流量 Q，缺省时取三路之和。

## 参数选择

| 文件 | 用途 |
| --- | --- |
| `configs/params_initial.csv` | 参数含义、初值和率定范围 |
| `configs/params.json` | 一期率定所得的默认参数 |
| `configs/candidates.csv` | 同次率定的五组候选解，用于异参同效分析 |
| `configs/防汛特征值.csv` | 虚拟流域的教学阈值 |
| `tests/golden/` | 冻结的参数、精度与水量平衡基准，独立于日常率定 |

率定只使用 event1 至 event3，按三场平均 DC 选择参数。event4 仅用于独立检验。若使用本地率定结果，请将 `results/params.json` 与同次运行生成的 `results/candidates.csv` 一起保留。

## 输出

| 文件（位于 `results/`） | 内容 |
| --- | --- |
| `forecast.csv` | 指定降雨、蒸发和期初状态下的逐时段预报 |
| `event1.csv` 至 `event4.csv` | 逐时段的水量、流量、实测值与误差 |
| `scores.csv` | DC、RMSE、MAE、均差、洪峰、峰时和洪量，洪量以万 m³ 计 |
| `balance.csv` | 各场水量收支和五项最大绝对残差 |
| `error_periods.csv` | 第四场分段误差，时段从 1 开始编号 |
| `sensitivity.csv`、`equifinality.csv` | 参数敏感性和多组解的比较 |
| `figures/`、`青河洪水过程.html` | 单场及对比图、离线交互页面 |
| `params.json`、`candidates.csv`、`trace.csv` | 执行率定后生成的参数、各起点终值与优化记录 |

逐时段表中 P、EM、E、R、RS、RI、RG 是雨量、蒸发和产流分量，单位为 mm。RIM 已计入 R 和 RS。QS、QI、QG 分别表示地表、壤中和地下径流汇流后的流量，Q_in 和 Q 为河道入口与出口流量，单位为 m³/s。error 等于模拟值减实测值。

dW、dS、dH、dHc 依次为折算到全流域的土壤、自由水、坡面线性水库和修正河槽储量增量，Q_mm 为出口流量折算的径流深。err_soil、err_free、err_slope、err_river、err_total 为五项水量残差，绝对值限值为 1e-8 mm。
