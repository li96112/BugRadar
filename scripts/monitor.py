#!/usr/bin/env python3
"""
BugRadar — 禅道 Bug 实时预警
监控禅道 Bug 变化 → 新 Bug 指派通知 → 超时未处理催办 → Telegram 群通知
"""

import subprocess, json, os, time, sys, signal, hashlib
import urllib.request, urllib.parse
from datetime import datetime, timedelta
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config.json")
STATE_FILE = os.path.join(SCRIPT_DIR, ".state.json")
CACHE_FILE = os.path.join(SCRIPT_DIR, ".product_cache.json")
LOG_FILE = os.path.join(SCRIPT_DIR, "monitor.log")
PID_FILE = os.path.join(SCRIPT_DIR, ".pid")
SESSION_FILE = "/tmp/bugradar_session.txt"
COOKIE_FILE = "/tmp/bugradar_cookie.txt"


# ═══════════════════════════════════════════
#  基础工具
# ═══════════════════════════════════════════

def load_config():
    with open(CONFIG_FILE) as f:
        return json.load(f)

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {"known_bugs": {}, "notified_overdue": [], "last_run": None}

def save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, 'w') as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)

def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(line + "\n")
        if os.path.getsize(LOG_FILE) > 5 * 1024 * 1024:
            with open(LOG_FILE) as f:
                lines = f.readlines()
            with open(LOG_FILE, 'w') as f:
                f.writelines(lines[-1000:])
    except:
        pass


# ═══════════════════════════════════════════
#  Telegram
# ═══════════════════════════════════════════

def tg_send(token, chat_id, text, parse_mode="HTML"):
    MAX = 4000
    chunks = [text[i:i+MAX] for i in range(0, len(text), MAX)]
    for chunk in chunks:
        data = urllib.parse.urlencode({
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": parse_mode,
            "disable_web_page_preview": "true"
        }).encode()
        try:
            req = urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage", data=data
            )
            resp = urllib.request.urlopen(req, timeout=15)
            result = json.loads(resp.read())
            if not result.get("ok"):
                log(f"Telegram 错误: {result.get('description', '')}")
        except Exception as e:
            log(f"Telegram 发送失败: {e}")
        time.sleep(0.5)

def tg_escape(text):
    if not text:
        return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ═══════════════════════════════════════════
#  禅道 API
# ═══════════════════════════════════════════

def curl_get(url, sid, config):
    zt = config["zentao"]
    r = subprocess.run(
        ['curl', '-s', '-u', f'{zt["basic_user"]}:{zt["basic_pass"]}', '--compressed',
         '-b', f'zentaosid={sid};lang=zh-cn;vision=rnd;device=desktop;tab=qa',
         url],
        capture_output=True, text=True, timeout=30
    )
    return r.stdout

def login(config):
    zt = config["zentao"]

    # 尝试已有 session
    if os.path.exists(SESSION_FILE):
        with open(SESSION_FILE) as f:
            sid = f.read().strip()
        test_url = f'{zt["url"]}/index.php?m=bug&f=browse&productID=8&browseType=all&param=0&orderBy=id_desc&recTotal=0&recPerPage=1&pageID=1&t=json'
        try:
            test = curl_get(test_url, sid, config)
            if test and '"success"' in test:
                return sid
        except:
            pass

    # 重新登录
    subprocess.run(
        ['curl', '-s', '-c', COOKIE_FILE, '-u', f'{zt["basic_user"]}:{zt["basic_pass"]}',
         '--compressed', f'{zt["url"]}/index.php?m=user&f=login'],
        capture_output=True, text=True
    )

    r = subprocess.run(
        ['curl', '-s', '-b', COOKIE_FILE, '-c', COOKIE_FILE,
         '-u', f'{zt["basic_user"]}:{zt["basic_pass"]}', '--compressed',
         f'{zt["url"]}/index.php?m=user&f=refreshRandom'],
        capture_output=True, text=True
    )
    rand = r.stdout.strip()

    md5_pass = hashlib.md5(zt["password"].encode()).hexdigest()
    final_pass = hashlib.md5((md5_pass + rand).encode()).hexdigest()

    subprocess.run(
        ['curl', '-s', '-b', COOKIE_FILE, '-c', COOKIE_FILE,
         '-u', f'{zt["basic_user"]}:{zt["basic_pass"]}', '--compressed',
         '-X', 'POST', f'{zt["url"]}/index.php?m=user&f=login',
         '-H', 'X-Requested-With: XMLHttpRequest',
         '-H', 'Accept: application/json, text/javascript, */*; q=0.01',
         '-H', 'Content-Type: application/x-www-form-urlencoded; charset=UTF-8',
         '-H', f'Referer: {zt["url"]}/index.php?m=user&f=login',
         '-H', f'Origin: {zt["url"]}',
         '-d', f'account={zt["account"]}&password={final_pass}&passwordStrength=1&verifyRand={rand}&keepLogin=1&referer=%2F'],
        capture_output=True, text=True
    )

    sid = ""
    if os.path.exists(COOKIE_FILE):
        with open(COOKIE_FILE) as f:
            for line in f:
                if 'zentaosid' in line:
                    sid = line.strip().split('\t')[-1]

    if not sid:
        log("禅道登录失败")
        return None

    with open(SESSION_FILE, 'w') as f:
        f.write(sid)
    return sid

