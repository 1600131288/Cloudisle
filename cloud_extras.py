# -*- coding: utf-8 -*-
"""Cloudisle 扩展功能后端：多订阅、流量统计、局域网 PAC、诊断、解锁/质量、备份同步、更新校验。"""
import base64
import hashlib
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import feiyu_core as F

SUBS_FILE = os.path.join(F.DATA, "subscriptions.json")
TRAFFIC_FILE = os.path.join(F.DATA, "traffic.json")
BACKUP_DIR = os.path.join(F.DATA, "backups")


def _load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 订阅管理
def load_subs():
    data = _load_json(SUBS_FILE, [])
    return data if isinstance(data, list) else []


def save_subs(subs):
    _save_json(SUBS_FILE, subs)


def sub_id(url):
    return hashlib.sha1(url.strip().encode("utf-8")).hexdigest()[:10]


def detect_dns_override(text):
    """检测订阅里是否夹带 DNS 覆写配置（Clash/XML/sing-box 片段）。"""
    t = (text or "").lower()
    pats = (r"^\s*dns\s*:", r"<dns", r"\"dns\"\s*:", r"nameserver", r"fake-ip", r"fallback-dns")
    return any(re.search(p, t, re.M) for p in pats)


def _fetch_sub_text(url):
    """订阅拉取：DoH 预解析 + 多个 IP 重试 + 整体重试，失败才回退系统 DNS。"""
    settings = F.load_settings()
    last = None
    for attempt in range(3):
        if settings.get("sub_pre_resolve", True) and url.lower().startswith("http"):
            host = urllib.parse.urlsplit(url).hostname or ""
            ips = F.resolve_host_ip(host) if host else []
            for ip in ips:
                try:
                    return F.fetch_text(url, timeout=30, resolved_ip=ip)
                except Exception as e:
                    last = e
        try:
            return F.fetch_text(url, timeout=30)
        except Exception as e:
            last = e
        if attempt < 2:
            time.sleep(0.8 * (attempt + 1))
    raise last


def sub_is_due(rec, settings=None):
    settings = settings or F.load_settings()
    if not settings.get("auto_update_subs", False):
        return False
    if rec.get("auto_update", True) is False:
        return False
    hours = float(rec.get("interval_hours") or settings.get("sub_update_hours") or 6)
    nxt = rec.get("next_update")
    if not nxt:
        return True
    return time.time() >= float(nxt)


