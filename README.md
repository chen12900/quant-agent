# 🐂 全栈A股量化智能体

基于 Claude Code 的全栈A股量化交易智能体，覆盖 **市场分析 → 策略研究 → 因子挖掘 → 回测验证 → 仓位管理** 全流程。

> ⚠️ **免责声明**：本项目仅供量化研究学习使用，所有分析不构成投资建议。投资有风险，入市需谨慎。

---

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

依赖包：`akshare`（A股数据）、`pandas`、`numpy`、`scipy`、`tabulate`、`matplotlib`

### 2. 在 Claude Code 中调用智能体

直接输入：
```
/quant 帮我分析今天A股市场全景
```

或者：
```
/quant 对000001（平安银行）做技术分析和信号判断
```

### 3. 直接使用 Python 脚本

```bash
# 获取大盘指数
python scripts/market_data.py index

# 获取市场宽度
python scripts/market_data.py breadth

# 个股技术分析
python scripts/technical.py indicators 000001 2024-01-01 2024-12-31

# 均线策略回测
python scripts/portfolio.py backtest 000001 2020-01-01 2024-12-31 --ma_fast 5 --ma_slow 20
```

---

## 项目结构

```
quant-agent/
├── README.md                          # 本文件
├── requirements.txt                   # Python 依赖
├── prompts/
│   └── 量化智能体_提示词模板.md        # 10大场景的提示词模板（也可手动使用）
├── scripts/
│   ├── __init__.py
│   ├── market_data.py                 # 行情数据：指数/个股/行业/成分股
│   ├── fund_flow.py                   # 资金流向：北向/融资融券/主力资金
│   ├── technical.py                   # 技术分析：指标/因子/信号
│   └── portfolio.py                   # 组合管理：回测/绩效/仓位
└── .claude/
    └── agents/
        └── quant.md                   # Claude Code 智能体定义
```

---

## 数据脚本速查

### market_data.py

| 命令 | 说明 |
|------|------|
| `index` | 主要指数实时快照（上证/深证/创业板/科创50/沪深300/中证500） |
| `quote <code>` | 个股实时行情（含市盈率/市净率/总市值等） |
| `breadth` | 全市场涨跌统计（涨跌家数/涨跌停/涨跌比） |
| `industry` | 申万行业板块涨跌排名 |
| `components <idx>` | 指数成分股列表 |
| `daily <code> <start> <end>` | 个股历史日线OHLCV（前复权） |
| `index_daily <idx> <start> <end>` | 指数历史日线 |
| `top [sort] [n]` | 按成交额/涨幅/换手率排序前N |

### fund_flow.py

| 命令 | 说明 |
|------|------|
| `north` | 北向资金今日快照 |
| `north <start> <end>` | 北向资金历史流向 |
| `margin` | 融资融券余额概况 |
| `stock_flow <code>` | 个股主力资金流向 |
| `market_flow` | 全市场资金流向 |

### technical.py

| 命令 | 说明 |
|------|------|
| `indicators <code> <start> <end>` | 全套技术指标（MA/MACD/RSI/KDJ/BOLL/ATR） |
| `signal <code> <start> <end>` | 综合交易信号（强烈看多→强烈看空） |
| `factor <name> <code> <start> <end>` | 单因子计算 |
| `list_factors` | 查看可用因子列表 |

可用因子：`momentum`, `reversal`, `volatility`, `turnover`, `rsi`, `bb`, `volume_price`

### portfolio.py

| 命令 | 说明 |
|------|------|
| `backtest <code> <start> <end>` | MA金叉死叉策略回测 |
| `metrics <code> <start> <end>` | 买入持有绩效指标 |
| `position <entry> <stop>` | 仓位计算器 |

---

## 典型使用场景

### 场景1：每日盘后复盘

```
/quant 帮我做今天的A股复盘：
1. 大盘指数表现
2. 市场宽度和情绪
3. 行业轮动情况
4. 北向资金和融资余额
5. 给出明天的关注方向
```

### 场景2：个股深度分析

```
/quant 全面分析000858（五粮液）：
- 拉取近一年日线数据做技术分析
- 查看资金流向
- 判断当前处于什么趋势阶段
- 给出关键支撑/压力位
```

### 场景3：策略回测

```
/quant 对沪深300成分股做一个20日均线策略回测，
回测区间2020-2024，帮我评估策略是否有效
```

### 场景4：因子研究

```
/quant 帮我设计一个A股动量因子：
1. 计算不同周期的动量因子（5日/10日/20日/60日）
2. 分析哪个周期IC最高
3. 给出因子优化建议
```

---

## 数据源说明

本系统使用 [AKShare](https://github.com/akfamily/akshare) 作为数据源：
- ✅ 免费开源，无需 API Key
- ✅ 覆盖A股全品种（股票/指数/ETF/可转债）
- ✅ 支持北向资金、融资融券、行业板块
- ⚠️ 实时数据有15-30分钟延迟
- ⚠️ 请求频率有限制，高频操作可能被限制

如需实时数据或高频回测，建议使用商业数据源（Tushare Pro、Wind、JoinQuant等）。

---

## 常见问题

**Q: AKShare 安装失败？**
```bash
pip install akshare --upgrade -i https://pypi.org/simple/
```

**Q: 数据获取报错？**
可能是网络问题或AKShare API变更，稍后重试或升级：
```bash
pip install akshare --upgrade
```

**Q: 如何接入实盘交易？**
本系统仅提供研究分析功能，实盘交易需要对接券商API（如华泰XT、中泰XTP等），不在本项目范围内。

**Q: 回测结果可靠吗？**
本回测仅供初步验证，未考虑涨跌停限制、停牌、流动性冲击等因素。实盘前请使用专业回测平台（VNPY、Backtrader等）充分验证。

---

## 版本

v1.0 - 2026-07

## 许可

仅供个人学习研究使用。
