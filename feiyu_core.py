# -*- coding: utf-8 -*-
"""
云屿 / Cloudisle 核心模块
- 分享链接 / 订阅解析（vmess / vless / trojan / ss / hysteria2 / tuic / socks / http）
- sing-box 配置生成
- 内核进程管理
- Windows 系统代理开关
- 通过 Clash API 测延迟
"""
import base64
import ctypes
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid as _uuid

ROOT = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
CORE = os.path.join(ROOT, "core", "sing-box.exe")
DATA = os.path.join(ROOT, "data")
LOGS = os.path.join(ROOT, "logs")
NODES_FILE = os.path.join(DATA, "nodes.json")
SETTINGS_FILE = os.path.join(DATA, "settings.json")
CONFIG_FILE = os.path.join(DATA, "config.json")

for _d in (DATA, LOGS):
    os.makedirs(_d, exist_ok=True)

DEFAULT_SETTINGS = {
    "mixed_port": 7890,
    "clash_port": 9090,
    "tun": False,
    "system_proxy": True,
    "current": "",
    "close_action": "minimize",
    "update_source": "auto",   # auto=直连+镜像并发 / direct=只直连 / mirror=只走镜像
}

CREATE_NO_WINDOW = 0x08000000

# shadowsocks 合法加密方式（sing-box 支持的全部常用项）
SS_METHODS = {
    "aes-128-gcm", "aes-192-gcm", "aes-256-gcm",
    "aes-128-cfb", "aes-192-cfb", "aes-256-cfb",
    "aes-128-ctr", "aes-192-ctr", "aes-256-ctr",
    "chacha20-ietf-poly1305", "chacha20-poly1305", "xchacha20-ietf-poly1305",
    "2022-blake3-aes-128-gcm", "2022-blake3-aes-256-gcm",
    "2022-blake3-chacha20-poly1305",
    "none", "plain",
}


# ---------------------------------------------------------------- 基础工具
def b64d(s):
    """宽松 base64 解码"""
    if not s:
        return ""
    s = str(s).strip().replace("\r", "").replace("\n", "").replace(" ", "")
    s = s.replace("-", "+").replace("_", "/")
    s += "=" * (-len(s) % 4)
    try:
        return base64.b64decode(s).decode("utf-8", "replace")
    except Exception:
        return ""


def qs(url):
    """取 query dict（值已 unquote）"""
    q = urllib.parse.urlparse(url).query
    out = {}
    for k, v in urllib.parse.parse_qsl(q, keep_blank_values=True):
        out[k] = v
    return out


def _int(v, d=0):
    try:
        return int(str(v).strip())
    except Exception:
        return d


def _bool(v):
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def _tls(sni=None, insecure=False, alpn=None, fp=None, reality=None, extra=None):
    tls = {"enabled": True}
    if sni:
        tls["server_name"] = sni
    if insecure:
        tls["insecure"] = True
    if alpn:
        tls["alpn"] = [a.strip() for a in str(alpn).split(",") if a.strip()]
    if fp:
        tls["utls"] = {"enabled": True, "fingerprint": str(fp)}
    if reality:
        tls["reality"] = reality
    if extra:
        tls.update(extra)
    return tls


def _transport(net, path=None, host=None, service=None, headers=None):
    net = (net or "").lower()
    if net in ("", "tcp", "none", "raw"):
        if headers:
            return {"type": "http", "host": [host] if host else [], "path": path or "/"}
        return None
    if net == "ws":
        h = dict(headers or {})
        if host and "Host" not in h and "host" not in h:
            h["Host"] = host
        return {"type": "ws", "path": path or "/", "headers": h}
    if net == "grpc":
        return {"type": "grpc", "service_name": service or ""}
    if net in ("h2", "http"):
        return {"type": "http", "host": [host] if host else [], "path": path or "/"}
    return None


def _alpn_from(v):
    if not v:
        return None
    return v if isinstance(v, str) else ",".join(v)


# ---------------------------------------------------------------- 链接解析
def parse_link(link):
    """解析单条分享链接 -> outbound dict（带 _name）"""
    link = (link or "").strip()
    if not link:
        return None
    low = link.lower()
    try:
        if low.startswith("vmess://"):
            return _parse_vmess(link[8:])
        if low.startswith("vless://"):
            return _parse_vless(link[8:])
        if low.startswith("trojan://"):
            return _parse_trojan(link[9:])
        if low.startswith("ss://"):
            return _parse_ss(link[5:])
        if low.startswith("hysteria2://") or low.startswith("hy2://"):
            return _parse_hy2(link.split("://", 1)[1])
        if low.startswith("hysteria://"):
            return _parse_hy1(link[11:])
        if low.startswith("tuic://"):
            return _parse_tuic(link[7:])
        if low.startswith("socks://") or low.startswith("socks5://"):
            return _parse_socks(link.split("://", 1)[1])
        if low.startswith("http://") or low.startswith("https://"):
            if "@" in link and ":" in link.split("@")[-1]:
                return _parse_socks(link.split("://", 1)[1], kind="http")
    except Exception:
        return None
    return None


