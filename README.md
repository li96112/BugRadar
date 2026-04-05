# 🐛 BugRadar

### 💬 团队 Bug 总是不及时处理？让我来盯着。

---

BugRadar 自动监控禅道 Bug 状态变化，新 Bug 立刻通知，超时未处理自动催办，全部发到 Telegram 群。

## 通知类型

- 🆕 **新 Bug 通知** — 组员被指派新 Bug 时立刻通知，按严重程度标注（🔴致命 🟠严重 🟡一般 ⚪轻微）
- ⏰ **超时催办** — Bug 超过设定时间（默认 24 小时）未处理，自动催办，每个 Bug 只催一次
- ✅ **已解决通知** — 组员处理完 Bug 后通知群

## 效果预览

```
🆕 张三 有 2 个新 Bug

🔴 #1234 支付页面点击无反应
   📁 项目A
🟡 #1235 个人中心头像显示异常
   📁 项目B
```

```
⏰ 李四 有 1 个 Bug 超过 24 小时未处理

⚠️ #1200 首页加载白屏
   已等待 36 小时 · 📁 项目A
```

```
✅ 王五 处理了 3 个 Bug

   #1180 登录页验证码不显示
   #1192 分享链接打开404
   #1195 搜索结果排序错误
```

## 前置条件

- macOS 电脑（推荐 Mac Mini 长期运行）
- Python 3
- 能访问禅道的网络环境

## 安装步骤

### 第一步：创建 Telegram 机器人

1. 打开 Telegram，搜索 **@BotFather**
2. 发送 `/newbot`，按提示创建
3. 记下收到的 **Token**

### 第二步：获取群组 Chat ID

1. 把机器人拉进 Telegram 群
2. 在群里随便发一条消息
3. 编辑 `scripts/config.json`，填入 Token
4. 运行：

```bash
python3 scripts/monitor.py --get-chat-id
```

5. 把输出的 Chat ID 填入 `config.json`

### 第三步：配置禅道和组员

编辑 `scripts/config.json`：

```json
{
  "zentao": {
    "url": "https://your-zentao-domain.com",
    "basic_user": "Basic认证用户名（没有就留空）",
    "basic_pass": "Basic认证密码（没有就留空）",
    "account": "你的禅道账号",
    "password": "你的禅道密码"
  },
  "telegram": {
    "bot_token": "你的Token",
    "chat_id": "-123456789"
  },
  "members": [
    {"name": "张三", "uids": ["zhangsan"]},
    {"name": "李四", "uids": ["lisi001", "lisi002"]}
  ],
  "product_prefixes": [],
  "interval_seconds": 1800,
  "overdue_hours": 24
}
```

**字段说明：**

| 字段 | 说明 |
|------|------|
| `zentao.url` | 禅道地址 |
| `zentao.basic_user/pass` | 如果禅道前面有 Basic Auth，填这里。没有就留空字符串 |
| `zentao.account/password` | 禅道登录账号密码 |
| `members[].uids` | 组员的禅道工号，可以在禅道后台查看 |
| `product_prefixes` | 产品名前缀过滤，留空 `[]` 表示监控所有产品 |
| `interval_seconds` | 轮询间隔，1800 = 30分钟 |
| `overdue_hours` | 超时催办阈值，默认 24 小时 |

### 第四步：测试

```bash
# 测试 Telegram 能否发消息
python3 scripts/monitor.py --test-telegram

# 跑一次试试（首次会扫描产品，需要几分钟）
python3 scripts/monitor.py --once
```

### 第五步：安装为系统服务

```bash
bash scripts/install.sh
```

装完自动运行，开机自启，崩溃自动重启。

## 日常管理

```bash
bash scripts/ctl.sh status     # 查看状态
bash scripts/ctl.sh logs       # 查看日志
bash scripts/ctl.sh restart    # 重启（改完配置后）
bash scripts/ctl.sh stop       # 停止

# 查看当前 Bug 统计
python3 scripts/monitor.py --summary

# 刷新产品缓存（新增了产品后执行）
python3 scripts/monitor.py --rescan
```

## 卸载

```bash
bash scripts/uninstall.sh
```

## 常见问题

**Q: 首次启动会把所有历史 Bug 都发出来吗？**

不会。首次运行只记录当前状态作为基线，之后只通知变化。

**Q: 同一个 Bug 会反复催办吗？**

不会。每个 Bug 只催办一次。

**Q: 禅道版本有要求吗？**

支持禅道开源版和企业版，只要有 JSON API 接口（`t=json` 参数能用就行）。

## 文件结构

```
BugRadar/
├── SKILL.md
├── README.md
└── scripts/
    ├── config.json       # 配置文件
    ├── monitor.py        # 主程序
    ├── ctl.sh            # 控制脚本
    ├── install.sh        # 安装服务
    └── uninstall.sh      # 卸载服务
```
