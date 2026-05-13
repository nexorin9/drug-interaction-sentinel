# 跨科室重复用药风险检测

分析住院/门诊处方流转日志，检测跨科室同患者在时间窗口内重复使用同类药品（ATC前5位匹配）的风险，输出风险处方清单供药师复核。

## 功能特性

- **数据导入**：支持CSV格式处方数据导入，自动处理中英文表头
- **ATC编码映射**：内置50+常见药品ATC编码映射，支持模糊匹配和自定义扩展
- **时间窗口聚合**：按患者ID聚合7天内所有处方，按ATC编码分组
- **重复用药检测**：检测ATC编码相同但涉及≥2个不同科室的处方组合
- **风险等级评估**：基于重叠天数、剂量叠加计算轻度/中度/重度风险
- **CLI工具**：丰富的命令行工具，支持导入、检测、查询、统计、导出
- **HTML可视化报告**：生成可搜索/排序的风险处方报告，含图表展示

## 技术栈

- Python 3
- SQLite（数据存储）
- Rich（CLI美化）
- Jinja2（HTML模板）
- Chart.js（图表）

## 安装

```bash
pip install -r requirements.txt
```

## 使用示例

```bash
# 1. 导入处方数据
python cli.py import data/sample_prescriptions.csv

# 2. 执行重复用药检测
python cli.py detect

# 3. 查看检测结果
python cli.py list

# 4. 导出HTML报告
python cli.py export

# 5. 查看统计摘要
python cli.py stats

# 6. 查询患者处方
python cli.py query patient P001
```

## 配置说明

配置文件 `config.py` 中可调整以下参数：

- `WINDOW_DAYS`：时间窗口天数（默认7天）
- `ATC_MATCH_LEN`：ATC匹配位数（默认5位）
- `DB_PATH`：数据库路径
- `RISK_OVERLAP_MILD`：轻度风险重叠天数阈值（默认>3天）
- `RISK_OVERLAP_MODERATE`：中度风险重叠天数阈值（默认>5天）
- `RISK_OVERLAP_SEVERE`：重度风险重叠天数阈值（默认>7天）
- `DEPARTMENT_COUNT_THRESHOLD`：涉及科室数阈值（默认≥2科室触发检测）

也可通过环境变量配置（详见 .env.example）

## 命令参考

| 命令 | 说明 |
|------|------|
| `python cli.py import <csv>` | 导入CSV处方数据 |
| `python cli.py detect` | 执行跨科室重复用药检测 |
| `python cli.py detect --dry-run` | 试运行（不保存结果） |
| `python cli.py list` | 查看检测结果 |
| `python cli.py list -l severe` | 只看重度风险 |
| `python cli.py stats` | 显示统计摘要 |
| `python cli.py export` | 导出HTML报告 |
| `python cli.py export-csv` | 导出CSV格式 |
| `python cli.py atc list` | 查看ATC映射表 |
| `python cli.py atc search <关键词>` | 搜索ATC映射 |
| `python cli.py atc add --drug-code X --drug-name Y --atc-code Z` | 添加ATC映射 |
| `python cli.py query patient <患者ID>` | 查询患者处方 |
| `python cli.py query drug <药品名>` | 查询药品使用记录 |
| `python cli.py query department <科室>` | 查询科室处方汇总 |

## 目录结构

```
drug-interaction-sentinel/
├── .gitignore
├── README.md
├── buymeacoffee.png
├── requirements.txt
├── config.py
├── db_models.py
├── data_importer.py
├── atc_mapper.py
├── aggregation_engine.py
├── detection_engine.py
├── analytics.py
├── timeline.py
├── report_generator.py
├── cli.py
├── data/
│   ├── prescriptions.db
│   └── sample_prescriptions.csv
├── templates/
│   └── report_template.html
└── tests/
```

## 项目背景

跨科室重复用药是医院药事管理中的重要风险点。当同一患者在不同科室就诊时，可能因信息不通而重复开药，导致用药风险增加。本工具通过分析处方流转日志，自动检测跨科室重复用药风险，帮助药师快速识别需要复核的高风险处方。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