def _parse_vmess(body):
    raw = b64d(body)
    if not raw:
        return None
    j = json.loads(raw)
    net = str(j.get("net") or "tcp").lower()
    tls_on = str(j.get("tls") or "").lower() in ("tls", "reality", "1", "true")
    ob = {
        "type": "vmess",
        "server": str(j.get("add") or "").strip(),
        "server_port": _int(j.get("port")),
        "uuid": str(j.get("id") or "").strip(),
        "security": str(j.get("scy") or "auto"),
        "alter_id": _int(j.get("aid"), 0),
    }
    sni = str(j.get("sni") or j.get("host") or "").strip() or None
    if tls_on:
        ob["tls"] = _tls(sni=sni, alpn=_alpn_from(j.get("alpn")),
                         fp=j.get("fp") or None,
                         insecure=_bool(j.get("allowInsecure")))
    tr = _transport(net, path=j.get("path"), host=j.get("host") or sni,
                    service=j.get("path") if net == "grpc" else None,
                    headers={"Host": j["host"]} if (j.get("host") and net in ("tcp", "http", "h2")) else None)
    if tr:
        ob["transport"] = tr
    ob["_name"] = str(j.get("ps") or "").strip() or f"{ob['server']}:{ob['server_port']}"
    return ob


def _parse_vless(body):
    u = urllib.parse.urlparse("vless://" + body)
    if not u.hostname:
        return None
    q = qs(u.geturl())
    sec = (q.get("security") or "none").lower()
    net = (q.get("type") or "tcp").lower()
    ob = {
        "type": "vless",
        "server": u.hostname,
        "server_port": u.port or 443,
        "uuid": urllib.parse.unquote(u.username or ""),
    }
    flow = q.get("flow") or ""
    if flow:
        ob["flow"] = flow
    sni = q.get("sni") or q.get("peer") or ""
    fp = q.get("fp") or ""
    if sec in ("tls", "xtls"):
        ob["tls"] = _tls(sni=sni or u.hostname, insecure=_bool(q.get("allowInsecure")),
                         alpn=q.get("alpn"), fp=fp or None)
    elif sec == "reality":
        reality = {"enabled": True, "public_key": q.get("pbk", ""), "short_id": q.get("sid", "")}
        ob["tls"] = _tls(sni=sni or u.hostname, fp=fp or "chrome", reality=reality)
    tr = _transport(net, path=q.get("path"), host=q.get("host") or sni,
                    service=q.get("serviceName") or q.get("path") if net == "grpc" else None,
                    headers={"Host": q["host"]} if (q.get("host") and net in ("tcp", "http", "h2")) else None)
    if tr:
        ob["transport"] = tr
    ob["_name"] = urllib.parse.unquote(u.fragment or "") or f"{ob['server']}:{ob['server_port']}"
    return ob


def _parse_trojan(body):
    u = urllib.parse.urlparse("trojan://" + body)
    if not u.hostname:
        return None
    q = qs(u.geturl())
    net = (q.get("type") or "tcp").lower()
    ob = {
        "type": "trojan",
        "server": u.hostname,
        "server_port": u.port or 443,
        "password": urllib.parse.unquote(u.username or ""),
    }
    sni = q.get("sni") or q.get("peer") or ""
    ob["tls"] = _tls(sni=sni or u.hostname, insecure=_bool(q.get("allowInsecure")),
                     alpn=q.get("alpn"), fp=q.get("fp") or None)
    tr = _transport(net, path=q.get("path"), host=q.get("host"),
                    service=q.get("serviceName") or q.get("path") if net == "grpc" else None)
    if tr:
        ob["transport"] = tr
    ob["_name"] = urllib.parse.unquote(u.fragment or "") or f"{ob['server']}:{ob['server_port']}"
    return ob


def _parse_ss(body):
    body = body.strip()
    frag = ""
    if "#" in body:
        body, frag = body.split("#", 1)
        frag = urllib.parse.unquote(frag)
    body = body.split("?")[0] if "plugin=" not in body else body
    method = password = server = ""
    port = 0
    if "@" in body:
        userinfo, hostpart = body.rsplit("@", 1)
        dec = b64d(userinfo)
        if ":" in dec:
            method, password = dec.split(":", 1)
        elif ":" in urllib.parse.unquote(userinfo):
            method, password = urllib.parse.unquote(userinfo).split(":", 1)
        hostpart = hostpart.split("/")[0]
        if hostpart.startswith("["):
            server, _, p = hostpart.rpartition("]:")
            server = server.lstrip("[")
            port = _int(p)
        else:
            server, _, p = hostpart.rpartition(":")
            port = _int(p)
    else:
        dec = b64d(body)
        if not dec:
            return None
        dec, _, frag2 = dec.partition("#")
        frag = frag or urllib.parse.unquote(frag2)
        if "@" not in dec:
            return None
        userinfo, hostpart = dec.rsplit("@", 1)
        method, _, password = userinfo.partition(":")
        server, _, p = hostpart.rpartition(":")
        port = _int(p)
    if not (server and port and method):
        return None
    if method.strip().lower() not in SS_METHODS:
        return None
    ob = {"type": "shadowsocks", "server": server, "server_port": port,
          "method": method.strip().lower(), "password": password}
    ob["_name"] = frag or f"{server}:{port}"
    return ob