def get_products(sid, config):
    """获取产品列表（按前缀过滤）"""
    zt = config["zentao"]
    prefixes = config.get("product_prefixes", [])

    url = f'{zt["url"]}/index.php?m=bug&f=browse&productID=8&browseType=all&param=0&orderBy=id_desc&recTotal=0&recPerPage=1&pageID=1&t=json'
    resp = curl_get(url, sid, config)
    data = json.loads(json.loads(resp)['data'])
    products = data.get('products', {})

    if not prefixes:
        return products

    filtered = {}
    for pid, pname in products.items():
        for prefix in prefixes:
            if prefix in pname or pname.startswith(prefix):
                filtered[pid] = pname
                break
    return filtered

def fetch_bugs(sid, pid, config):
    """获取某产品所有 Bug"""
    zt = config["zentao"]
    url = f'{zt["url"]}/index.php?m=bug&f=browse&productID={pid}&branch=all&browseType=all&param=0&orderBy=id_desc&recTotal=0&recPerPage=1&pageID=1&t=json'
    resp = curl_get(url, sid, config)
    if not resp or '"success"' not in resp:
        return [], {}

    data = json.loads(json.loads(resp)['data'])
    total = data.get('pager', {}).get('recTotal', 0)
    users = data.get('users', {})
    if total == 0:
        return [], users

    all_bugs = []
    per_page = 100
    pages = (total + per_page - 1) // per_page

    for page in range(1, pages + 1):
        url = f'{zt["url"]}/index.php?m=bug&f=browse&productID={pid}&branch=all&browseType=all&param=0&orderBy=id_desc&recTotal={total}&recPerPage={per_page}&pageID={page}&t=json'
        resp = curl_get(url, sid, config)
        if not resp:
            continue
        try:
            data = json.loads(json.loads(resp)['data'])
        except:
            continue
        bugs = data.get('bugs', {})
        if isinstance(bugs, dict):
            all_bugs.extend(bugs.values())
        elif isinstance(bugs, list):
            all_bugs.extend(bugs)
        if not users:
            users = data.get('users', {})

    return all_bugs, users

def load_product_cache():
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE) as f:
            return json.load(f)
    return None

def save_product_cache(data):
    with open(CACHE_FILE, 'w') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ═══════════════════════════════════════════
#  组员匹配
# ═══════════════════════════════════════════

def build_uid_map(members):
    """uid -> member_name"""
    m = {}
    for member in members:
        for uid in member["uids"]:
            m[uid] = member["name"]
    return m

def all_uids(members):
    s = set()
    for m in members:
        s.update(m["uids"])
    return s


# ═══════════════════════════════════════════
#  核心：扫描 + 对比 + 通知
# ═══════════════════════════════════════════

def scan_member_bugs(sid, config):
    """扫描所有产品，返回组员相关的活跃 Bug"""
    members = config["members"]
    uid_set = all_uids(members)
    uid_map = build_uid_map(members)

    # 用缓存的产品列表
    products = load_product_cache()
    if not products:
        log("无产品缓存，全量扫描产品...")
        all_prods = get_products(sid, config)
        # 扫描哪些产品有组员 Bug
        products = {}
        for pid, pname in all_prods.items():
            bugs, users = fetch_bugs(sid, pid, config)
            # 自动匹配无工号的组员
            for m in members:
                if not m["uids"]:
                    for uid, uname in users.items():
                        if m["name"] == uname:
                            m["uids"].append(uid)
                            uid_set.add(uid)
                            uid_map[uid] = m["name"]
            for bug in bugs:
                if bug.get('assignedTo') in uid_set:
                    products[pid] = pname
                    break
        save_product_cache(products)
        log(f"扫描完成，{len(products)} 个相关产品")

    # 拉取组员的活跃 Bug
    member_bugs = {}  # bug_id -> bug_info
    for pid, pname in products.items():
        bugs, users = fetch_bugs(sid, str(pid), config)

        # 自动匹配
        for m in members:
            if not m["uids"]:
                for uid, uname in users.items():
                    if m["name"] == uname:
                        m["uids"].append(uid)
                        uid_set.add(uid)
                        uid_map[uid] = m["name"]

        for bug in bugs:
            assigned = bug.get('assignedTo', '')
            status = bug.get('status', '')
            bug_id = str(bug.get('id', ''))

            if assigned in uid_set and status == 'active':
                member_bugs[bug_id] = {
                    "id": bug_id,
                    "title": bug.get('title', ''),
                    "severity": bug.get('severity', ''),
                    "priority": bug.get('pri', ''),
                    "assignedTo": assigned,
                    "member": uid_map.get(assigned, assigned),
                    "product": pname,
                    "openedDate": bug.get('openedDate', ''),
                    "openedBy": bug.get('openedBy', ''),
                    "status": status,
                }

    return member_bugs

