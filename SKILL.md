---
name: bugradar
description: Monitor Zentao bugs in real-time, alert new assignments, auto-remind overdue bugs, notify resolutions via Telegram.
metadata: {"openclaw":{"emoji":"🐛","requires":{"bins":["python3","curl"]}}}
---

# BugRadar — 禅道 Bug 实时预警

> 新 Bug 立刻通知，超时自动催办

监控禅道 Bug 状态变化 → 新 Bug 指派通知 → 超时未处理催办 → 已解决通知 → 全部发到 Telegram 群。

## Agent 调用方式

### 安装

```bash
# 1. 编辑配置
cat {baseDir}/scripts/config.json

# 2. 测试 Telegram
python3 {baseDir}/scripts/monitor.py --test-telegram

# 3. 跑一次测试
python3 {baseDir}/scripts/monitor.py --once

# 4. 安装为系统服务
bash {baseDir}/scripts/install.sh
```

### 日常管理

```bash
bash {baseDir}/scripts/ctl.sh status    # 状态
bash {baseDir}/scripts/ctl.sh logs      # 日志
bash {baseDir}/scripts/ctl.sh restart   # 重启
python3 {baseDir}/scripts/monitor.py --summary   # 当前 Bug 统计
python3 {baseDir}/scripts/monitor.py --rescan    # 刷新产品缓存
```

### 触发关键词
- "Bug 预警" / "BugRadar"
- "禅道监控"
- "Bug 催办"

## 通知类型

### 🆕 新 Bug 通知
组员被指派新 Bug 时立刻通知，按严重程度标注：
- 🔴 致命  🟠 严重  🟡 一般  ⚪ 轻微

### ⏰ 超时催办
Bug 超过设定时间（默认 24 小时）未处理，自动催办。每个 Bug 只催一次，不会重复骚扰。

### ✅ 已解决通知
组员处理完 Bug 后通知群（Bug 从活跃列表消失时触发）。

## 配置说明

| 字段 | 说明 |
|------|------|
| `zentao.*` | 禅道连接信息 |
| `telegram.*` | Telegram Bot 配置 |
| `members[]` | 组员姓名和禅道工号 |
| `product_prefixes[]` | 产品名前缀过滤（留空 = 全部） |
| `interval_seconds` | 轮询间隔（默认 1800 = 30分钟） |
| `overdue_hours` | 超时催办阈值（默认 24 小时） |