def import_subscription(url, name="", nodes=None):
    """拉取/解析订阅，替换同一订阅旧节点。nodes 传入则原地修改并返回。"""
    url = (url or "").strip()
    if not url:
        raise ValueError("订阅链接为空")
    txt = _fetch_sub_text(url) if url.lower().startswith("http") else url
    objs = F.parse_subscription(txt)
    if not objs:
        raise ValueError("订阅里没有解析出节点")
    sid = sub_id(url)
    if nodes is None:
        nodes = F.load_nodes()
    old_rec = next((x for x in load_subs() if x.get("id") == sid), {})
    # 保留同一订阅旧节点的收藏/置顶/测速/延迟/稳定性等状态：
    # 用完整连接参数指纹匹配，参数真变了才当新节点。
    old_list = [n for n in nodes if n.get("_sub") == sid]
    old_nodes = {F.node_fingerprint(n): n for n in old_list}
    # 去掉同一订阅的旧节点
    nodes[:] = [n for n in nodes if n.get("_sub") != sid]
    nm = (name or "").strip() or old_rec.get("name") or ("订阅-" + sid[:4])
    for ob in objs:
        old = old_nodes.get(F.node_fingerprint(ob))
        if old:
            for k in ("_id", "_fav", "_pin", "_speed", "_delay", "_dead", "_stats", "_history", "_source"):
                if k in old:
                    ob[k] = old[k]
        ob["_sub"] = sid
        ob["_sub_name"] = nm
    added = F.add_nodes(objs, nodes)
    new_keys = {F.node_fingerprint(ob) for ob in objs}
    old_keys = set(old_nodes)
    diff = {"added": len(new_keys - old_keys), "removed": len(old_keys - new_keys),
            "kept": len(new_keys & old_keys), "changed": 0,
            "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    backup_path = ""
    try:
        bdir = os.path.join(DATA, "backups")
        os.makedirs(bdir, exist_ok=True)
        backup_path = os.path.join(bdir, "sub_%s_last.json" % sid)
        with open(backup_path, "w", encoding="utf-8") as bf:
            json.dump(old_list, bf, ensure_ascii=False)
    except Exception:
        backup_path = ""
    subs = load_subs()
    now = time.time()
    hours = float(old_rec.get("interval_hours") or F.load_settings().get("sub_update_hours") or 6)
    rec = {"id": sid, "name": nm, "url": url,
           "updated": time.strftime("%Y-%m-%d %H:%M"),
           "count": len(objs),
           "auto_update": bool(old_rec.get("auto_update", True)),
           "interval_hours": hours,
           "updated_ts": now,
           "next_update": now + hours * 3600,
           "last_diff": diff, "backup": backup_path,
           "dns_override": bool(detect_dns_override(txt))}
    for i, s0 in enumerate(subs):
        if s0.get("id") == sid:
            subs[i] = rec
            break
    else:
        subs.append(rec)
    save_subs(subs)
    return len(objs), added, sid, nm


def update_subscription(sid, nodes=None):
    subs = load_subs()
    rec = next((s for s in subs if s.get("id") == sid), None)
    if not rec:
        raise ValueError("找不到订阅")
    return import_subscription(rec.get("url", ""), rec.get("name", ""), nodes)


def delete_subscription(sid, nodes=None):
    if nodes is None:
        nodes = F.load_nodes()
    before = len(nodes)
    nodes[:] = [n for n in nodes if n.get("_sub") != sid]
    subs = [s for s in load_subs() if s.get("id") != sid]
    save_subs(subs)
    return before - len(nodes)


def rollback_subscription(sid, nodes=None):
    """把某个订阅的节点回滚到上次更新前的备份。"""
    subs = load_subs()
    rec = next((s for s in subs if s.get("id") == sid), None)
    if not rec:
        raise ValueError("找不到订阅")
    bp = rec.get("backup") or ""
    if not bp or not os.path.exists(bp):
        raise ValueError("没有可用的上次备份")
    with open(bp, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list) or not data:
        raise ValueError("备份为空或已损坏")
    if nodes is None:
        nodes = F.load_nodes()
    nodes[:] = [n for n in nodes if n.get("_sub") != sid] + list(data)
    rec["count"] = len(data)
    rec["updated"] = time.strftime("%Y-%m-%d %H:%M")
    rec["updated_ts"] = time.time()
    try:
        hours = float(rec.get("interval_hours") or 6)
    except Exception:
        hours = 6.0
    rec["next_update"] = time.time() + hours * 3600
    save_subs(subs)
    return len(data)


def full_diagnostics(port=7890, clash_port=9090):
    """出口/解锁/DNS/IPv6 泄漏全检，返回可读文本。"""
    out = []
    for fn in (lambda: check_leaks(port, clash_port),
               lambda: check_unlock(port),
               lambda: node_quality(port, clash_port)):
        try:
            r = fn()
            out.append(r if isinstance(r, str) else str(r))
        except Exception as e:
            out.append("检测失败: %s" % e)
    return "\n\n".join(out)


def clean_invalid_nodes(nodes):
    keep = []
    removed = 0
    for n in nodes:
        if n.get("_dead") or n.get("_delay") == 0:
            removed += 1
        else:
            keep.append(n)
    nodes[:] = keep
    return removed


# ---------------------------------------------------------------- 流量统计
class TrafficMonitor(threading.Thread):
    """轮询 Clash API /connections 计算实时速率与今日流量。"""
    def __init__(self, q, port_getter, interval=1.0):
        super().__init__(daemon=True)
        self.q = q
        self.port_getter = port_getter
        self.interval = interval
        self._stop_evt = threading.Event()
        today = time.strftime("%Y-%m-%d")
        t = _load_json(TRAFFIC_FILE, {})
        if not isinstance(t, dict):
            t = {}
        hist = t.get("history") if isinstance(t.get("history"), dict) else {}
        if t.get("date") and t.get("date") != today:
            hist[t.get("date")] = {"upload": int(t.get("upload", 0) or 0),
                                   "download": int(t.get("download", 0) or 0)}
            t = {"date": today, "upload": 0, "download": 0}
        elif t.get("date") != today:
            t = {"date": today, "upload": 0, "download": 0}
        t["history"] = hist
        self.today = t
        self._last_up = None
        self._last_down = None
        self._last_ts = None
        self._save_at = time.time()
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def stop(self):
        self._stop_evt.set()

    def _save_today(self):
        self.today["date"] = time.strftime("%Y-%m-%d")
        _save_json(TRAFFIC_FILE, self.today)

    def run(self):
        while not self._stop_evt.is_set():
            time.sleep(self.interval)
            try:
                port = int(self.port_getter() or 0)
                if not port:
                    continue
                with self._opener.open(f"http://127.0.0.1:{port}/connections", timeout=1.5) as r:
                    j = json.loads(r.read().decode("utf-8", "replace"))
                up = int(j.get("uploadTotal") or 0)
                down = int(j.get("downloadTotal") or 0)
                now = time.time()
                today_s = time.strftime("%Y-%m-%d")
                if self.today.get("date") != today_s:
                    self.today = {"date": today_s, "upload": 0, "download": 0}
                    self._last_up = self._last_down = None
                if self._last_up is not None and now > self._last_ts:
                    dt = now - self._last_ts
                    du = max(0, up - self._last_up)
                    dd = max(0, down - self._last_down)
                    self.today["upload"] = int(self.today.get("upload", 0)) + du
                    self.today["download"] = int(self.today.get("download", 0)) + dd
                    sp_up = du / dt
                    sp_down = dd / dt
                    self.q.put(("traffic", {
                        "up_speed": sp_up, "down_speed": sp_down,
                        "upload": self.today["upload"], "download": self.today["download"]}))
                else:
                    self.q.put(("traffic", {
                        "up_speed": 0, "down_speed": 0,
                        "upload": self.today.get("upload", 0),
                        "download": self.today.get("download", 0)}))
                self._last_up, self._last_down, self._last_ts = up, down, now
                if now - self._save_at > 5:
                    self._save_at = now
                    self._save_today()
            except Exception:
                self._last_up = self._last_down = None
        self._save_today()

    def reset_today(self):
        hist = self.today.get("history") if isinstance(self.today, dict) else {}
        self.today = {"date": time.strftime("%Y-%m-%d"), "upload": 0, "download": 0,
                      "history": hist if isinstance(hist, dict) else {}}
        self._save_today()


# ---------------------------------------------------------------- 局域网共享 / PAC
def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


class PacServer:
    """内置小 HTTP 服务，提供 PAC 文件（端口可自定义）。"""
    def __init__(self, port, proxy_port, bind="0.0.0.0"):
        self.port = int(port)
        self.proxy_port = int(proxy_port)
        self.bind = bind
        self.httpd = None
        self.thread = None

    def _pac_text(self):
        ip = get_lan_ip()
        proxy = f"PROXY {ip}:{self.proxy_port}; DIRECT"
        return (
            "function FindProxyForURL(url, host) {\n"
            "  if (isPlainHostName(host) || shExpMatch(host, '127.*') || shExpMatch(host, '10.*')"
            " || shExpMatch(host, '192.168.*') || shExpMatch(host, '172.16.*')"
            " || shExpMatch(host, '172.17.*') || shExpMatch(host, '172.18.*')"
            " || shExpMatch(host, '172.19.*') || shExpMatch(host, '172.20.*')"
            " || shExpMatch(host, '172.21.*') || shExpMatch(host, '172.22.*')"
            " || shExpMatch(host, '172.23.*') || shExpMatch(host, '172.24.*')"
            " || shExpMatch(host, '172.25.*') || shExpMatch(host, '172.26.*')"
            " || shExpMatch(host, '172.27.*') || shExpMatch(host, '172.28.*')"
            " || shExpMatch(host, '172.29.*') || shExpMatch(host, '172.30.*')"
            " || shExpMatch(host, '172.31.*') || host == 'localhost')\n"
            "    return 'DIRECT';\n"
            f"  return '{proxy}';\n"
            "}\n"
        )

    def start(self):
        import http.server
        outer = self
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = outer._pac_text().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ns-proxy-autoconfig; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *a):
                pass
        try:
            self.httpd = http.server.ThreadingHTTPServer((self.bind, self.port), H)
        except Exception:
            self.httpd = None
            raise
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self.url()

    def url(self):
        return f"http://{get_lan_ip()}:{self.port}/pac"

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        self.httpd = None