def diff_and_notify(current_bugs, state, config):
    """对比状态，生成通知"""
    tg_token = config["telegram"]["bot_token"]
    tg_chat = config["telegram"]["chat_id"]
    zt_url = config["zentao"]["url"]
    overdue_hours = config.get("overdue_hours", 24)

    known = state.get("known_bugs", {})
    notified_overdue = set(state.get("notified_overdue", []))

    # ─── 1. 新增 Bug ───
    new_bugs = {}
    for bid, bug in current_bugs.items():
        if bid not in known:
            member = bug["member"]
            if member not in new_bugs:
                new_bugs[member] = []
            new_bugs[member].append(bug)

    if new_bugs:
        for member, bugs in new_bugs.items():
            parts = [f"🆕 <b>{tg_escape(member)} 有 {len(bugs)} 个新 Bug</b>", ""]
            for b in bugs:
                severity_icon = {"1": "🔴", "2": "🟠", "3": "🟡", "4": "⚪"}.get(str(b["severity"]), "⚪")
                link = f'{zt_url}/index.php?m=bug&f=view&bugID={b["id"]}'
                parts.append(f'{severity_icon} <a href="{link}">#{b["id"]}</a> {tg_escape(b["title"])}')
                parts.append(f'   📁 {tg_escape(b["product"])}')
            tg_send(tg_token, tg_chat, "\n".join(parts))
            log(f"  通知: {member} 新增 {len(bugs)} 个 Bug")

    # ─── 2. 超时未处理催办 ───
    now = datetime.now()
    overdue_bugs = {}

    for bid, bug in current_bugs.items():
        if bid in notified_overdue:
            continue
        opened = bug.get("openedDate", "")
        if not opened:
            continue
        try:
            opened_dt = datetime.strptime(opened[:19], "%Y-%m-%d %H:%M:%S")
        except:
            try:
                opened_dt = datetime.strptime(opened[:10], "%Y-%m-%d")
            except:
                continue

        hours = (now - opened_dt).total_seconds() / 3600
        if hours >= overdue_hours:
            member = bug["member"]
            if member not in overdue_bugs:
                overdue_bugs[member] = []
            overdue_bugs[member].append((bug, int(hours)))
            notified_overdue.add(bid)

    if overdue_bugs:
        for member, items in overdue_bugs.items():
            parts = [f"⏰ <b>{tg_escape(member)} 有 {len(items)} 个 Bug 超过 {overdue_hours} 小时未处理</b>", ""]
            for bug, hours in items:
                link = f'{zt_url}/index.php?m=bug&f=view&bugID={bug["id"]}'
                parts.append(f'⚠️ <a href="{link}">#{bug["id"]}</a> {tg_escape(bug["title"])}')
                parts.append(f'   已等待 {hours} 小时 · 📁 {tg_escape(bug["product"])}')
            tg_send(tg_token, tg_chat, "\n".join(parts))
            log(f"  催办: {member} 有 {len(items)} 个超时 Bug")

    # ─── 3. 已解决的 Bug（从活跃列表消失） ───
    resolved_bugs = {}
    for bid, bug in known.items():
        if bid not in current_bugs:
            member = bug["member"]
            if member not in resolved_bugs:
                resolved_bugs[member] = []
            resolved_bugs[member].append(bug)

    if resolved_bugs:
        for member, bugs in resolved_bugs.items():
            parts = [f"✅ <b>{tg_escape(member)} 处理了 {len(bugs)} 个 Bug</b>", ""]
            for b in bugs:
                parts.append(f'   #{b["id"]} {tg_escape(b["title"])}')
            tg_send(tg_token, tg_chat, "\n".join(parts))
            log(f"  通知: {member} 处理了 {len(bugs)} 个 Bug")

    # ─── 更新状态 ───
    # 清理已不在活跃列表中的超时记录
    notified_overdue = notified_overdue & set(current_bugs.keys())

    state["known_bugs"] = current_bugs
    state["notified_overdue"] = list(notified_overdue)
    state["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_state(state)


# ═══════════════════════════════════════════
#  主循环
# ═══════════════════════════════════════════

def run_once(config):
    sid = login(config)
    if not sid:
        log("登录失败，跳过本轮")
        return

    state = load_state()
    is_first = not state.get("known_bugs")

    current_bugs = scan_member_bugs(sid, config)
    log(f"  当前活跃 Bug: {len(current_bugs)} 个")

    if is_first:
        # 首次运行只记录状态，不发通知
        state["known_bugs"] = current_bugs
        state["notified_overdue"] = []
        state["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_state(state)
        log("  首次运行，记录基线，不发通知")
        return

    diff_and_notify(current_bugs, state, config)


def main():
    config = load_config()
    interval = config.get("interval_seconds", 1800)

    with open(PID_FILE, 'w') as f:
        f.write(str(os.getpid()))

    def cleanup(sig, frame):
        log("收到停止信号，退出")
        try:
            os.remove(PID_FILE)
        except:
            pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, cleanup)
    signal.signal(signal.SIGINT, cleanup)

    log("=" * 50)
    log("🐛 BugRadar 启动")
    log(f"   禅道: {config['zentao']['url']}")
    log(f"   组员: {len(config['members'])} 人")
    log(f"   间隔: {interval}s")
    log(f"   超时催办: {config.get('overdue_hours', 24)} 小时")
    log("=" * 50)

    tg_send(
        config["telegram"]["bot_token"],
        config["telegram"]["chat_id"],
        "🐛 <b>BugRadar 已启动</b>\n"
        f"监控禅道 Bug，间隔 {interval}s\n"
        f"超过 {config.get('overdue_hours', 24)} 小时未处理自动催办"
    )

    while True:
        try:
            run_once(config)
        except KeyboardInterrupt:
            break
        except Exception as e:
            log(f"运行错误: {e}")
            import traceback
            traceback.print_exc()
        time.sleep(interval)


# ═══════════════════════════════════════════
#  CLI
# ═══════════════════════════════════════════

if __name__ == "__main__":
    if len(sys.argv) > 1:
        cmd = sys.argv[1]

        if cmd == "--once":
            log("单次运行")
            run_once(load_config())
            log("完成")

        elif cmd == "--status":
            if os.path.exists(PID_FILE):
                with open(PID_FILE) as f:
                    pid = f.read().strip()
                try:
                    os.kill(int(pid), 0)
                    print(f"✅ 运行中 (PID {pid})")
                except ProcessLookupError:
                    print("❌ 已停止")
                    os.remove(PID_FILE)
            else:
                print("❌ 未运行")

            state = load_state()
            if state.get("last_run"):
                print(f"上次运行: {state['last_run']}")
            if state.get("known_bugs"):
                print(f"跟踪中: {len(state['known_bugs'])} 个活跃 Bug")

        elif cmd == "--summary":
            config = load_config()
            state = load_state()
            bugs = state.get("known_bugs", {})
            if not bugs:
                print("暂无数据，先运行 --once")
                sys.exit(0)

            # 按组员统计
            by_member = defaultdict(list)
            for bug in bugs.values():
                by_member[bug["member"]].append(bug)

            print(f"\n🐛 当前活跃 Bug 统计")
            print("=" * 40)
            for name in sorted(by_member.keys()):
                member_bugs = by_member[name]
                print(f"\n{name}: {len(member_bugs)} 个")
                for b in member_bugs:
                    print(f"  #{b['id']} {b['title'][:40]}")
            print()

        elif cmd == "--test-telegram":
            config = load_config()
            tg_send(
                config["telegram"]["bot_token"],
                config["telegram"]["chat_id"],
                "🧪 <b>BugRadar 测试消息</b>\n配置正确！"
            )
            print("✅ 测试消息已发送")

        elif cmd == "--rescan":
            config = load_config()
            if os.path.exists(CACHE_FILE):
                os.remove(CACHE_FILE)
            sid = login(config)
            if sid:
                scan_member_bugs(sid, config)
                print("✅ 产品缓存已刷新")

        else:
            print("BugRadar — 禅道 Bug 预警")
            print("-" * 40)
            print("  python3 monitor.py              启动守护进程")
            print("  python3 monitor.py --once       跑一次")
            print("  python3 monitor.py --status     查看状态")
            print("  python3 monitor.py --summary    查看当前 Bug 统计")
            print("  python3 monitor.py --test-telegram  测试 Telegram")
            print("  python3 monitor.py --rescan     刷新产品缓存")
    else:
        main()