def _parse_hy2(body):
    u = urllib.parse.urlparse("hysteria2://" + body)
    if not u.hostname:
        return None
    q = qs(u.geturl())
    pwd = urllib.parse.unquote(u.username or "")
    if u.password:
        pwd += ":" + urllib.parse.unquote(u.password)
    ob = {
        "type": "hysteria2",
        "server": u.hostname,
        "server_port": u.port or 443,
        "password": pwd,
        "tls": _tls(sni=q.get("sni") or u.hostname, insecure=_bool(q.get("insecure")),
                    alpn=q.get("alpn") or "h3"),
    }
    if q.get("obfs") and q.get("obfs-password"):
        ob["obfs"] = {"type": q["obfs"], "password": q["obfs-password"]}
    ob["_name"] = urllib.parse.unquote(u.fragment or "") or f"{u.hostname}:{u.port or 443}"
    return ob


def _parse_hy1(body):
    u = urllib.parse.urlparse("hysteria://" + body)
    if not u.hostname:
        return None
    q = qs(u.geturl())
    ob = {
        "type": "hysteria",
        "server": u.hostname,
        "server_port": u.port or 443,
        "auth_str": q.get("auth") or urllib.parse.unquote(u.username or ""),
        "up_mbps": _int(q.get("upmbps"), 50),
        "down_mbps": _int(q.get("downmbps"), 100),
        "tls": _tls(sni=q.get("peer") or q.get("sni") or u.hostname,
                    insecure=_bool(q.get("insecure")), alpn=q.get("alpn") or "h3"),
    }
    ob["_name"] = urllib.parse.unquote(u.fragment or "") or f"{u.hostname}:{u.port or 443}"
    return ob


def _parse_tuic(body):
    u = urllib.parse.urlparse("tuic://" + body)
    if not u.hostname:
        return None
    q = qs(u.geturl())
    ob = {
        "type": "tuic",
        "server": u.hostname,
        "server_port": u.port or 443,
        "uuid": urllib.parse.unquote(u.username or ""),
        "password": urllib.parse.unquote(u.password or ""),
        "tls": _tls(sni=q.get("sni") or u.hostname, insecure=_bool(q.get("allow_insecure") or q.get("insecure")),
                    alpn=q.get("alpn") or "h3"),
    }
    if q.get("congestion_control"):
        ob["congestion_control"] = q["congestion_control"]
    ob["_name"] = urllib.parse.unquote(u.fragment or "") or f"{u.hostname}:{u.port or 443}"
    return ob


def _parse_socks(body, kind="socks"):
    u = urllib.parse.urlparse(f"{kind}://" + body)
    if not u.hostname:
        return None
    ob = {"type": kind, "server": u.hostname, "server_port": u.port or 1080}
    if u.username:
        ob["username"] = urllib.parse.unquote(u.username)
        ob["password"] = urllib.parse.unquote(u.password or "")
    ob["_name"] = urllib.parse.unquote(u.fragment or "") or f"{u.hostname}:{u.port or 1080}"
    return ob