# ---------------------------------------------------------------- 诊断 / 修复
def _probe_direct(url='http://www.gstatic.com/generate_204', timeout=6):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        t0 = time.time()
        with opener.open(url, timeout=timeout) as r:
            return r.status, round((time.time() - t0) * 1000)
    except Exception as e:
        return None, str(e)


def run_diagnostics(app):
    lines = []
    port = int(getattr(app, "settings", {}).get("mixed_port", 7890) or 7890)
    cport = int(getattr(app, "settings", {}).get("clash_port", 9090) or 9090)
    lines.append("=== Cloudisle 网络诊断 ===")
    lines.append(("内核进程: 运行中" if getattr(app, "kernel", None) and app.kernel.running else "内核进程: 未运行"))
    lines.append(f"本地代理端口 {port}: " + ("监听中" if _port_busy(port) else "未监听"))
    lines.append(f"Clash API 端口 {cport}: " + ("监听中" if _port_busy(cport) else "未监听"))
    try:
        on, srv = F.get_system_proxy()
        lines.append(f"系统代理: {'开启' if on else '关闭'} ({srv or '-'})")
    except Exception as e:
        lines.append("系统代理读取失败: " + str(e))
    uname = os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY") or ""
    if uname:
        lines.append("检测到环境变量代理: " + uname)
    lines.append("应用连接状态: " + ("已连接" if getattr(app, "connected", False) else "未连接"))
    if getattr(app, "current_idx", None) is not None and 0 <= app.current_idx < len(getattr(app, "nodes", [])):
        n = app.nodes[app.current_idx]
        lines.append("当前节点: " + str(n.get("_name") or n.get("server")))
    try:
        if _port_busy(port):
            j, err = F.local_ip_via_proxy(port)
            if j:
                lines.append("代理出口: %s (%s / %s)" % (j.get("query"), j.get("country"), j.get("isp")))
            else:
                lines.append("代理出口检测失败: " + str(err))
    except Exception as e:
        lines.append("代理出口检测异常: " + str(e))
    lines.append("直连测试(gstatic 204): " + str(_probe_direct()))
    try:
        tail = app.kernel.tail(30)
        errs = [l for l in tail.splitlines() if "ERROR" in l.upper()]
        lines.append("内核日志最近错误: %d 条" % len(errs))
        for l in errs[-3:]:
            lines.append("  " + l[-160:])
    except Exception:
        pass
    try:
        stats = F.load_source_stats()
        if stats:
            parts = []
            for name, r in stats.items():
                f = int(r.get("fetched", 0) or 0)
                a = int(r.get("alive", 0) or 0)
                rate = (a * 100.0 / f) if f else 0.0
                parts.append(f"{name} {a}/{f}({rate:.1f}%)")
            lines.append("免费源健康: " + "，".join(parts))
    except Exception:
        pass
    return "\n".join(lines)


def _port_busy(port):
    s = socket.socket()
    s.settimeout(0.4)
    try:
        return s.connect_ex(("127.0.0.1", int(port))) == 0
    finally:
        s.close()


def flush_dns():
    try:
        import subprocess
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True,
                       creationflags=F.CREATE_NO_WINDOW, timeout=10)
        return True
    except Exception:
        return False