# ---------------------------------------------------------------- 订阅解析
def _parse_clash_yaml(text):
    """极简 clash proxies 解析，够用即可"""
    out = []
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if re.match(r"^\s*proxies\s*:", l))
    except StopIteration:
        return out
    block, cur, indent = [], None, None
    for l in lines[start + 1:]:
        if re.match(r"^\S", l) and not l.strip().startswith("-"):
            break
        if re.match(r"^\s*-\s*", l):
            if cur:
                block.append(cur)
            cur = [l]
            indent = len(l) - len(l.lstrip())
        elif cur is not None:
            cur.append(l)
    if cur:
        block.append(cur)

    for b in block:
        try:
            d = _mini_yaml_dict(b)
        except Exception:
            continue
        t = str(d.get("type", "")).lower()
        server = d.get("server")
        port = _int(d.get("port"))
        if not server or not port:
            continue
        name = d.get("name") or f"{server}:{port}"
        net = str(d.get("network", "tcp")).lower()
        wsp = d.get("ws-opts") or {}
        grpcp = d.get("grpc-opts") or {}
        sni = d.get("servername") or d.get("sni") or ""
        insecure = bool(d.get("skip-cert-verify"))
        fp = d.get("client-fingerprint")
        ob = None
        if t == "vmess":
            ob = {"type": "vmess", "server": server, "server_port": port,
                  "uuid": d.get("uuid", ""), "security": d.get("cipher") or "auto",
                  "alter_id": _int(d.get("alterId"), 0)}
        elif t == "vless":
            ob = {"type": "vless", "server": server, "server_port": port,
                  "uuid": d.get("uuid", "")}
            if d.get("flow"):
                ob["flow"] = d["flow"]
        elif t == "trojan":
            ob = {"type": "trojan", "server": server, "server_port": port,
                  "password": d.get("password", "")}
        elif t in ("ss", "shadowsocks"):
            m = str(d.get("cipher", "aes-256-gcm")).strip().lower()
            if m not in SS_METHODS:
                m = "aes-256-gcm"
            ob = {"type": "shadowsocks", "server": server, "server_port": port,
                  "method": m, "password": d.get("password", "")}
        elif t in ("hysteria2", "hy2"):
            ob = {"type": "hysteria2", "server": server, "server_port": port,
                  "password": d.get("password") or d.get("auth", "")}
        elif t == "tuic":
            ob = {"type": "tuic", "server": server, "server_port": port,
                  "uuid": d.get("uuid", ""), "password": d.get("password", "")}
        if not ob:
            continue
        if t in ("vmess", "vless", "trojan", "tuic") or t in ("hysteria2", "hy2"):
            if d.get("tls") or t in ("trojan", "hysteria2", "hy2", "tuic") or sni:
                ob["tls"] = _tls(sni=sni or server, insecure=insecure, fp=fp)
        if net in ("ws", "grpc", "h2", "http"):
            if net == "ws":
                headers = (wsp.get("headers") or {})
                host = headers.get("Host") or headers.get("host") or ""
                ob["transport"] = _transport("ws", path=wsp.get("path", "/"), host=host)
            elif net == "grpc":
                ob["transport"] = _transport("grpc", service=grpcp.get("grpc-service-name", ""))
            else:
                opts = d.get("h2-opts") or d.get("http-opts") or {}
                h = opts.get("host")
                ob["transport"] = _transport(net, path=opts.get("path", "/"),
                                             host=(h[0] if isinstance(h, list) and h else h))
        ob["_name"] = name
        out.append(ob)
    return out


def _mini_yaml_dict(lines):
    """解析一个 - 开头的 yaml 列表项（不做完整 yaml）"""
    text = "\n".join(lines)
    text = re.sub(r"^\s*-\s*", "", text, count=1)
    text = text.replace("'", "").replace('"', "")
    root = {}
    stack = [(-1, root)]
    for raw in text.splitlines():
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        ind = len(raw) - len(raw.lstrip())
        line = raw.strip()
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()
        while stack and stack[-1][0] >= ind:
            stack.pop()
        parent = stack[-1][1]
        if not v:
            child = {}
            parent[k] = child
            stack.append((ind, child))
        elif v.startswith("[") and v.endswith("]"):
            parent[k] = [x.strip() for x in v[1:-1].split(",") if x.strip()]
        else:
            low = v.lower()
            if low in ("true", "false"):
                parent[k] = low == "true"
            elif re.fullmatch(r"-?\d+", v):
                parent[k] = int(v)
            else:
                parent[k] = v
    return root


def parse_subscription(text):
    """把订阅内容解析成 outbound 列表"""
    text = (text or "").strip()
    if not text:
        return []
    if "proxies:" in text and "\n" in text:
        got = _parse_clash_yaml(text)
        if got:
            return got
    lines = [l.strip() for l in text.replace("\r", "").split("\n") if l.strip()]
    if len(lines) == 1 and "://" not in lines[0]:
        dec = b64d(lines[0])
        if dec and "://" in dec:
            lines = [l.strip() for l in dec.split("\n") if l.strip()]
    if "://" not in text:
        dec = b64d(text)
        if dec and "://" in dec:
            lines = [l.strip() for l in dec.split("\n") if l.strip()]
    out = []
    for l in lines:
        if l.startswith("#") or l.startswith("//"):
            continue
        if "://" not in l:
            continue
        ob = parse_link(l)
        if ob:
            out.append(ob)
    return out


# ---------------------------------------------------------------- 节点库
def load_nodes():
    if not os.path.exists(NODES_FILE):
        return []
    try:
        with open(NODES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_nodes(nodes):
    with open(NODES_FILE, "w", encoding="utf-8") as f:
        json.dump(nodes, f, ensure_ascii=False, indent=2)


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                s.update(json.load(f))
        except Exception:
            pass
    return s


def save_settings(s):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)


_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2190-\u21FF\u2600-\u27BF\uFE0F\u200d\u2B00-\u2BFF]")