def sanitize_text(text):
    """导出诊断前脱敏：隐藏订阅 token/URL 路径与公网 IP。"""
    t = str(text or "")
    def _url(m):
        try:
            u = urllib.parse.urlsplit(m.group(0))
            return f"{u.scheme}://{u.hostname or '***'}/***"
        except Exception:
            return "***"
    t = re.sub(r"https?://[^\s)]+", _url, t)
    t = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "x.x.x.x", t)
    return t


# ---------------------------------------------------------------- 解锁检测 / 节点质量
def check_unlock(port=7890):
    """通过本地代理测试常见服务的可访问性（非严格版权内容解锁判定）。"""
    proxy = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    sites = [
        ("Google", "https://www.google.com/generate_204"),
        ("YouTube", "https://www.youtube.com/generate_204"),
        ("ChatGPT", "https://chatgpt.com/"),
        ("OpenAI API", "https://api.openai.com/compliance/cookie_requirements"),
        ("Netflix", "https://www.netflix.com/title/81280792"),
        ("Disney+", "https://www.disneyplus.com/"),
    ]
    def one(name, url):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with opener.open(req, timeout=10) as r:
                return name, r.status, ""
        except urllib.error.HTTPError as e:
            return name, e.code, ""
        except Exception as e:
            return name, None, type(e).__name__
    out = ["=== 解锁 / 可访问性检测 ==="]
    with ThreadPoolExecutor(max_workers=4) as ex:
        for name, status, err in ex.map(lambda x: one(*x), sites):
            if status is None:
                out.append(f"{name:12s}: 不可达 ({err})")
            elif status in (401, 403, 451):
                out.append(f"{name:12s}: 可达但受限/需登录 (HTTP {status})")
            elif status >= 500:
                out.append(f"{name:12s}: 服务端异常 (HTTP {status})")
            else:
                out.append(f"{name:12s}: 可访问 (HTTP {status})")
    try:
        req = urllib.request.Request("https://www.cloudflare.com/cdn-cgi/trace",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with opener.open(req, timeout=10) as r:
            trace = r.read().decode("utf-8", "replace")
        m = re.search(r"^loc=([A-Z]+)", trace, re.M)
        if m:
            out.append("出口地区(Cloudflare): " + m.group(1))
    except Exception:
        pass
    return "\n".join(out)


def node_quality(port=7890, clash_port=9090):
    """当前节点质量：延迟波动、丢包率、下载带宽。"""
    vals = []
    fails = 0
    for _ in range(5):
        d, err = F.test_delay("proxy", {"clash_port": clash_port}, timeout=4000)
        if d:
            vals.append(d)
        else:
            fails += 1
    lines = ["=== 当前节点质量 ==="]
    if vals:
        avg = sum(vals) / len(vals)
        jitter = sum(abs(vals[i] - vals[i-1]) for i in range(1, len(vals))) / max(1, len(vals) - 1)
        lines.append("延迟样本: %s ms (5 次中 %d 次成功)" % (", ".join(str(v) for v in vals), len(vals)))
        lines.append("最低 %d ms / 最高 %d ms / 平均 %.0f ms" % (min(vals), max(vals), avg))
        lines.append("抖动 %.0f ms / 失败率 %.0f%%" % (jitter, fails * 100 / 5))
    else:
        lines.append("5 次延迟测试全部失败（节点可能不可用）")
    try:
        kb = F._download_kbs(port, seconds=3, max_bytes=3 * 1024 * 1024)
        lines.append("实测下载: %.2f MB/s" % (kb / 1024.0))
    except Exception as e:
        lines.append("带宽测试失败: " + str(e))
    return "\n".join(lines)


# ---------------------------------------------------------------- 备份 / 恢复 / WebDAV
def collect_backup():
    return {
        "app": "Cloudisle",
        "version": getattr(F, "APP_VERSION", "") if hasattr(F, "APP_VERSION") else "",
        "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "settings": F.load_settings(),
        "nodes": F.load_nodes(),
        "subscriptions": load_subs(),
        "traffic": _load_json(TRAFFIC_FILE, {}),
    }


def export_backup(path=None):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    if not path:
        path = os.path.join(BACKUP_DIR, "cloudisle-backup-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    data = collect_backup()
    _save_json(path, data)
    return path, len(data.get("nodes", []))


def validate_backup(data):
    if not isinstance(data, dict) or not isinstance(data.get("settings"), dict) \
            or not isinstance(data.get("nodes"), list):
        raise ValueError("不是有效的 Cloudisle 备份文件")
    if "subscriptions" in data and not isinstance(data.get("subscriptions"), list):
        raise ValueError("备份中的订阅数据格式错误")


def restore_backup(path):
    data = _load_json(path, None)
    validate_backup(data)
    # 恢复前自动再备份一次当前状态，防止误操作
    try:
        export_backup(os.path.join(BACKUP_DIR, "pre-restore-%s.json" % time.strftime("%Y%m%d-%H%M%S")))
    except Exception:
        pass
    F.save_settings(data.get("settings") or {})
    F.save_nodes(data.get("nodes") or [])
    save_subs(data.get("subscriptions") or [])
    if isinstance(data.get("traffic"), dict) and data["traffic"].get("date"):
        _save_json(TRAFFIC_FILE, data["traffic"])
    return len(data.get("nodes") or [])


def protect_secret(text):
    """Windows DPAPI 加密（仅当前用户可解）；失败时原样保存。"""
    text = str(text or "")
    if not text or text.startswith("dpapi:"):
        return text
    try:
        import ctypes, ctypes.wintypes as wt
        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        raw = text.encode("utf-8")
        buf = ctypes.create_string_buffer(raw, len(raw))
        inb = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        outb = BLOB()
        if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(inb), None, None, None, None, 0, ctypes.byref(outb)):
            return text
        try:
            enc = ctypes.string_at(outb.pbData, outb.cbData)
            return "dpapi:" + base64.b64encode(enc).decode("ascii")
        finally:
            ctypes.windll.kernel32.LocalFree(outb.pbData)
    except Exception:
        return text


def unprotect_secret(text):
    text = str(text or "")
    if not text.startswith("dpapi:"):
        return text
    try:
        import ctypes, ctypes.wintypes as wt
        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        raw = base64.b64decode(text[6:])
        buf = ctypes.create_string_buffer(raw, len(raw))
        inb = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        outb = BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(inb), None, None, None, None, 0, ctypes.byref(outb)):
            return ""
        try:
            return ctypes.string_at(outb.pbData, outb.cbData).decode("utf-8", "replace")
        finally:
            ctypes.windll.kernel32.LocalFree(outb.pbData)
    except Exception:
        return ""