def clean_name(s, fallback="node"):
    s = _EMOJI_RE.sub("", str(s or "")).strip()
    s = re.sub(r"\s{2,}", " ", s)
    return s or fallback


def add_nodes(objs, nodes=None):
    """去重入库，返回新增数量"""
    nodes = nodes if nodes is not None else load_nodes()
    seen = {(n.get("type"), n.get("server"), n.get("server_port"), n.get("uuid") or n.get("password"))
            for n in nodes}
    added = 0
    for ob in objs:
        name = clean_name(ob.pop("_name", None) or f"{ob.get('server')}:{ob.get('server_port')}")
        key = (ob.get("type"), ob.get("server"), ob.get("server_port"),
               ob.get("uuid") or ob.get("password"))
        if key in seen:
            continue
        seen.add(key)
        ob["_id"] = _uuid.uuid4().hex[:10]
        ob["_name"] = name
        nodes.append(ob)
        added += 1
    return added


# ---------------------------------------------------------------- 配置生成
def _rule_sets():
    """本地 .srs 规则集；缺文件就返回空列表（宁可不分流也别让内核起不来）"""
    out = []
    for tag, name in (("geosite-cn", "geosite-cn.srs"), ("geoip-cn", "geoip-cn.srs")):
        p = os.path.join(DATA, "rule_set", name)
        if os.path.exists(p):
            out.append({"tag": tag, "type": "local", "format": "binary", "path": p})
    return out


def build_config(node, settings=None, for_tun=None):
    settings = settings or load_settings()
    mixed_port = int(settings.get("mixed_port") or 7890)
    clash_port = int(settings.get("clash_port") or 9090)
    tun_on = settings.get("tun") if for_tun is None else for_tun

    ob = {k: v for k, v in node.items() if not k.startswith("_")}
    ob["tag"] = "proxy"
    ob.setdefault("tcp_fast_open", True)
    ob.setdefault("tcp_multi_path", False)
    # 多路复用：把多个连接塞进一条隧道，省掉反复握手的往返。
    # 高延迟节点收益明显，但服务端不一定支持，所以做成开关，默认关。
    if settings.get("mux", False) and ob.get("type") in ("vless", "vmess", "trojan", "shadowsocks"):
        ob["multiplex"] = {"enabled": True, "protocol": "h2mux",
                           "max_streams": 8, "padding": True}

    inbounds = [{
        "type": "mixed", "tag": "mixed-in",
        "listen": "127.0.0.1", "listen_port": mixed_port,
    }]
    if tun_on:
        inbounds.append({
            "type": "tun", "tag": "tun-in",
            "address": ["172.19.0.1/30"], "mtu": 9000,
            "auto_route": True, "strict_route": True, "stack": "mixed",
        })

    cfg = {
        "log": {"level": "info", "timestamp": True},
        "dns": {
            "servers": [
                {"tag": "dns-remote", "type": "udp", "server": "8.8.8.8", "detour": "proxy"},
                {"tag": "dns-remote2", "type": "udp", "server": "1.1.1.1", "detour": "proxy"},
                {"tag": "dns-local", "type": "udp", "server": "223.5.5.5"},
            ],
            "rules": [
                {"ip_is_private": True, "server": "dns-local"},
                # 国内域名用 223.5.5.5，省一个来回；国外域名走远程，避免被污染解析到错误 IP
                {"rule_set": "geosite-cn", "server": "dns-local"},
            ],
            "final": "dns-remote",
            "strategy": "prefer_ipv4",
        },
        "inbounds": inbounds,
        "outbounds": [ob, {"type": "direct", "tag": "direct"}, {"type": "block", "tag": "block"}],
        "route": {
            "rules": [
                {"action": "sniff"},
                {"protocol": "dns", "action": "hijack-dns"},
                {"ip_is_private": True, "action": "route", "outbound": "direct"},
                # 国内站点直连 —— 不绕代理，速度和直连一样（最大的提速来源）
                {"rule_set": "geosite-cn", "action": "route", "outbound": "direct"},
                {"rule_set": "geoip-cn", "action": "route", "outbound": "direct"},
            ],
            "rule_set": _rule_sets(),
            "final": "proxy",
            "auto_detect_interface": True,
            "default_domain_resolver": "dns-local",
        },
        "experimental": {
            "clash_api": {"external_controller": f"127.0.0.1:{clash_port}"},
            "cache_file": {"enabled": True, "path": os.path.join(DATA, "cache.db")},
        },
    }
    return cfg


def write_config(node, settings=None, for_tun=None):
    cfg = build_config(node, settings, for_tun)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return CONFIG_FILE


def check_config(path=CONFIG_FILE):
    r = subprocess.run([CORE, "check", "-c", path], capture_output=True, text=True,
                       creationflags=CREATE_NO_WINDOW)
    return r.returncode == 0, (r.stdout or "") + (r.stderr or "")


# ---------------------------------------------------------------- 系统代理
def _refresh_wininet():
    try:
        wininet = ctypes.windll.Wininet
        wininet.InternetSetOptionW(0, 39, 0, 0)  # SETTINGS_CHANGED
        wininet.InternetSetOptionW(0, 37, 0, 0)  # REFRESH
    except Exception:
        pass


def set_system_proxy(host="127.0.0.1", port=7890, enable=True):
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_ALL_ACCESS) as k:
        if enable:
            winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, f"{host}:{port}")
            winreg.SetValueEx(k, "ProxyOverride", 0, winreg.REG_SZ,
                              "localhost;127.*;10.*;172.16.*;172.17.*;172.18.*;172.19.*;"
                              "172.20.*;172.21.*;172.22.*;172.23.*;172.24.*;172.25.*;"
                              "172.26.*;172.27.*;172.28.*;172.29.*;172.30.*;172.31.*;"
                              "192.168.*;<local>")
        else:
            winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 0)
    _refresh_wininet()


def get_system_proxy():
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            on = winreg.QueryValueEx(k, "ProxyEnable")[0]
            srv = winreg.QueryValueEx(k, "ProxyServer")[0]
            return bool(on), srv
    except Exception:
        return False, ""


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ---------------------------------------------------------------- 内核进程
class Kernel:
    def __init__(self):
        self.proc = None
        self.log_path = os.path.join(LOGS, "sing-box.log")

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def port_busy(self, port):
        s = socket.socket()
        s.settimeout(0.4)
        try:
            return s.connect_ex(("127.0.0.1", int(port))) == 0
        finally:
            s.close()

    def start(self, config_path=CONFIG_FILE):
        if self.running:
            self.stop()
        # 清空日志
        try:
            open(self.log_path, "w", encoding="utf-8").close()
        except Exception:
            pass
        self._logf = open(self.log_path, "ab")
        self.proc = subprocess.Popen(
            [CORE, "run", "-c", config_path],
            stdout=self._logf, stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW, cwd=ROOT)
        return self.proc

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=4)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.proc = None
        try:
            if getattr(self, "_logf", None):
                self._logf.close()
                self._logf = None
        except Exception:
            pass
        # 兜底：清掉残留进程
        try:
            subprocess.run(["taskkill", "/F", "/IM", "sing-box.exe"],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
        except Exception:
            pass

    def tail(self, n=200):
        try:
            with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except Exception:
            return ""


def test_delay(tag="proxy", settings=None, url="http://www.gstatic.com/generate_204", timeout=5000):
    settings = settings or load_settings()
    port = int(settings.get("clash_port") or 9090)
    api = f"http://127.0.0.1:{port}/proxies/{urllib.parse.quote(tag)}/delay"
    q = urllib.parse.urlencode({"url": url, "timeout": timeout})
    try:
        with urllib.request.urlopen(f"{api}?{q}", timeout=(timeout / 1000.0) + 3) as r:
            j = json.loads(r.read().decode())
        return j.get("delay"), None
    except Exception as e:
        msg = str(e)
        try:
            if hasattr(e, "read"):
                body = e.read().decode("utf-8", "replace")
                j = json.loads(body)
                return None, j.get("message") or msg
        except Exception:
            pass
        return None, msg


# ---------------------------------------------------------------- 免费节点源
SOURCE_LIST = [
    ("V2RayAggregator", [
        "https://fastly.jsdelivr.net/gh/mahdibland/V2RayAggregator@master/sub/sub_merge.txt",
        "https://gcore.jsdelivr.net/gh/mahdibland/V2RayAggregator@master/sub/sub_merge.txt",
        "https://cdn.jsdelivr.net/gh/mahdibland/V2RayAggregator@master/sub/sub_merge.txt",
    ]),
    ("ermaozi", [
        "https://fastly.jsdelivr.net/gh/ermaozi/get_subscribe@main/subscribe/v2ray.txt",
        "https://gcore.jsdelivr.net/gh/ermaozi/get_subscribe@main/subscribe/v2ray.txt",
    ]),
    ("ripaojiedian", [
        "https://gcore.jsdelivr.net/gh/ripaojiedian/freenode@main/sub",
        "https://fastly.jsdelivr.net/gh/ripaojiedian/freenode@main/sub",
    ]),
    ("freefq", [
        "https://fastly.jsdelivr.net/gh/freefq/free@master/v2",
        "https://gcore.jsdelivr.net/gh/freefq/free@master/v2",
    ]),
    ("Pawdroid", [
        "https://fastly.jsdelivr.net/gh/Pawdroid/Free-servers@main/sub",
        "https://gcore.jsdelivr.net/gh/Pawdroid/Free-servers@main/sub",
    ]),
]

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def fetch_text(url, timeout=25):
    return urllib.request.urlopen(urllib.request.Request(url, headers=_UA),
                                  timeout=timeout).read().decode("utf-8", "replace")


def fetch_free_nodes(log=None):
    """依次尝试各源/镜像，返回 (objs, 报告)"""
    objs, report = [], []
    for name, urls in SOURCE_LIST:
        done = False
        for u in urls:
            try:
                txt = fetch_text(u)
            except Exception as e:
                if log:
                    log(f"  镜像失败 {u.split('//')[1][:40]} — {type(e).__name__}")
                continue
            got = parse_subscription(txt)
            if got:
                objs.extend(got)
                report.append((name, len(got)))
                if log:
                    log(f"  {name}: 抓到 {len(got)} 个节点")
                done = True
                break
        if not done:
            report.append((name, 0))
    return objs, report


# ---------------------------------------------------------------- 批量测速
def build_batch_config(nodes, clash_port=9099, listen_port=7899, dns_tag=None):
    outbounds = []
    for i, n in enumerate(nodes):
        ob = {k: v for k, v in n.items() if not k.startswith("_")}
        ob["tag"] = f"n{i}"
        outbounds.append(ob)
    outbounds += [{"type": "direct", "tag": "direct"}, {"type": "block", "tag": "block"}]
    cfg = {
        "log": {"level": "warn", "timestamp": False},
        "dns": {
            "servers": [{"tag": "dns-local", "type": "udp", "server": "223.5.5.5"}],
            "final": "dns-local",
        },
        "inbounds": [{"type": "mixed", "tag": "mixed-in", "listen": "127.0.0.1",
                      "listen_port": listen_port}],
        "outbounds": outbounds,
        "route": {"rules": [], "final": "n0", "auto_detect_interface": True,
                  "default_domain_resolver": "dns-local"},
        "experimental": {"clash_api": {"external_controller": f"127.0.0.1:{clash_port}"}},
    }
    return cfg


def batch_test(nodes, clash_port=9099, listen_port=7899, timeout_ms=5000,
               concurrency=12, on_result=None):
    """一次启动内核，并发测所有节点的真实延迟。返回 {index: delay_ms or None}"""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    if not nodes:
        return {}
    cfg = build_batch_config(nodes, clash_port, listen_port)
    path = os.path.join(DATA, "_bench.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)

    kernel = Kernel()
    kernel.log_path = os.path.join(LOGS, "bench.log")
    kernel.start(path)
    try:
        deadline = time.time() + 15
        while time.time() < deadline and not kernel.port_busy(clash_port):
            if kernel.proc.poll() is not None:
                break
            time.sleep(0.2)
        if not kernel.port_busy(clash_port):
            return {}

        results = {}

        def one(i):
            d, _ = test_delay(f"n{i}", {"clash_port": clash_port},
                              url="http://www.gstatic.com/generate_204", timeout=timeout_ms)
            results[i] = d
            if on_result:
                on_result(i, d)

        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
            list(ex.map(one, range(len(nodes))))
        return results
    finally:
        kernel.stop()
        try:
            os.remove(path)
        except Exception:
            pass


class ProbeUnavailable(Exception):
    """检测服务本身挂了（5xx / 超时），不代表节点有问题"""


def local_ip_via_proxy(port=7890):
    """用本地代理请求出口 IP。返回 (dict, err)。
    err 是 ProbeUnavailable 时调用方不该判定节点失效 —— 换一家服务再试就是了。"""
    proxy = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy}))

    last = ""
    for url in ("http://ip-api.com/json/?fields=query,country,isp",
                "http://ip-api.com/json/?fields=query,country,isp&lang=zh-CN",
                "https://ipinfo.io/json",
                "http://ifconfig.me/ip"):
        try:
            with opener.open(url, timeout=10) as r:
                body = r.read().decode("utf-8", "replace")
            body = body.strip()
            if body.startswith("{"):
                j = json.loads(body)
                q = j.get("query") or j.get("ip") or ""
                if q:
                    return {"query": q,
                            "country": j.get("country") or j.get("country_name") or "?",
                            "isp": j.get("isp") or j.get("org") or "-"}, None
            elif re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", body):
                return {"query": body, "country": "?", "isp": "-"}, None
            last = f"{url.split('/')[2]} 返回异常"
        except urllib.error.HTTPError as e:
            # 5xx = 对方服务的问题，不是节点不通
            last = f"{url.split('/')[2]} HTTP {e.code}"
            continue
        except Exception as e:
            last = f"{url.split('/')[2]} {type(e).__name__}"
            continue
    return None, ProbeUnavailable(last or "检测服务均不可用")