def get_webdav_password(settings=None):
    s = settings or F.load_settings()
    enc = s.get("webdav_password_enc")
    if enc:
        return unprotect_secret(enc)
    return s.get("webdav_password", "") or ""


def _auth_header(user, password):
    tok = base64.b64encode((user + ":" + password).encode("utf-8")).decode("ascii")
    return "Basic " + tok


def _webdav_mkdir(base_url, username, password, ua, subdir):
    """逐级 MKCOL 创建云端目录；已存在(405)忽略。"""
    parts = [p for p in (subdir or "").strip("/").split("/") if p]
    cur = base_url.rstrip("/")
    for p in parts:
        cur += "/" + urllib.parse.quote(p)
        try:
            req = urllib.request.Request(cur, method="MKCOL")
            req.add_header("User-Agent", ua)
            if username or password:
                req.add_header("Authorization", _auth_header(username, password))
            with urllib.request.urlopen(req, timeout=15) as r:
                pass
        except urllib.error.HTTPError as e:
            if e.code not in (405, 301, 409):
                raise
        except Exception:
            pass


def webdav_upload(base_url, username, password, data=None, remote_name="cloudisle-backup.json",
                  ua=None, subdir="", retries=3):
    if not base_url.strip():
        raise ValueError("WebDAV 地址为空")
    ua = ua or F.load_settings().get("webdav_ua") or "Cloudisle"
    subdir = (subdir or F.load_settings().get("webdav_dir") or "").strip("/")
    _webdav_mkdir(base_url, username, password, ua, subdir)
    url = base_url.rstrip("/") + ("/" + urllib.parse.quote(subdir) if subdir else "") + "/" + urllib.parse.quote(remote_name)
    if data is None:
        data = collect_backup()
    body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    last = None
    for attempt in range(max(1, int(retries))):
        try:
            req = urllib.request.Request(url, data=body, method="PUT")
            req.add_header("Content-Type", "application/json")
            req.add_header("User-Agent", ua)
            if username or password:
                req.add_header("Authorization", _auth_header(username, password))
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.status, url
        except Exception as e:
            last = e
            time.sleep(0.8 * (attempt + 1))
    raise last


def webdav_download(base_url, username, password, remote_name="cloudisle-backup.json",
                    ua=None, subdir="", retries=3):
    if not base_url.strip():
        raise ValueError("WebDAV 地址为空")
    ua = ua or F.load_settings().get("webdav_ua") or "Cloudisle"
    subdir = (subdir or F.load_settings().get("webdav_dir") or "").strip("/")
    url = base_url.rstrip("/") + ("/" + urllib.parse.quote(subdir) if subdir else "") + "/" + urllib.parse.quote(remote_name)
    data = None
    last = None
    for attempt in range(max(1, int(retries))):
        try:
            req = urllib.request.Request(url, method="GET")
            req.add_header("User-Agent", ua)
            if username or password:
                req.add_header("Authorization", _auth_header(username, password))
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            break
        except Exception as e:
            last = e
            time.sleep(0.8 * (attempt + 1))
    if data is None:
        raise last
    validate_backup(data)
    # reuse restore via temp file
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        return restore_backup(tmp), len(data.get("nodes") or [])
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass


# ---------------------------------------------------------------- 更新 SHA256 校验
def parse_checksums(text):
    out = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", line)
        if m:
            out[os.path.basename(m.group(2).strip())] = m.group(1).lower()
            continue
        m = re.match(r"^(.+?)\s+([0-9a-fA-F]{64})$", line)
        if m:
            out[os.path.basename(m.group(1).strip())] = m.group(2).lower()
    return out


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def verify_file(path, checksum_text):
    sums = parse_checksums(checksum_text)
    name = os.path.basename(path)
    expect = sums.get(name)
    if not expect:
        # maybe name mismatch: try setup
        for k, v in sums.items():
            if k.lower().endswith("setup.exe") and name.lower().endswith("setup.exe"):
                expect = v
                break
    if not expect:
        return False, "校验文件中没有 %s 的记录" % name
    actual = file_sha256(path)
    if actual != expect:
        return False, "SHA256 不匹配：期望 %s... 实际 %s..." % (expect[:12], actual[:12])
    return True, "SHA256 校验通过"


# ---------------------------------------------------------------- 节点导出 / 订阅格式
def _node_tls(n):
    t = n.get("tls") or {}
    return bool(t.get("enabled"))


def node_to_link(n):
    """把节点转回常见分享链接（支持 vless/vmess/trojan/ss/hysteria2）。优先后端字段。"""
    typ = (n.get("type") or "").lower()
    name = n.get("_name") or n.get("name") or f"{n.get('server')}:{n.get('server_port')}"
    host = n.get("server") or ""
    port = n.get("server_port") or 0
    if not host or not port:
        return None
    tls = n.get("tls") or {}
    tr = n.get("transport") or {}
    sni = tls.get("server_name") or tls.get("sni") or ""
    if typ == "vless":
        q = {"encryption": "none", "type": (tr.get("type") or "tcp")}
        if tls.get("enabled"):
            q["security"] = "reality" if (tls.get("reality") or {}).get("enabled") else "tls"
            if sni: q["sni"] = sni
            if tls.get("utls", {}).get("fingerprint"): q["fp"] = tls["utls"]["fingerprint"]
            if (tls.get("reality") or {}).get("public_key"):
                q["pbk"] = tls["reality"]["public_key"]
                q["sid"] = tls["reality"].get("short_id", "")
        else:
            q["security"] = "none"
        if n.get("flow"): q["flow"] = n["flow"]
        if tr.get("path"): q["path"] = tr["path"]
        if tr.get("headers", {}).get("Host"): q["host"] = tr["headers"]["Host"]
        if tr.get("type") == "grpc" and tr.get("service_name"): q["serviceName"] = tr["service_name"]
        if tr.get("type") == "ws": q["type"] = "ws"
        if tls.get("alpn"): q["alpn"] = ",".join(tls["alpn"]) if isinstance(tls["alpn"], list) else str(tls["alpn"])
        if tls.get("insecure"): q["allowInsecure"] = "1"
        return "vless://" + urllib.parse.quote(str(n.get("uuid", "")), safe="") + "@" + host + ":" + str(port) + "?" + urllib.parse.urlencode(q) + "#" + urllib.parse.quote(name)
    if typ == "vmess":
        net = tr.get("type") or "tcp"
        j = {"v": "2", "ps": name, "add": host, "port": str(port), "id": n.get("uuid", ""),
             "aid": str(n.get("alter_id", 0)), "scy": n.get("security", "auto"), "net": net,
             "type": "none", "host": (tr.get("headers") or {}).get("Host") or tr.get("host") or "",
             "path": tr.get("path") or "", "tls": "tls" if tls.get("enabled") else "",
             "sni": sni}
        return "vmess://" + base64.b64encode(json.dumps(j, ensure_ascii=False).encode("utf-8")).decode("ascii")
    if typ == "trojan":
        q = {}
        if sni: q["sni"] = sni
        if tr.get("type") and tr.get("type") != "tcp": q["type"] = tr["type"]
        if tr.get("path"): q["path"] = tr["path"]
        if tr.get("headers", {}).get("Host"): q["host"] = tr["headers"]["Host"]
        if tls.get("insecure"): q["allowInsecure"] = "1"
        return "trojan://" + urllib.parse.quote(str(n.get("password", "")), safe="") + "@" + host + ":" + str(port) + ("?" + urllib.parse.urlencode(q) if q else "") + "#" + urllib.parse.quote(name)
    if typ == "shadowsocks":
        method = n.get("method") or "aes-256-gcm"
        pw = n.get("password") or ""
        userinfo = base64.urlsafe_b64encode((method + ":" + pw).encode("utf-8")).decode("ascii").rstrip("=")
        return "ss://" + userinfo + "@" + host + ":" + str(port) + "#" + urllib.parse.quote(name)
    if typ in ("hysteria2", "hy2"):
        q = {}
        if sni: q["sni"] = sni
        if tls.get("insecure"): q["insecure"] = "1"
        return "hysteria2://" + urllib.parse.quote(str(n.get("password", "")), safe="") + "@" + host + ":" + str(port) + ("?" + urllib.parse.urlencode(q) if q else "") + "#" + urllib.parse.quote(name)
    if typ == "tuic":
        return "tuic://" + urllib.parse.quote(str(n.get("uuid", "")), safe="") + ":" + urllib.parse.quote(str(n.get("password", "")), safe="") + "@" + host + ":" + str(port) + "#" + urllib.parse.quote(name)
    return None


def export_links(nodes):
    links = []
    for n in nodes:
        l = node_to_link(n)
        if l:
            links.append(l)
    return links


def export_v2ray_subscription(nodes):
    links = export_links(nodes)
    if not links:
        raise ValueError("没有可导出的节点")
    return base64.b64encode("\n".join(links).encode("utf-8")).decode("ascii")


def export_singbox_subscription(nodes):
    """导出 sing-box outbounds JSON 片段。"""
    out = []
    for i, n in enumerate(nodes):
        try:
            ob = json.loads(json.dumps({k: v for k, v in n.items() if not k.startswith("_")}, ensure_ascii=False))
            F._sanitize_outbound(ob)
            name = str(n.get("_name") or n.get("name") or f"node{i+1}")[:80]
            ob["tag"] = name
            out.append(ob)
        except Exception:
            continue
    if not out:
        raise ValueError("没有可导出的节点")
    return json.dumps({"outbounds": out}, ensure_ascii=False, indent=2)