# ---------------------------------------------------------------- 带宽测速
SPEED_HOST = "dl.google.com"
SPEED_PATH = "/linux/direct/google-chrome-stable_current_amd64.deb"
SPEED_BASE_PORT = 8300


def _download_kbs(port, seconds=4, host=SPEED_HOST, path=SPEED_PATH,
                  max_bytes=12 * 1024 * 1024):
    """走本地代理端口下载，返回 KB/s。
    用 urllib 标准代理协议（HTTPS 走 CONNECT），比手写 CONNECT 隧道稳：
    手写版经常被免费节点中途 reset，把能跑的节点测成 0。
    只读 max_bytes 就停 —— 免费节点流量金贵，测一次别把 151 MB 全下完，
    既拖时间又容易被服务端限速。"""
    proxy = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    req = urllib.request.Request(
        f"https://{host}{path}",
        headers={"User-Agent": "Mozilla/5.0", "Connection": "close"})
    total = 0
    first = 0.0
    last = 0.0
    finished = False
    try:
        with opener.open(req, timeout=max(6, seconds + 4)) as r:
            while True:
                d = r.read(65536)
                if not d:
                    finished = True
                    break
                t = time.time()
                if first == 0.0:
                    first = t
                total += len(d)
                last = t
                if total >= max_bytes:
                    finished = True
                    break
                if first and t - first > seconds:
                    break
    except Exception:
        pass
    if total < 65536 or first == 0.0:
        return 0.0
    if finished and total >= max_bytes and last > first:
        # 下满了 max_bytes 才算正常测完：用真实耗时
        dt = last - first
    elif finished and total >= 2 * 1024 * 1024 and last > first:
        dt = last - first
    elif finished:
        # 刚下几十 KB 就被对端掐了：别把这一小段的突发速度当带宽
        dt = max(seconds, time.time() - first, 0.001)
    else:
        dt = max(time.time() - first, 0.001)
    return total / 1024.0 / max(dt, 0.001)