def export_clash_subscription(nodes):
    proxies = []
    for n in nodes:
        typ = (n.get("type") or "").lower()
        item = {"name": n.get("_name") or n.get("name") or str(n.get("server")),
                "type": typ, "server": n.get("server"), "port": n.get("server_port")}
        if typ == "vless":
            item["uuid"] = n.get("uuid", "")
            item["network"] = (n.get("transport") or {}).get("type", "tcp")
            item["tls"] = bool((n.get("tls") or {}).get("enabled"))
            if n.get("tls", {}).get("reality", {}).get("enabled"):
                r = n["tls"]["reality"]
                item["reality-opts"] = {"public-key": r.get("public_key", ""), "short-id": r.get("short_id", "")}
            if n.get("flow"): item["flow"] = n["flow"]
        elif typ == "vmess":
            item["uuid"] = n.get("uuid", "")
            item["alterId"] = n.get("alter_id", 0)
            item["cipher"] = n.get("security", "auto")
            item["network"] = (n.get("transport") or {}).get("type", "tcp")
            item["tls"] = bool((n.get("tls") or {}).get("enabled"))
        elif typ == "trojan":
            item["password"] = n.get("password", "")
            item["udp"] = True
        elif typ == "shadowsocks":
            item["cipher"] = n.get("method", "aes-256-gcm")
            item["password"] = n.get("password", "")
            item["udp"] = True
        elif typ in ("hysteria2", "hy2"):
            item["type"] = "hysteria2"
            item["password"] = n.get("password", "")
        else:
            continue
        tls = n.get("tls") or {}
        if tls.get("server_name"): item["servername" if typ != "trojan" else "sni"] = tls["server_name"]
        if tls.get("insecure") and typ != "trojan": item["skip-cert-verify"] = True
        if tls.get("alpn"): item["alpn"] = tls["alpn"]
        tr = n.get("transport") or {}
        if tr.get("type"):
            item["network"] = tr["type"]
            if tr["type"] == "ws":
                item["ws-opts"] = {"path": tr.get("path", "/"), "headers": tr.get("headers") or {}}
            elif tr["type"] == "grpc":
                item["grpc-opts"] = {"grpc-service-name": tr.get("service_name", "")}
        proxies.append(item)
    if not proxies:
        raise ValueError("没有可导出的节点")
    return "proxies:\n" + "\n".join("- " + json.dumps(p, ensure_ascii=False) for p in proxies) + "\n"


def decode_qr_image(path):
    """从二维码图片解码分享链接（需要 opencv-python-headless）。"""
    try:
        import cv2
    except Exception:
        raise RuntimeError("未安装二维码识别组件 opencv-python-headless")
    img = cv2.imread(path)
    if img is None:
        raise ValueError("无法读取图片")
    det = cv2.QRCodeDetector()
    try:
        data, pts, _ = det.detectAndDecode(img)
    except Exception:
        data = ""
    if not data:
        raise ValueError("图片中没有识别到二维码")
    return data


def make_qr_png(text, path):
    """二维码生成（需要 qrcode 库；未安装时退回外部打开）"""
    try:
        import qrcode
    except Exception:
        raise RuntimeError("未安装 qrcode 库，可使用复制链接功能")
    img = qrcode.make(text)
    img.save(path)
    return path


# ---------------------------------------------------------------- 防泄漏检测
def _sys_proxy_opener(port):
    proxy = f"http://127.0.0.1:{port}"
    return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))