def test_speed(nodes, seconds=4, threads=2, concurrency=3, on_result=None):
    """一次启动内核，对多个节点并发测带宽。返回 {索引: KB/s}"""
    if not nodes:
        return {}
    inbounds, ob, rules, tags = [], [], [], []
    for i, n in enumerate(nodes):
        port = SPEED_BASE_PORT + i
        inbounds.append({"type": "mixed", "tag": f"sp-in-{i}", "listen": "127.0.0.1",
                         "listen_port": port})
        o = {k: v for k, v in n.items() if not k.startswith("_")}
        o["tag"] = f"sp-{i}"
        ob.append(o)
        rules.append({"inbound": [f"sp-in-{i}"], "action": "route", "outbound": f"sp-{i}"})
        tags.append((i, port))
    cfg = {
        "log": {"level": "error"},
        "dns": {"servers": [{"tag": "dns-local", "type": "udp", "server": "223.5.5.5"}]},
        "inbounds": inbounds,
        "outbounds": ob + [{"type": "direct", "tag": "direct"}],
        "route": {"default_domain_resolver": "dns-local",
                  "rules": rules + [{"ip_is_private": True, "action": "route",
                                     "outbound": "direct"}]},
    }
    path = os.path.join(DATA, "speed_tmp.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    ok, msg = check_config(path)
    if not ok:
        os.remove(path)
        return {}

    logf = open(os.path.join(DATA, "speed.log"), "wb")
    proc = subprocess.Popen([CORE, "run", "-c", path], stdout=logf, stderr=logf,
                            cwd=os.path.join(ROOT, "core"),
                            creationflags=CREATE_NO_WINDOW)   # 不然实测带宽时会弹黑框
    results = {}
    try:
        deadline = time.time() + 8
        while time.time() < deadline:
            try:
                s = socket.create_connection(("127.0.0.1", SPEED_BASE_PORT), timeout=0.3)
                s.close()
                break
            except Exception:
                time.sleep(0.2)
        time.sleep(0.6)

        def one(i, port):
            v = 0.0
            for _ in range(threads):
                v += _download_kbs(port, seconds)
            kb = v / max(1, threads)
            results[i] = kb
            if on_result:
                on_result(i, kb)

        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
            list(ex.map(lambda t: one(*t), tags))
        return dict(results)
    finally:
        try:
            proc.kill()
        except Exception:
            pass
        logf.close()
        subprocess.run(["taskkill", "/F", "/IM", "sing-box.exe"],
                       capture_output=True, creationflags=CREATE_NO_WINDOW)
        try:
            os.remove(path)
        except Exception:
            pass


# ---------------------------------------------------------------- 开机自启
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_enabled(app_name="Cloudisle"):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            v, _ = winreg.QueryValueEx(k, app_name)
            return bool(str(v).strip())
    except Exception:
        return False


def set_autostart(enable, cmd="", app_name="Cloudisle"):
    """写/删 HKCU Run 项，不需要管理员权限"""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
        if enable:
            winreg.SetValueEx(k, app_name, 0, winreg.REG_SZ, cmd)
            return True
        try:
            winreg.DeleteValue(k, app_name)
        except FileNotFoundError:
            pass
    return True