def _get_dns_servers():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
            "(Get-DnsClientServerAddress -AddressFamily IPv4 | Where-Object {$_.ServerAddresses}).ServerAddresses | Select-Object -Unique"],
            capture_output=True, text=True, timeout=8, creationflags=0x08000000)
        return [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
    except Exception:
        return []


def check_leaks(port=7890, clash_port=9090):
    out = ["=== 防泄漏检测 ==="]
    opener = _sys_proxy_opener(port)
    prox = None
    try:
        req = urllib.request.Request("https://www.cloudflare.com/cdn-cgi/trace", headers={"User-Agent": "Mozilla/5.0"})
        txt = opener.open(req, timeout=8).read().decode("utf-8", "replace")
        kv = dict(line.split("=", 1) for line in txt.splitlines() if "=" in line)
        prox = kv.get("ip")
        out.append(f"代理出口 IP: {prox or '未知'}  地区: {kv.get('loc', '未知')}")
        if kv.get("warp") == "on":
            out.append("  提示: Cloudflare WARP 出口已开启")
    except Exception as e:
        out.append(f"代理出口检测失败: {type(e).__name__}")
    try:
        direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request("http://ip-api.com/json/?fields=query,country,city", headers={"User-Agent": "Mozilla/5.0"})
        d = json.loads(direct_opener.open(req, timeout=6).read().decode("utf-8", "replace"))
        dip = d.get("query")
        out.append(f"本机直连出口 IP: {dip or '未知'}  {d.get('country', '')} {d.get('city', '')}".rstrip())
        if prox and dip and prox == dip:
            out.append("  提示: 代理与直连 IP 相同，可能未走代理")
    except Exception as e:
        out.append(f"直连出口检测失败: {type(e).__name__}")
    # DNS
    dns = _get_dns_servers()
    if dns:
        out.append("系统 DNS: " + ", ".join(dns))
        if any(x not in ("127.0.0.1", "::1") for x in dns):
            out.append("  DNS 提示: 系统 DNS 为外部地址；系统代理模式下 DNS 查询可能直连，建议开启 TUN + 远程 DNS")
    else:
        out.append("系统 DNS: 未读取到（可能使用自动 DNS）")
    # IPv6
    def _v6(op, label):
        try:
            req = urllib.request.Request("https://api6.ipify.org?format=json", headers={"User-Agent": "Mozilla/5.0"})
            d = json.loads(op.open(req, timeout=5).read().decode("utf-8", "replace"))
            return d.get("ip") if isinstance(d, dict) else None
        except Exception:
            return None
    p6 = _v6(opener, "proxy")
    d6 = _v6(urllib.request.build_opener(urllib.request.ProxyHandler({})), "direct")
    if p6:
        out.append("IPv6 代理出口: " + p6)
    elif d6:
        out.append("IPv6 提示: 本机 IPv6 可直连（" + d6 + "），但代理未能访问 IPv6 测试点，可能存在 IPv6 旁路风险")
    else:
        out.append("IPv6: 未检测到可用 IPv6 出口（通常是好事）")
    out.append("WebRTC: Tk 客户端无浏览器内核，无法直接检测；可用浏览器打开 https://browserleaks.com/webrtc 查看")
    out.append("DNS 泄漏网页参考: https://www.dnsleaktest.com/")
    return "\n".join(out)


# ---------------------------------------------------------------- sing-box 内核独立更新
def _github_open(url, timeout=20):
    settings = F.load_settings()
    proxy_opts = None
    try:
        on, srv = F.get_system_proxy()
        if on and srv:
            proxy_opts = {"http": f"http://{srv}", "https": f"http://{srv}"}
    except Exception:
        proxy_opts = None
    handlers = [urllib.request.ProxyHandler(proxy_opts)] if proxy_opts else [urllib.request.ProxyHandler({})]
    op = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={"User-Agent": "Cloudisle-Update", "Accept": "application/vnd.github+json"})
    return op.open(req, timeout=timeout)


def kernel_latest_info():
    urls = [
        "https://api.github.com/repos/SagerNet/sing-box/releases/latest",
        "https://gh-proxy.com/https://api.github.com/repos/SagerNet/sing-box/releases/latest",
    ]
    last = None
    for u in urls:
        try:
            data = json.loads(_github_open(u, timeout=18).read().decode("utf-8", "replace"))
            if isinstance(data, dict) and data.get("tag_name"):
                assets = data.get("assets") or []
                asset = None
                for a in assets:
                    nm = (a.get("name") or "").lower()
                    if "windows-amd64" in nm and nm.endswith(".zip"):
                        asset = a; break
                return {"tag": data.get("tag_name"), "html_url": data.get("html_url", ""),
                        "asset_name": (asset or {}).get("name", ""), "asset_url": (asset or {}).get("browser_download_url", "")}
        except Exception as e:
            last = e
    raise RuntimeError("获取 sing-box 最新版本失败: " + str(last))


def update_core_binary(progress_cb=None):
    import zipfile, tempfile, shutil, hashlib
    info = kernel_latest_info()
    if not info.get("asset_url"):
        raise ValueError("没有找到 Windows amd64 内核包")
    tmpdir = tempfile.mkdtemp(prefix="cloudisle-kernel-")
    zpath = os.path.join(tmpdir, info["asset_name"] or "sing-box.zip")
    try:
        if progress_cb: progress_cb("下载内核 " + str(info.get("tag")))
        digest = hashlib.sha256()
        with _github_open(info["asset_url"], timeout=60) as r, open(zpath, "wb") as f:
            while True:
                b = r.read(256 * 1024)
                if not b: break
                f.write(b); digest.update(b)
        with zipfile.ZipFile(zpath) as z:
            bad = z.testzip()
            if bad:
                raise ValueError("内核压缩包校验失败: " + str(bad))
            exe = next((n for n in z.namelist() if n.lower().endswith("sing-box.exe")), None)
            if not exe: raise ValueError("内核包里没有 sing-box.exe")
            z.extract(exe, tmpdir)
            src = os.path.join(tmpdir, exe)
            core_dir = os.path.dirname(F.CORE)
            os.makedirs(core_dir, exist_ok=True)
            backup = F.CORE + ".bak"
            # 停内核进程（由内核自己或被 taskkill 清理）；已有 app 会拒绝连接状态更新
            try:
                subprocess.run(["taskkill", "/F", "/IM", "sing-box.exe"], capture_output=True,
                               creationflags=F.CREATE_NO_WINDOW, timeout=6)
            except Exception:
                pass
            if os.path.exists(F.CORE):
                shutil.copy2(F.CORE, backup)
            try:
                shutil.copy2(src, F.CORE)
                r = subprocess.run([F.CORE, "version"], capture_output=True, text=True,
                                   creationflags=F.CREATE_NO_WINDOW, timeout=8)
                if r.returncode != 0:
                    raise RuntimeError((r.stdout or r.stderr or "内核校验失败").strip())
            except Exception:
                # 回滚旧内核
                try:
                    if os.path.exists(backup):
                        shutil.copy2(backup, F.CORE)
                except Exception:
                    pass
                raise
        return info.get("tag", "")
    finally:
        try: shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception: pass
