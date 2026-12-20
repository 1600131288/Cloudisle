# -*- coding: utf-8 -*-
"""
云屿 / Cloudisle —— 免费节点一键连 (sing-box 客户端)
D:\\Cloudisle\\app.py
"""
import ctypes
import json
import os
import queue
import subprocess
import sys
import re
import random
import threading
import time
import tkinter as tk
import webbrowser
import urllib.request
import tkinter.font as tkfont
from tkinter import ttk, simpledialog, filedialog

HERE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
sys.path.insert(0, HERE)


def _asset_file(name):
    """图标等资源：兼容 assets/ 与 PyInstaller 的 _internal/assets/"""
    roots = [HERE, os.path.join(HERE, "_internal"), getattr(sys, "_MEIPASS", "") or ""]
    for root in roots:
        p = os.path.join(root, "assets", name)
        if os.path.exists(p):
            return p
    return os.path.join(HERE, "assets", name)


def set_window_icon(win):
    """设置标题栏/任务栏图标，并保留多尺寸引用避免被 GC。"""
    ico = _asset_file("icon.ico")
    try:
        if os.path.exists(ico):
            win.iconbitmap(default=ico)
    except Exception:
        pass
    try:
        from PIL import Image, ImageTk
        png = _asset_file("icon.png")
        if os.path.exists(png):
            base = Image.open(png).convert("RGBA")
            keep = []
            for n in (16, 24, 32, 48, 64):
                im = base.resize((n, n), Image.LANCZOS)
                keep.append(ImageTk.PhotoImage(im))
            win._win_icons = keep
            win.iconphoto(True, *keep)
    except Exception:
        pass


import i18n
from i18n import T
import feiyu_core as F
import cloud_extras as X
try:
    from tray import Tray
except Exception:  # 托盘组件缺失时退回任务栏最小化
    Tray = None

APP_VERSION = "1.9.13"
MIN_SPEED_MB = 0.5   # 实测低于这个值就自动换下一个候选
GITHUB_REPO = "1600131288/Cloudisle"
UPDATE_API = "https://api.github.com/repos/" + GITHUB_REPO + "/releases/latest"
UPDATE_PAGE = "https://github.com/" + GITHUB_REPO + "/releases"
# 更新源：空串 = GitHub 直连，其余是加速镜像（前缀式拼接）
# 实测（国内家宽）：直连 10~12s 可通；gh-proxy.com 可代理 api 与 release 文件；
# ghfast.top 对 api 返 403、对文件 SSL 握手失败；其余候选域名连接被拒。
# 顺序有讲究：国内直连 GitHub 拉 100MB+ 基本必挂，镜像放前面先试，
# 直连留最后当兜底（海外用户或镜像全挂时还能走）。
MIRRORS = ["https://gh-proxy.com/", ""]


def _proxy_matches_local(port=None):
    """系统代理是否正指向本程序的本地端口"""
    try:
        on, srv = F.get_system_proxy()
        if not on:
            return False
        srv = (srv or "").strip().lower()
        ports = {int(port or F.load_settings().get("mixed_port", 7890)), 7890}
        for p in ports:
            if srv in (f"127.0.0.1:{p}", f"localhost:{p}"):
                return True
    except Exception:
        pass
    return False


def _proxy_watchdog(pid):
    """独立守候进程：主程序被强杀/崩溃时，自动关掉残留系统代理并清理孤儿内核。"""
    try:
        import ctypes.wintypes as wt
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wt.HANDLE
        k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        h = k32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if h:
            k32.WaitForSingleObject(h, 0xFFFFFFFF)
            k32.CloseHandle(h)
    except Exception:
        pass
    try:
        pf = os.path.join(F.DATA, "app.pid")
        if os.path.exists(pf):
            cur = open(pf, encoding="utf-8").read().strip()
            if cur and cur != str(pid):
                return  # 新实例已经接手
    except Exception:
        pass
    if _proxy_matches_local():
        try:
            F.set_system_proxy(enable=False)
        except Exception:
            pass
        try:
            subprocess.run(["taskkill", "/F", "/IM", "sing-box.exe"],
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           timeout=5)
        except Exception:
            pass


def _start_proxy_watchdog():
    """启动独立守候进程；主程序退出（包括被强杀）后由它兜底清理代理。"""
    try:
        if "--proxy-watchdog" in sys.argv:
            return
        pf = os.path.join(F.DATA, "app.pid")
        os.makedirs(F.DATA, exist_ok=True)
        with open(pf, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--proxy-watchdog", str(os.getpid())]
        else:
            cmd = [sys.executable, os.path.join(HERE, "app.py"),
                   "--proxy-watchdog", str(os.getpid())]
        subprocess.Popen(cmd, cwd=HERE, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


def _ver_tuple(v):
    out = []
    for part in re.split(r"[.\-+_]", str(v).strip().lstrip("vV")):
        m = re.match(r"\d+", part)
        out.append(int(m.group()) if m else 0)
    return tuple(out)


def is_newer(remote, local):
    return _ver_tuple(remote) > _ver_tuple(local)


def _opener(use_proxy):
    if use_proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler())
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(url, timeout=15):
    last = None
    for use_proxy in (True, False):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Cloudisle/" + APP_VERSION,
                "Accept": "application/vnd.github+json"})
            with _opener(use_proxy).open(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as exc:
            last = exc
    raise last


def http_json_multi(path, timeout=12, mirrors=None, should_stop=None):
    """并发请求直连与各镜像，返回最先成功的一个 (data, 源名)。

    并发而不是串行：直连单次要 10s 以上，串行会让人等两个来回。
    mirrors 为 None 时用全局 MIRRORS（直连 + 全部镜像）。
    """
    bases = list(MIRRORS) if mirrors is None else list(mirrors)
    box, lock = [], threading.Lock()

    def _one(base):
        try:
            req = urllib.request.Request(base + path, headers={
                "User-Agent": "Cloudisle/" + APP_VERSION,
                "Accept": "application/vnd.github+json"})
            with _opener(True).open(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            with lock:
                box.append((base, data))
        except Exception:
            pass

    for base in bases:
        threading.Thread(target=_one, args=(base,), daemon=True).start()
    deadline = time.time() + timeout + 2
    while time.time() < deadline and not box:
        if should_stop is not None and should_stop():
            raise IOError("更新已取消")
        time.sleep(0.1)
    if box:
        base, data = box[0]
        return data, (base or "GitHub 直连")
    raise IOError("GitHub 与镜像均无法连接")

# ------------------------------------------------------------------ 配色
try:
    import ui_kit as uk
    BG, CARD, CARD2, CARD3, BORDER = uk.BG, uk.CARD, uk.CARD2, uk.CARD3, uk.BORDER
    ACCENT, FG, DIM = uk.ACCENT, uk.FG, uk.DIM
    OKC, WARNC, BADC = uk.OKC, uk.WARNC, uk.BADC
    messagebox = uk.MB

    PANEL, PANEL2 = uk.CARD, uk.CARD2
except Exception:
    uk = None
    BG = "#0b0e14"
    PANEL = "#12161f"
    PANEL2 = "#1a2029"
    ACCENT = "#4d9fff"
    OKC = "#3ddc97"
    WARNC = "#f5b942"
    BADC = "#f06a6a"
    FG = "#e9edf5"
    DIM = "#8a94a8"

RESTART_TIP = (
    "关掉内核和系统代理，然后自动重新打开。当前连接会断，两秒就回来。\n\n"
    "下面这些情况重启一下就好：\n"
    "· 连上了但网页打不开，别的软件也没网\n"
    "· 日志卡着不动，内核假死\n"
    "· 节点列表显示不对、点不动\n"
    "· 关软件时被强杀，系统代理残留导致全机断网\n"
    "· 刚改完设置（TUN、端口），想让它立刻生效\n"
    "· 抓完新节点，想让列表重新排一遍\n\n"
    "现在重启？"
)

TUN_TIP = (
    "不开 TUN：只有浏览器、下载器这类会读系统代理的软件能出去，\n"
    "游戏、Steam、命令行、部分软件照样直连。\n\n"
    "开了 TUN：装一张虚拟网卡，整台电脑的流量都走加速器，\n"
    "游戏也能加速。第一次开需要管理员权限，会弹一次 UAC。\n\n"
    "副作用：内核没跑起来的时候会短暂断网，把 TUN 关掉就恢复。\n"
    "平时上网用不着它，打游戏卡才需要开。"
)


PRIORITY = {"vless": 0, "hysteria2": 1, "tuic": 2, "trojan": 3, "vmess": 4, "shadowsocks": 5, "socks": 8, "http": 9}


def proto_rank(n):
    return PRIORITY.get(n.get("type", ""), 7)


class App:
    def __init__(self, root):
        self.root = root
        self.kernel = F.Kernel()
        self.settings = F.load_settings()
        i18n.set_lang(self.settings.get("lang") or i18n.detect())
        self.nodes = F.load_nodes()
        # 高速节点排前面：历史实测带宽降序
        self.nodes.sort(key=lambda n: -(n.get("_speed") or 0))
        self.delays = {}
        self._keep_sel = False
        self.speeds = {}
        self.fallback = []
        self._slow_switches = 0
        self._speed_job = None
        self.kernel_busy = False
        self.connected = False
        self._smart_tried = set()    # 智能连接已经抽检过的节点索引
        self._alive_job = None       # 探活定时器
        self._fail_streak = 0        # 连续探活失败次数
        self._ban = {}               # 失效节点 -> 拉黑时间（免费节点同一批一起死，不拉黑会反复选中）
        self.current_idx = None
        self.busy = False
        self._conn_busy = False
        self._conn_gen = 0
        self.q = queue.Queue()
        self._busy_update = False
        self._cancel_update = False
        self.tray = None
        self.latency_history = []      # [(timestamp, delay_ms or 0)]
        self.traffic = {"up_speed": 0, "down_speed": 0, "upload": 0, "download": 0}
        self.traffic_history = []
        self.traffic_monitor = None
        self.pac_server = None
        self.mini_panel = None
        self._toolbox = None
        self._want_connected = False
        self._heal_busy = False
        self._last_heal = 0.0
        self._sub_updating = False
        self._hotkeys_started = False
        self.var_dl_progress = tk.DoubleVar(value=0)
        self._node_detail_win = None
        self._bg_busy = False
        self._last_bg_inspect = 0.0

        root.title(T("云屿"))
        w, h = 1120, 820
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{(sw - w)//2}+{max(0, (sh - h)//2 - 20)}")
        root.minsize(900, 650)
        root.configure(bg=BG)
        self._setup_style()
        self._build()
        self._log(T("内核: {}  内核路径: {}").format("sing-box " + (getattr(F, "KERNEL_VER", "") or "1.14.9"), "core\\sing-box.exe"))
        self._log(T("节点库: {} 个节点").format(len(self.nodes)))
        if not F.is_admin():
            self._log("提示: 当前非管理员，TUN 模式不可用（普通模式够用）")
        self.refresh_tree()
        for _d in (80, 300, 900):
            self.root.after(_d, lambda: uk.dark_titlebar(self.root))
        self.root.bind("<Map>", lambda e: uk.dark_titlebar(self.root))
        self._fix_stale_proxy()
        self._bind_shortcuts()
        self._start_global_hotkeys()
        self.traffic_monitor = X.TrafficMonitor(
            self.q, lambda: int(self.settings.get("clash_port", 9090) or 9090))
        self.traffic_monitor.start()
        self._sync_pac_server()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(200, self._drain)
        self.root.after(3000, self._auto_refresh_nodes)
        self.root.after(900, self._auto_start_connect)
        self.root.after(60000, self._sub_tick)
        self.root.after(60000, self._bg_inspect_tick)
        self.root.after(8000, self._heal_tick)
        self.root.after(6000, lambda: threading.Thread(
            target=self._check_update_worker, args=(False,), daemon=True).start())
        # 恢复上次选择
        cur = self.settings.get("current")
        if cur:
            for i, n in enumerate(self.nodes):
                if n.get("_id") == cur:
                    self.tree.selection_set(self.tree.get_children()[i])
                    self.tree.see(self.tree.get_children()[i])
                    break

    # -------------------------------------------------------------- 新功能：自动连接 / 自愈 / 订阅定时 / 全局热键 / 稳定性
    def _start_global_hotkeys(self):
        if getattr(self, "_hotkeys_started", False):
            return
        self._hotkeys_started = True
        self._hotkey_tid = 0
        self._hotkey_got = []

        def work():
            got = []
            try:
                from ctypes import wintypes
                u = ctypes.windll.user32
                mods = 0x0002 | 0x0004          # Ctrl + Shift
                table = {1: 0x43, 2: 0x44, 3: 0x48, 4: 0x4D, 5: 0x54, 6: 0x4E}  # C D H M T N
                for hid, vk in table.items():
                    if u.RegisterHotKey(None, hid, mods, vk):
                        got.append(hid)
                self._hotkey_got = got
                self._hotkey_tid = ctypes.windll.kernel32.GetCurrentThreadId()
                self.q.put(("hotkey_status", tuple(got)))
                msg = wintypes.MSG()
                while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == 0x0312 and int(msg.wParam) in got:
                        try:
                            self.q.put(("hotkey", int(msg.wParam)))
                        except Exception:
                            pass
            except Exception as e:
                try:
                    self.q.put(("log", (T("全局快捷键监听启动失败: ") + str(e), "warn")))
                except Exception:
                    pass
            finally:
                try:
                    for hid in got:
                        ctypes.windll.user32.UnregisterHotKey(None, hid)
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def _auto_start_connect(self):
        if not self.settings.get("auto_connect", False):
            return
        if self.connected or self.busy:
            return
        cur = self.settings.get("current")
        for i, n in enumerate(self.nodes):
            if cur and n.get("_id") == cur:
                self._log("启动自动连接上次节点…", "hl")
                self._want_connected = True
                self._connect_idx(i)
                return
        self._log("启动自动智能连接…", "hl")
        self._want_connected = True
        self.on_smart(auto=True)

    def _sub_tick(self):
        try:
            self.root.after(60000, self._sub_tick)
        except Exception:
            return
        if not self.settings.get("auto_update_subs", False):
            return
        if getattr(self, "_sub_updating", False):
            return
        try:
            due = [s for s in X.load_subs() if X.sub_is_due(s, self.settings)]
        except Exception:
            due = []
        if not due:
            return
        self._sub_updating = True

        def work():
            nok = 0
            try:
                nodes = F.load_nodes()
                for rec in due:
                    try:
                        # 传入当前节点列表：import_subscription 会继承旧标记并原地改 nodes，
                        # 不传的话它自己 load_nodes() 改完没人保存，等于白更新。
                        X.import_subscription(rec.get("url", ""), rec.get("name", ""), nodes)
                        F.save_nodes(nodes)
                        nok += 1
                        self.q.put(("log", (T("自动更新订阅完成: ") + rec.get("name", ""), "ok")))
                    except Exception as e:
                        self.q.put(("log", (T("自动更新订阅失败: ") + rec.get("name", "") + " — " + str(e), "warn")))
            finally:
                self.q.put(("subs_done", nok))
        threading.Thread(target=work, daemon=True).start()

    def _heal_tick(self):
        try:
            self.root.after(8000, self._heal_tick)
        except Exception:
            return
        if not self.settings.get("auto_heal", True):
            return
        if self.busy or self.connected or not getattr(self, "_want_connected", False):
            return
        if getattr(self, "_heal_busy", False) or time.time() - getattr(self, "_last_heal", 0) < 20:
            return
        self._heal_busy = True
        self._last_heal = time.time()

        def work():
            ok = False
            try:
                st, _ = X._probe_direct(timeout=2)
                ok = bool(st)
            except Exception:
                ok = False
            finally:
                self._heal_busy = False
            if ok and getattr(self, "_want_connected", False) and not self.connected and not self.busy:
                self.q.put(("heal", None))
        threading.Thread(target=work, daemon=True).start()

    def _on_filter_change(self):
        try:
            rv = self.var_region.get()
            self.settings["filter_region"] = self._region_codes[self._region_labels.index(rv)] if rv in self._region_labels else "all"
            pv = self.var_proto.get()
            self.settings["filter_proto"] = self._proto_codes[self._proto_labels.index(pv)] if pv in self._proto_labels else "all"
            dv = self.var_delay.get()
            self.settings["filter_delay"] = self._delay_codes[self._delay_labels.index(dv)] if dv in self._delay_labels else "all"
            F.save_settings(self.settings)
        except Exception:
            pass
        self.refresh_tree()

    def _touch_stats(self, idx, ok=None, delay=None, speed=None, conn_ok=None):
        if idx is None or not (0 <= idx < len(self.nodes)):
            return
        n = self.nodes[idx]
        st = n.get("_stats") if isinstance(n.get("_stats"), dict) else {}
        now = time.time()
        if ok is not None:
            st["ok"] = int(st.get("ok", 0)) + (1 if ok else 0)
            st["fail"] = int(st.get("fail", 0)) + (0 if ok else 1)
            if ok:
                st["consecutive_fail"] = 0
                st["last_ok"] = now
                st.pop("cooldown_until", None)
            else:
                cf = int(st.get("consecutive_fail", 0)) + 1
                st["consecutive_fail"] = cf
                st["last_fail"] = now
                if cf >= 2:
                    # 连续失败冷却：2 次失败冷却 10 分钟，每多一次多 5 分钟，最多 1 小时
                    st["cooldown_until"] = now + min(3600, 300 + cf * 300)
        if delay is not None:
            delay = max(0.0, float(delay))
            st["delay_sum"] = float(st.get("delay_sum", 0)) + delay
            st["delay_n"] = int(st.get("delay_n", 0)) + 1
            prev = st.get("last_delay")
            if prev:
                st["jitter_sum"] = float(st.get("jitter_sum", 0)) + abs(delay - float(prev))
                st["jitter_n"] = int(st.get("jitter_n", 0)) + 1
            st["last_delay"] = delay
        if speed is not None:
            arr = st.get("speeds") or []
            arr.append(round(float(speed), 2))
            st["speeds"] = arr[-20:]
        n["_stats"] = st
        n["_score"] = round(self._stability_of(n), 3)

    def _stability_of(self, n):
        st = n.get("_stats") if isinstance(n.get("_stats"), dict) else {}
        ok = int(st.get("ok", 0))
        fail = int(st.get("fail", 0))
        total = ok + fail
        rate = ok / total if total else (1.0 if (n.get("_speed") or 0) > 0 else 0.5)
        dn = int(st.get("delay_n", 0))
        avgd = (float(st.get("delay_sum", 0)) / dn) if dn else float(n.get("_delay") or 600)
        jit = (float(st.get("jitter_sum", 0)) / max(1, int(st.get("jitter_n", 0)))) if st.get("jitter_n") else 0.0
        speeds = st.get("speeds") or ([n.get("_speed")] if n.get("_speed") else [])
        avgsp = sum(speeds) / len(speeds) if speeds else float(n.get("_speed") or 0)
        lat_score = max(0.0, 1.0 - min(float(avgd), 2500.0) / 2500.0)
        jit_score = max(0.0, 1.0 - min(float(jit), 800.0) / 800.0)
        sp_score = min(1.0, float(avgsp) / 20.0)
        cf = int(st.get("consecutive_fail", 0) or 0)
        last_ok = float(st.get("last_ok", 0) or 0)
        last_fail = float(st.get("last_fail", 0) or 0)
        rec_score = 1.0 if last_ok >= last_fail else 0.25
        cooling = float(st.get("cooldown_until", 0) or 0) > time.time()
        if cooling:
            rate *= 0.5
        score = 0.30 * rate + 0.22 * lat_score + 0.10 * jit_score + 0.28 * sp_score + 0.10 * rec_score
        return max(0.0, min(1.0, score * (0.80 ** min(cf, 6))))

    def _is_cooling(self, idx):
        if idx is None or not (0 <= idx < len(self.nodes)):
            return False
        st = self.nodes[idx].get("_stats")
        return isinstance(st, dict) and float(st.get("cooldown_until", 0) or 0) > time.time()

    def _stratified_pick(self, candidates, k):
        """按来源分层抽样：高命中源权重更大，同时保证每个源都有机会。"""
        if len(candidates) <= k:
            return list(candidates)
        groups = {}
        for i in candidates:
            n = self.nodes[i]
            src = str(n.get("_source") or n.get("_sub_name") or "unknown")
            groups.setdefault(src, []).append(i)
        weights = F.source_weights()
        srcs = list(groups.keys())
        scored = []
        for src in srcs:
            w = float(weights.get(src, 1.0))
            scored.append(w * (len(groups[src]) ** 0.5) * random.uniform(0.8, 1.2))
        total = sum(scored) or 1.0
        picks = []
        for src, sc in zip(srcs, scored):
            arr = groups[src]
            random.shuffle(arr)
            quota = max(1, int(round(k * sc / total))) if k >= len(srcs) else int(round(k * sc / total))
            picks.extend(arr[:min(quota, len(arr))])
        chosen = set(picks)
        rest = [i for arr in groups.values() for i in arr if i not in chosen]
        random.shuffle(rest)
        while len(picks) < k and rest:
            picks.append(rest.pop())
        random.shuffle(picks)
        return picks[:k]

    # -------------------------------------------------------------- 样式
    def _setup_style(self):
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL2)
        st.configure("TFrame", background=BG)
        st.configure("Card.TFrame", background=PANEL)
        st.configure("TLabel", background=BG, foreground=FG, font=("微软雅黑", 10))
        st.configure("Dim.TLabel", background=BG, foreground=DIM, font=("微软雅黑", 9))
        st.configure("Title.TLabel", background=BG, foreground=FG, font=("微软雅黑", 15, "bold"))
        st.configure("State.TLabel", background=BG, foreground=DIM, font=("微软雅黑", 10))
        st.configure("TButton", background=PANEL2, foreground=FG, borderwidth=0,
                     focusthickness=0, padding=(12, 7), font=("微软雅黑", 10))
        st.map("TButton",
               background=[("active", "#2a303d"), ("disabled", "#141821")],
               foreground=[("disabled", "#555b6b")])
        st.configure("Accent.TButton", background=ACCENT, foreground="#06121f",
                     font=("微软雅黑", 10, "bold"), padding=(14, 7))
        st.map("Accent.TButton", background=[("active", "#6bbcff"), ("disabled", "#2c4059")],
               foreground=[("disabled", "#4a5a70")])
        st.configure("Danger.TButton", background="#3a1d24", foreground="#ff8a99")
        st.map("Danger.TButton", background=[("active", "#55262f")])
        st.configure("TEntry", fieldbackground=PANEL2, foreground=FG, insertcolor=FG,
                     borderwidth=0, padding=8)
        st.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2,
                     foreground=FG, arrowcolor=FG, borderwidth=1, padding=4)
        st.map("TCombobox", fieldbackground=[("readonly", PANEL2)],
               foreground=[("readonly", FG)],
               selectbackground=[("readonly", PANEL2)],
               selectforeground=[("readonly", FG)])
        st.configure("TCheckbutton", background=BG, foreground=FG, font=("微软雅黑", 10),
                     focuscolor=BG)
        st.map("TCheckbutton", background=[("active", BG), ("focus", BG)],
               foreground=[("active", FG), ("focus", FG)])
        st.configure("TRadiobutton", background=BG, foreground=FG, font=("微软雅黑", 10),
                     focuscolor=BG)
        st.map("TRadiobutton", background=[("active", BG), ("focus", BG)],
               foreground=[("active", FG), ("focus", FG), ("selected", FG)])
        st.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=FG,
                     rowheight=31, borderwidth=0, relief="flat",
                     bordercolor=CARD, lightcolor=CARD, darkcolor=CARD,
                     font=("微软雅黑", 9))
        st.configure("Treeview.Heading", background=PANEL2, foreground="#9aa6bd",
                     font=("微软雅黑", 9, "bold"), relief="flat", padding=(8, 8))
        st.map("Treeview.Heading", background=[("active", CARD3)], foreground=[("active", FG)])
        st.map("Treeview", background=[("selected", "#1d3550")],
               foreground=[("selected", "#dceaff")])
        st.configure("Vertical.TScrollbar", background=CARD3, troughcolor=CARD,
                     bordercolor=CARD, darkcolor=CARD3, lightcolor=CARD3,
                     arrowcolor="#5c6577", borderwidth=0, width=8,
                     arrowsize=11, relief="flat")
        st.map("Vertical.TScrollbar",
               background=[("active", "#39455a"), ("pressed", "#45516a")],
               arrowcolor=[("active", "#8a94a8")])
        st.configure("Horizontal.TScrollbar", background=CARD3, troughcolor=CARD,
                     bordercolor=CARD, darkcolor=CARD3, lightcolor=CARD3,
                     arrowcolor="#5c6577", borderwidth=0, arrowsize=11, relief="flat")
        st.configure("TEntry", fieldbackground=PANEL2, foreground=FG, insertcolor=FG,
                     bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                     borderwidth=1, padding=8, relief="flat")

    # -------------------------------------------------------------- 布局
    def _build(self):
        root = self.root
        top = ttk.Frame(root, padding=(18, 14, 18, 6))
        top.pack(fill="x")
        ttk.Label(top, text=T("云屿"), style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="   " + T("免费节点 · 一键连"), style="Dim.TLabel").pack(side="left", pady=(6, 0))
        ttk.Label(top, text="v" + APP_VERSION, style="Dim.TLabel").pack(
            side="left", pady=(8, 0), padx=(10, 0))
        uk.MB.root = self.root
        self.pill_state = uk.Pill(top, "未连接", DIM, parent_bg=BG)
        self.pill_state.pack(side="right", padx=(10, 0))
        self.lbl_state = self.pill_state
        # 重启/更新/取消更新收进“更多”菜单，顶部只保留高频入口
        self.btn_cancel_update = uk.Btn(top, "取消更新", self.on_cancel_update,
                                        kind="ghost", height=30)
        self.btn_cancel_update.configure(state="disabled")
        self.btn_update = uk.Btn(top, "检查更新", self.on_check_update, kind="ghost", height=30)
        self.btn_install_ready = uk.Btn(top, "安装更新", self._install_ready_update,
                                        kind="primary", height=30)
        self._ready_update_path = None
        self._ready_update_tag = ""
        self.btn_more = uk.Btn(top, "更多 ▾", self._open_more_menu, kind="ghost", height=30)
        self.btn_more.pack(side="right", padx=(0, 4))
        uk.Btn(top, "设置", self._open_settings, kind="ghost", height=30).pack(side="right", padx=(0, 4))
        uk.Btn(top, "工具箱", self._open_toolbox, kind="ghost", height=30).pack(side="right", padx=(0, 4))
        uk.Btn(top, "迷你面板", self._toggle_mini, kind="ghost", height=30).pack(side="right", padx=(0, 4))
        self.btn_star = uk.Btn(top, T("★ 给个 Star"), self._open_star,
                               kind="star", height=30, font=("微软雅黑", 9))
        self.btn_star.pack(side="right")

        sub = ttk.Frame(root, padding=(18, 0, 18, 8))
        sub.pack(fill="x")
        self.var_sub = tk.StringVar()
        self.ent_sub = ttk.Entry(sub, textvariable=self.var_sub)
        self.ent_sub.pack(side="left", fill="x", expand=True)
        self.ent_sub.insert(0, "")
        uk.Btn(sub, "导入订阅", self.on_import_sub, kind="secondary").pack(side="left", padx=(8, 0))
        uk.Btn(sub, "粘贴节点", self.on_paste, kind="secondary").pack(side="left", padx=(6, 0))
        uk.Btn(sub, "获取免费节点", self.on_fetch_free, kind="primary").pack(side="left", padx=(6, 0))
        self.pb_update = tk.Canvas(sub, width=250, height=24, bg=BG,
                                   highlightthickness=0)
        self.pb_update._shown = False
        self.pb_update.bind("<Configure>", lambda e: self._draw_dl_bar())

        filt = ttk.Frame(root, padding=(18, 0, 18, 6))
        filt.pack(fill="x")
        ttk.Label(filt, text=T("搜索"), style="Dim.TLabel").pack(side="left")
        self.var_search = tk.StringVar()
        self.ent_search = ttk.Entry(filt, textvariable=self.var_search, width=14)
        self.ent_search.pack(side="left", padx=(6, 4))
        uk.Btn(filt, "×", self._clear_search, kind="ghost", width=24, height=24,
               radius=12, parent_bg=BG).pack(side="left", padx=(0, 8))
        self.var_search.trace_add("write", lambda *a: self.refresh_tree())
        self._filter_labels = [T("全部"), T("收藏"), T("置顶"), T("已测可用"), T("失效")]
        self._filter_codes = ["all", "fav", "pin", "ok", "bad"]
        self.var_filter = tk.StringVar(value=self._filter_labels[0])
        ttk.Label(filt, text=T("状态"), style="Dim.TLabel").pack(side="left", padx=(0, 4))
        self.dd_filter = uk.Dropdown(filt, self._filter_labels, self.var_filter,
                                     on_select=lambda _l: self.refresh_tree(), parent_bg=BG, width=92)
        self.dd_filter.pack(side="left")
        # 组合筛选：地区 / 协议 / 延迟（设置持久化）
        self._region_labels = [T("全部"), T("香港"), T("台湾"), T("日本"), T("新加坡"),
                               T("韩国"), T("美国"), T("欧洲"), T("其他")]
        self._region_codes = ["all", "hk", "tw", "jp", "sg", "kr", "us", "eu", "other"]
        rv = self.settings.get("filter_region") or "all"
        self.var_region = tk.StringVar(value=self._region_labels[self._region_codes.index(rv) if rv in self._region_codes else 0])
        self.dd_region = uk.Dropdown(filt, self._region_labels, self.var_region,
                                     on_select=lambda _l: self._on_filter_change(), parent_bg=BG, width=92)
        ttk.Label(filt, text=T("地区"), style="Dim.TLabel").pack(side="left", padx=(8, 4))
        self.dd_region.pack(side="left")
        self._proto_labels = [T("全部"), "VLESS", "VMess", "Trojan", "Shadowsocks", "Hysteria2", "TUIC", T("其他")]
        self._proto_codes = ["all", "vless", "vmess", "trojan", "shadowsocks", "hysteria2", "tuic", "other"]
        pv = self.settings.get("filter_proto") or "all"
        self.var_proto = tk.StringVar(value=self._proto_labels[self._proto_codes.index(pv) if pv in self._proto_codes else 0])
        self.dd_proto = uk.Dropdown(filt, self._proto_labels, self.var_proto,
                                    on_select=lambda _l: self._on_filter_change(), parent_bg=BG, width=108)
        ttk.Label(filt, text=T("协议"), style="Dim.TLabel").pack(side="left", padx=(4, 4))
        self.dd_proto.pack(side="left")
        self._delay_labels = [T("全部"), "<200ms", "<500ms", "<1000ms", T("已测可用"), T("失效")]
        self._delay_codes = ["all", "lt200", "lt500", "lt1000", "ok", "bad"]
        dv = self.settings.get("filter_delay") or "all"
        self.var_delay = tk.StringVar(value=self._delay_labels[self._delay_codes.index(dv) if dv in self._delay_codes else 0])
        self.dd_delay = uk.Dropdown(filt, self._delay_labels, self.var_delay,
                                    on_select=lambda _l: self._on_filter_change(), parent_bg=BG, width=92)
        ttk.Label(filt, text=T("延迟"), style="Dim.TLabel").pack(side="left", padx=(4, 4))
        self.dd_delay.pack(side="left")
        uk.Btn(filt, "订阅管理", lambda: self._open_toolbox("subs"), kind="secondary", height=30,
               pad=12, parent_bg=BG).pack(side="left", padx=(10, 0))
        uk.Btn(filt, "清理失效", self.on_clean_invalid, kind="ghost", height=30,
               pad=12, parent_bg=BG).pack(side="left", padx=(6, 0))
        ttk.Label(filt, text=T("绿=可用 · ×=失效 · 右键收藏/置顶"), style="Dim.TLabel").pack(side="right")

        mid = ttk.Frame(root, padding=(18, 0, 18, 0))
        mid.pack(fill="both", expand=True)
        wrap = tk.Frame(mid, bg=BORDER, highlightthickness=1, highlightbackground=BORDER)
        wrap.pack(fill="both", expand=True)

        cols = ("name", "proto", "server", "delay", "speed")
        self._cols = cols
        self._sort_col = None
        self._sort_rev = False
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="extended")
        heads = {"name": ("节点名", 380), "proto": ("协议", 100),
                 "server": ("服务器", 280), "delay": ("延迟", 80), "speed": ("实测", 90)}
        self._heads = heads
        for c in cols:
            t, w = heads[c]
            self.tree.heading(c, text=T(t), command=lambda cc=c: self.sort_by(cc))
            self.tree.column(c, width=w, minwidth=60, stretch=True,
                             anchor="w" if c in ("name", "server") else "center")
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview,
                           style="Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        vs.pack(side="right", fill="y")
        self.tree.tag_configure("even", background=CARD)
        self.tree.tag_configure("odd", background="#0f131b")
        self.tree.tag_configure("ok", foreground=OKC)
        self.tree.tag_configure("bad", foreground="#6b5460")
        self.tree.tag_configure("cur", background="#1d3550", foreground="#dceaff")
        self.tree.tag_configure("pin", foreground="#c79bff")
        self.tree.tag_configure("fav", foreground="#f5c542")
        try:
            self.tree.tag_raise("pin")
            self.tree.tag_raise("fav")
        except Exception:
            pass
        self.tree.bind("<Double-1>", lambda e: self.on_connect())
        self.tree.bind("<Button-3>", self.on_node_menu)

        bar = ttk.Frame(root, padding=(18, 10, 18, 4))
        bar.pack(fill="x")
        self.btn_smart = uk.Btn(bar, "智能连接", self.on_smart, kind="primary", height=34, pad=22)
        self.btn_smart.pack(side="left")
        self.btn_conn = uk.Btn(bar, "连接选中", self.on_connect, kind="secondary", height=34, pad=20)
        self.btn_conn.pack(side="left", padx=(8, 0))
        self.btn_disc = uk.Btn(bar, "断开", self.on_disconnect, kind="danger", height=34, pad=12)
        self.btn_disc.set_state("disabled")
        self.btn_disc.pack(side="left", padx=(6, 0))
        tk.Frame(bar, bg=BORDER, width=1, height=22).pack(side="left", padx=12)
        self.btn_test = uk.Btn(bar, "测延迟", self.on_test_one, kind="ghost", height=34, pad=14)
        self.btn_test.pack(side="left")
        self.btn_testall = uk.Btn(bar, "测速前50", self.on_test_batch, kind="ghost", height=34, pad=14)
        self.btn_testall.pack(side="left", padx=(4, 0))
        uk.Btn(bar, "清空节点", self.on_clear, kind="danger", height=34, pad=14).pack(side="right")

        opt = ttk.Frame(root, padding=(18, 2, 18, 6))
        opt.pack(fill="x")
        self.var_sysproxy = tk.BooleanVar(value=bool(self.settings.get("system_proxy", True)))
        self.var_tun = tk.BooleanVar(value=bool(self.settings.get("tun", False)))
        uk.Check(opt, "系统代理", self.var_sysproxy, command=self.on_toggle_proxy,
                 parent_bg=BG).pack(side="left")
        uk.Check(opt, "TUN 全机接管", self.var_tun, command=self.on_toggle_tun,
                 parent_bg=BG).pack(side="left", padx=(18, 0))
        uk.Btn(opt, "?", self.on_tun_help, kind="ghost", width=24, height=22, radius=11).pack(
            side="left", padx=(2, 0))
        self.var_auto = tk.BooleanVar(value=F.autostart_enabled())
        self.lbl_ip = ttk.Label(opt, text=T("出口: -"), style="Dim.TLabel")
        self.lbl_ip.pack(side="right")
        self.lbl_traffic = ttk.Label(opt, text=T("流量: —"), style="Dim.TLabel")
        self.lbl_traffic.pack(side="right", padx=(0, 14))

        logwrap = tk.Frame(root, bg=BG, padx=18, pady=0)
        logwrap.pack(fill="both", pady=(0, 8))
        self.logwrap = logwrap
        logbar = tk.Frame(logwrap, bg=BG)
        logbar.pack(fill="x", pady=(0, 4))
        ttk.Label(logbar, text=T("运行日志"), style="Dim.TLabel").pack(side="left")
        self.btn_log_toggle = uk.Btn(logbar, "收起日志", self._toggle_log, kind="ghost",
                                     height=22, pad=8, parent_bg=BG)
        self.btn_log_toggle.pack(side="right")
        uk.Btn(logbar, "清空", self._clear_log, kind="ghost", height=22, pad=8, parent_bg=BG).pack(side="right", padx=(0, 4))
        uk.Btn(logbar, "复制", self._copy_log, kind="ghost", height=22, pad=8, parent_bg=BG).pack(side="right", padx=(0, 4))
        uk.Btn(logbar, "A+", lambda: self._log_font(1), kind="ghost", height=22, pad=8, parent_bg=BG).pack(side="right", padx=(0, 4))
        uk.Btn(logbar, "A-", lambda: self._log_font(-1), kind="ghost", height=22, pad=8, parent_bg=BG).pack(side="right", padx=(0, 4))
        logcard = tk.Frame(logwrap, bg=BORDER, padx=1, pady=1)
        logcard.pack(fill="both", expand=True)
        self.logcard = logcard
        self._log_font_size = 9
        self._log_collapsed = False
        self.txt = tk.Text(logcard, height=8, bg="#0b0d12", fg="#9aa4b8", insertbackground=FG,
                           relief="flat", font=("Consolas", 9), wrap="word", padx=10, pady=8,
                           bd=0, highlightthickness=0, exportselection=False,
                           selectbackground="#1d3350", selectforeground="#dceaff",
                           inactiveselectbackground="#182a42")
        self.txt.pack(fill="both", expand=True)
        self.txt.configure(state="disabled", takefocus=0)
        # 日志区只读：禁掉鼠标选中与 Ctrl+A，避免拖出一片蓝
        for _ev in ("<Button-1>", "<Double-Button-1>", "<Triple-Button-1>",
                    "<B1-Motion>", "<Shift-Button-1>", "<Control-Button-1>",
                    "<Control-a>", "<Control-A>"):
            self.txt.bind(_ev, lambda e: "break")
        self.txt.tag_configure("time", foreground="#5f6b80")
        self.txt.tag_configure("info", foreground="#c7d0e0")
        self.txt.tag_configure("ok", foreground="#3ddc97")
        self.txt.tag_configure("err", foreground="#ff6b6b")
        self.txt.tag_configure("warn", foreground="#f5b942")
        self.txt.tag_configure("star", foreground="#f5c542")
        self.txt.tag_configure("hl", foreground="#58b4ff")
        self.txt.tag_configure("cfg", foreground="#c084fc")

        self.status = tk.Label(root, text=T("就绪"), bg=BG, fg=DIM,
                               font=("微软雅黑", 9), anchor="w", padx=18, pady=5)
        self.status.pack(fill="x", side="bottom")

    # -------------------------------------------------------------- 日志
    def _log(self, msg, tag=None):
        # 日志也要跟着界面语言走，T 查不到会原样返回，所以直接包一层没副作用
        self.q.put(("log", (T(msg), tag)))

    def _set_status(self, text):
        self.q.put(("status", T(text)))

    def _drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "tray_menu":
                    self._open_tray_menu()
                    continue
                if kind == "log":
                    msg, tag = payload
                    ts = time.strftime("%H:%M:%S")
                    self.txt.configure(state="normal")
                    self.txt.tag_remove("sel", "1.0", "end")
                    self.txt.insert("end", f"[{ts}] ", ("time",))
                    self.txt.insert("end", f"{msg}\n", (tag,) if tag else ("info",))
                    self.txt.see("end")
                    self.txt.tag_remove("sel", "1.0", "end")
                    self.txt.configure(state="disabled")
                elif kind == "status":
                    self.status.configure(text=payload)
                elif kind == "alive":
                    if isinstance(payload, (tuple, list)) and len(payload) >= 3:
                        d, a_idx, a_gen = payload
                    else:
                        d, a_idx, a_gen = (payload or 0), self.current_idx, getattr(self, "_conn_gen", 0)
                    if a_idx != self.current_idx or a_gen != getattr(self, "_conn_gen", 0):
                        continue
                    d = d or 0
                    self._touch_stats(self.current_idx, ok=bool(d), delay=d if d else None)
                    self.latency_history.append((time.time(), d or 0))
                    if len(self.latency_history) > 240:
                        del self.latency_history[:-240]
                    if d:
                        self._fail_streak = 0
                        if isinstance(self.current_idx, int) and 0 <= self.current_idx < len(self.nodes):
                            self.delays[self.current_idx] = d
                            self.nodes[self.current_idx]["_delay"] = d
                            self._update_row(self.current_idx)
                        self._log(T("节点恢复，延迟 {} ms").format(d), "ok")
                        self._refresh_pill(True)
                    else:
                        self._fail_streak += 1
                        self._log(T("当前节点探活失败（{}/2）").format(self._fail_streak), "warn")
                        if self._fail_streak >= 2:
                            self._fail_streak = 0
                            if self._alive_job:
                                try:
                                    self.root.after_cancel(self._alive_job)
                                except Exception:
                                    pass
                                self._alive_job = None
                            self._auto_switch()
                elif kind == "tree":
                    self.refresh_tree()
                elif kind == "delay":
                    idx, d = payload
                    self.delays[idx] = d
                    self._touch_stats(idx, ok=bool(d), delay=d if d else None)
                    if 0 <= idx < len(self.nodes):
                        if d:
                            self.nodes[idx]["_delay"] = d
                            self.nodes[idx].pop("_dead", None)
                        else:
                            self.nodes[idx]["_delay"] = 0
                            self.nodes[idx]["_dead"] = True
                    self._update_row(idx)
                    if idx == self.current_idx and self.connected:
                        self._refresh_pill(True)
                elif kind == "speed":
                    idx, kb = payload
                    mb = round(kb / 1024.0, 2)
                    old = self.nodes[idx].get("_speed") or 0
                    # 平滑：一次并发测速不打翻历史统计。
                    # 旧版测速算法会把快节点测成 0.0x MB/s，这俩差一个数量级时直接采信新值，
                    # 不然新测出的 60 MB/s 会被陈年 0.04 拖成 24，再拖一轮才回过味来。
                    if old <= 0 or (old < 0.5 <= mb):
                        self.nodes[idx]["_speed"] = mb
                    else:
                        self.nodes[idx]["_speed"] = round(old * 0.6 + mb * 0.4, 2)
                    self.speeds[idx] = mb
                    self._touch_stats(idx, speed=mb)
                    self._update_row(idx)
                elif kind == "state":
                    self._apply_state(*payload)
                elif kind == "ip":
                    self.lbl_ip.configure(text=T("出口: ") + payload)
                elif kind == "btn":
                    name, state = payload
                    getattr(self, name).configure(state=state)
                elif kind == "retry":
                    self.root.after(200, lambda ix=payload: self._connect_idx(ix))
                elif kind == "smart_retry":
                    self.root.after(600, lambda: self.on_smart(auto=True))
                elif kind == "traffic":
                    tr = payload or {}
                    self.traffic = tr
                    try:
                        self.traffic_history.append((time.time(),
                            (tr.get("down_speed") or 0) / 1048576.0,
                            (tr.get("up_speed") or 0) / 1048576.0))
                        if len(self.traffic_history) > 180:
                            self.traffic_history = self.traffic_history[-180:]
                    except Exception:
                        pass
                    try:
                        self.lbl_traffic.configure(text=T("流量: ↓{:.2f} MB/s ↑{:.2f} MB/s · 今日 {:.1f} MB").format(
                            (tr.get("down_speed") or 0) / 1048576.0,
                            (tr.get("up_speed") or 0) / 1048576.0,
                            ((tr.get("download") or 0) + (tr.get("upload") or 0)) / 1048576.0))
                    except Exception:
                        pass
                    self._update_tray_tip()
                elif kind == "speedcheck":
                    kb = payload or 0
                    mb = kb / 1024.0
                    if not self.connected:
                        pass
                    elif mb >= MIN_SPEED_MB:
                        self._log(T("当前节点实测 {:.2f} MB/s，正常").format(mb), "ok")
                    else:
                        self._log(T("当前节点实测 {:.2f} MB/s，低于阈值 {:.1f} MB/s，自动换下一个…").format(mb, MIN_SPEED_MB), "warn")
                        self._auto_switch_slow()
                elif kind == "update":
                    self._on_update_msg(payload)
                elif kind == "btntext":
                    txt = payload[0] if isinstance(payload, (tuple, list)) else payload
                    self._on_update_msg(("btntext", txt))
                elif kind == "dlprogress":
                    if isinstance(payload, (tuple, list)) and len(payload) >= 2:
                        self._set_dl_progress(payload[0], True, payload[1])
                    else:
                        self._set_dl_progress(payload, True)
                elif kind == "dlstatus":
                    self._set_status(payload)
                elif kind == "subs_done":
                    self._sub_updating = False
                    if payload:
                        self.nodes = F.load_nodes()
                        self.nodes.sort(key=lambda n: -(n.get("_speed") or 0))
                        self.delays.clear(); self.speeds.clear()
                        self.refresh_tree()
                        self._log(T("订阅自动更新完成，共 {} 个订阅").format(payload), "ok")
                elif kind == "nodes_reloaded":
                    self.nodes = F.load_nodes()
                    self.delays.clear(); self.speeds.clear()
                    self.refresh_tree()
                elif kind == "hotkey_status":
                    got_h = list(payload or ())
                    names = {1: "Ctrl+Shift+C", 2: "Ctrl+Shift+D", 3: "Ctrl+Shift+H", 4: "Ctrl+Shift+M",
                             5: "Ctrl+Shift+T", 6: "Ctrl+Shift+N"}
                    missing = [names[i] for i in names if i not in got_h]
                    if not got_h:
                        self._log(T("全局快捷键注册失败，可能被其他程序占用（不影响窗口内使用）"), "warn")
                    elif missing:
                        self._log(T("部分全局快捷键被占用：") + ", ".join(missing), "warn")
                    else:
                        self._log(T("全局快捷键已注册：Ctrl+Shift+C / D / H / M / T / N"), "ok")
                elif kind == "dns_warn":
                    try:
                        messagebox.showwarning(T("DNS 覆写保护"), T("订阅包含自定义 DNS，已启用 DNS 覆写保护，避免订阅篡改 DNS 设置。") + "\n" + str(payload or ""))
                    except Exception:
                        pass
                elif kind == "heal":
                    if self.busy or self.connected or not getattr(self, "_want_connected", False):
                        pass
                    else:
                        nxt = self.fallback.pop(0) if self.fallback else None
                        if nxt is not None and nxt < len(self.nodes):
                            self._log("检测到网络恢复，自动重连备用节点…", "hl")
                            self._connect_idx(nxt)
                        elif self.current_idx is not None and self.current_idx < len(self.nodes):
                            self._log("检测到网络恢复，自动重连当前节点…", "hl")
                            self._connect_idx(self.current_idx)
                        else:
                            self._log("检测到网络恢复，自动智能连接…", "hl")
                            self.on_smart(auto=True)
                elif kind == "bg_done":
                    try:
                        total, okn = payload
                        self._log(T("后台巡检完成：{} 个里 {} 个可用").format(total, okn), "hl")
                        self.q.put(("tree", None))
                    except Exception:
                        pass
                elif kind == "hotkey":
                    if payload == 1:
                        self.on_smart()
                    elif payload == 2:
                        self.on_disconnect()
                    elif payload == 3:
                        self._minimize_to_tray()
                    elif payload == 4:
                        self._toggle_mini()
                    elif payload == 5:
                        if self.connected:
                            self.on_test_one()
                        else:
                            self._log(T("先连接一个节点再测延迟"), "warn")
                    elif payload == 6:
                        self._cycle_node(1)
        except queue.Empty:
            pass
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            try:
                self.root.after(150, self._drain)
            except Exception:
                pass

    # -------------------------------------------------------------- 列表
    def _row_cells(self, idx):
        n = self.nodes[idx]
        d = self.delays.get(idx)
        dtxt = "—" if d is None else (f"{d} ms" if d else "×")
        # 只显示本次运行测到的速度；历史 _speed 仍用于智能连接排序，
        # 但不假装是刚测过的结果，避免“打开软件没测就显示满屏数据”。
        sp = self.speeds.get(idx)
        stxt = "—" if sp is None else (f"{sp:.2f} MB/s" if sp else "×")
        raw = n.get("_name", "")
        try:
            raw = i18n.localize_node(raw)
        except Exception:
            pass
        disp = raw[:44]
        if n.get("_fav"):
            disp = raw[:42].rstrip() + " ★"
        return (disp, n.get("type", ""),
                f"{n.get('server','')}:{n.get('server_port','')}", dtxt, stxt)

    def _filtered_indices(self):
        q = ""
        try:
            q = self.var_search.get().strip().lower()
        except Exception:
            pass
        tag_req, src_req, proto_req, qwords = [], [], [], []
        for tok in q.split():
            if tok.startswith("tag:"):
                if len(tok) > 4: tag_req.append(tok[4:])
            elif tok.startswith("source:"):
                if len(tok) > 7: src_req.append(tok[7:])
            elif tok.startswith("proto:"):
                if len(tok) > 6: proto_req.append(tok[6:])
            else:
                qwords.append(tok)
        q = " ".join(qwords)
        def _code(var, labels, codes):
            try:
                v = var.get()
                return codes[labels.index(v)] if v in labels else codes[0]
            except Exception:
                return codes[0]
        code = _code(self.var_filter, self._filter_labels, self._filter_codes)
        region = _code(self.var_region, self._region_labels, self._region_codes)
        proto = _code(self.var_proto, self._proto_labels, self._proto_codes)
        delay_code = _code(self.var_delay, self._delay_labels, self._delay_codes)
        region_words = {
            "hk": ("香港", "hong kong", "hongkong", "hkg", "🇭🇰"),
            "tw": ("台湾", "台灣", "taiwan", "taipei", "台北", "🇹🇼"),
            "jp": ("日本", "japan", "tokyo", "东京", "東京", "大阪", "jp", "🇯🇵"),
            "sg": ("新加坡", "singapore", "狮城", "獅城", "🇸🇬"),
            "kr": ("韩国", "韓國", "korea", "seoul", "首尔", "首爾", "🇰🇷"),
            "us": ("美国", "美國", "united states", "usa", "los angeles", "seattle", "dallas", "硅谷", "矽谷", "🇺🇸"),
            "eu": ("英国", "德国", "法国", "荷兰", "瑞士", "瑞典", "波兰", "意大利", "西班牙", "奥地利",
                   "英国", "united kingdom", "germany", "france", "netherlands", "switzerland", "sweden", "italy", "europe"),
        }
        known_proto = {"vless", "vmess", "trojan", "shadowsocks", "hysteria2", "hy2", "tuic"}
        out = []
        for i, n in enumerate(self.nodes):
            nm = "%s %s %s %s" % (n.get("_name", ""), n.get("server", ""),
                                  n.get("type", ""), n.get("_sub_name", ""))
            try:
                nm += " " + i18n.localize_node(n.get("_name", ""))
            except Exception:
                pass
            low = nm.lower()
            if q and q not in low:
                continue
            if tag_req:
                ntags = [str(x).lower() for x in (n.get("_tags") or [])]
                if not all(any(t in x for x in ntags) for t in tag_req):
                    continue
            if src_req:
                src_low = (str(n.get("_source", "")) + " " + str(n.get("_sub_name", ""))).lower()
                if not all(sq in src_low for sq in src_req):
                    continue
            if proto_req:
                pt = str(n.get("type", "")).lower()
                if not all(pq in pt for pq in proto_req):
                    continue
            if code == "fav" and not n.get("_fav"):
                continue
            if code == "pin" and not n.get("_pin"):
                continue
            d = self.delays.get(i)
            if d is None:
                d = n.get("_delay")
            sp = self.speeds.get(i)
            if sp is None:
                sp = n.get("_speed") or 0
            alive = (d and d > 0) or sp > 0
            if code == "ok" and not alive:
                continue
            if code == "bad":
                if not (d == 0 or n.get("_dead") or (not alive and d is not None)):
                    continue
            if region != "all":
                if region == "other":
                    if any(any(w in low for w in ws) for k, ws in region_words.items()):
                        continue
                elif not any(w in low for w in region_words.get(region, ())):
                    continue
            if proto != "all":
                nt = (n.get("type") or "").lower()
                if nt == "hy2": nt = "hysteria2"
                if proto == "other":
                    if nt in known_proto: continue
                elif nt != proto:
                    continue
            if delay_code != "all":
                if delay_code == "ok" and not alive:
                    continue
                if delay_code == "bad":
                    if not (d == 0 or n.get("_dead")): continue
                if delay_code.startswith("lt"):
                    lim = {"lt200": 200, "lt500": 500, "lt1000": 1000}[delay_code]
                    if not (isinstance(d, (int, float)) and 0 < d < lim):
                        continue
            out.append(i)
        out.sort(key=lambda i: (0 if self.nodes[i].get("_pin") else 1, i))
        return out

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        idxs = self._filtered_indices()
        self._visible_rows = set(idxs)
        for pos, i in enumerate(idxs):
            n = self.nodes[i]
            d = self.delays.get(i)
            tags = ["odd" if pos % 2 else "even"]
            if d:
                tags.append("ok")
            elif d == 0:
                tags.append("bad")
            if n.get("_fav"):
                tags.append("fav")
            elif n.get("_pin"):
                tags.append("pin")
            if i == self.current_idx and self.connected:
                tags.append("cur")
            self.tree.insert("", "end", iid=str(i), values=self._row_cells(i),
                             tags=tuple(tags))
        try:
            if not self._keep_sel:
                self.tree.selection_remove(*self.tree.selection())
                self.tree.focus("")
        except Exception:
            pass

    def _update_row(self, idx):
        iid = str(idx)
        if not self.tree.exists(iid):
            return
        d = self.delays.get(idx)
        tags = ["odd" if idx % 2 else "even"]
        if d:
            tags.append("ok")
        elif d == 0:
            tags.append("bad")
        try:
            if self.nodes[idx].get("_fav"):
                tags.append("fav")
            elif self.nodes[idx].get("_pin"):
                tags.append("pin")
        except Exception:
            pass
        if idx == self.current_idx and self.connected:
            tags.append("cur")
        self.tree.item(iid, values=self._row_cells(idx), tags=tuple(tags))

    def sort_by(self, col):
        keymap = {"name": lambda i: (self.nodes[i].get("_name", "") or "").lower(),
                  "proto": lambda i: self.nodes[i].get("type", ""),
                  "server": lambda i: self.nodes[i].get("server", ""),
                  "delay": lambda i: (self.delays.get(i) is None,
                                      self.delays.get(i) if self.delays.get(i) is not None else 99999),
                  "speed": lambda i: (self._speed_of(i) <= 0,
                                      -self._speed_of(i))}
        if self._sort_col == col:
            self._sort_rev = not self._sort_rev
        else:
            self._sort_col = col
            self._sort_rev = False
        base = sorted(range(len(self.nodes)), key=keymap[col], reverse=self._sort_rev)
        order = ([i for i in base if self.nodes[i].get("_pin")] +
                 [i for i in base if not self.nodes[i].get("_pin")])
        old_cur = self.current_idx
        new_pos = {old: new for new, old in enumerate(order)}
        self.nodes = [self.nodes[i] for i in order]
        self.delays = {}
        self.speeds = {}
        self.current_idx = new_pos.get(old_cur) if old_cur is not None else None
        F.save_nodes(self.nodes)
        self._update_sort_heads()
        self.refresh_tree()

    def _update_sort_heads(self):
        for c in getattr(self, "_cols", ()):
            t, _w = self._heads[c]
            label = T(t)
            if c == self._sort_col:
                label += " ▼" if self._sort_rev else " ▲"
            try:
                self.tree.heading(c, text=label)
            except Exception:
                pass

    def _speed_of(self, i):
        v = self.speeds.get(i)
        if v is None:
            v = self.nodes[i].get("_speed") or 0
        return v

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return int(sel[0])

    # -------------------------------------------------------------- 节点右键 / 筛选
    def on_node_menu(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        idx = int(iid)
        if idx < 0 or idx >= len(self.nodes):
            return
        sel = self._selected_indices()
        if idx not in sel:
            try:
                self.tree.selection_set(str(idx))
            except Exception:
                pass
            sel = [idx]
        multi = len(sel) > 1
        n = self.nodes[idx]
        items = [
            (T("节点详情"), lambda: self._node_details(idx)),
            None,
            (T("取消收藏") if n.get("_fav") else T("收藏节点"),
             lambda: self._toggle_node_flag(idx, "_fav")),
            (T("取消置顶") if n.get("_pin") else T("置顶节点"),
             lambda: self._toggle_node_flag(idx, "_pin")),
            (T("编辑标签"), lambda: self._edit_tags(sel)),
            (T("设置权重"), lambda: self._set_weight(sel)),
            None,
            (T("批量测试选中（{} 个）").format(len(sel)) if multi else T("仅测试此节点"),
             lambda: self._test_nodes(sel)),
            (T("复制节点链接"), lambda: self._copy_links(sel)),
            (T("合并重复节点"), lambda: self._merge_duplicate_nodes()),
            None,
            (T("删除该节点"), lambda: self._delete_node(idx)),
        ]
        try:
            if getattr(self, "_node_menu", None) is not None:
                self._node_menu.close()
            if uk is not None and hasattr(uk, "ContextMenu"):
                self._node_menu = uk.ContextMenu(self.root, items)
                self._node_menu.popup(event.x_root, event.y_root)
            else:
                menu = tk.Menu(self.root, tearoff=0)
                for it in items:
                    if it is None:
                        menu.add_separator()
                    else:
                        menu.add_command(label=it[0], command=it[1])
                menu.tk_popup(event.x_root, event.y_root)
        except Exception:
            pass

    def _bg_inspect_tick(self):
        try:
            if self.settings.get("bg_inspect") and not self.busy and not self._bg_busy:
                try:
                    interval = max(5.0, float(self.settings.get("bg_inspect_min", 30) or 30)) * 60.0
                except Exception:
                    interval = 1800.0
                if time.time() - getattr(self, "_last_bg_inspect", 0.0) >= interval:
                    idxs = [i for i in range(len(self.nodes)) if not self.nodes[i].get("_dead")][:24]
                    if idxs:
                        self._bg_busy = True
                        self._last_bg_inspect = time.time()
                        test_url = self.settings.get("test_url") or "http://www.gstatic.com/generate_204"
                        def work():
                            cnt = {"ok": 0}
                            def on_res(k, d):
                                gi = idxs[k]
                                n = self.nodes[gi]
                                now = time.time()
                                h = n.get("_probe_history") if isinstance(n.get("_probe_history"), list) else []
                                h.append([now, bool(d)])
                                h = [x for x in h if isinstance(x, (list, tuple)) and len(x) == 2 and now - float(x[0]) <= 86400][-200:]
                                n["_probe_history"] = h
                                if d:
                                    cnt["ok"] += 1
                                self._touch_stats(gi, ok=bool(d), delay=d if d else None)
                            try:
                                F.batch_test([self.nodes[i] for i in idxs], on_result=on_res,
                                             url=test_url, timeout_ms=6000, concurrency=12)
                            except Exception:
                                pass
                            try:
                                F.save_nodes(self.nodes)
                            except Exception:
                                pass
                            self._bg_busy = False
                            self.q.put(("bg_done", (len(idxs), cnt["ok"])))
                        threading.Thread(target=work, daemon=True).start()
        except Exception:
            self._bg_busy = False
        try:
            self.root.after(60000, self._bg_inspect_tick)
        except Exception:
            pass

    def _selected_indices(self):
        out = []
        try:
            for sid in self.tree.selection():
                try:
                    i = int(sid)
                    if 0 <= i < len(self.nodes):
                        out.append(i)
                except Exception:
                    pass
        except Exception:
            pass
        return out

    def _node_details(self, idx):
        if idx is None or not (0 <= idx < len(self.nodes)):
            return
        n = self.nodes[idx]
        st = n.get("_stats") if isinstance(n.get("_stats"), dict) else {}
        ok = int(st.get("ok", 0)); fail = int(st.get("fail", 0)); total = ok + fail
        rate = (ok / total * 100.0) if total else 0.0
        hist = n.get("_probe_history") if isinstance(n.get("_probe_history"), list) else []
        now = time.time()
        within = [h for h in hist if isinstance(h, (list, tuple)) and len(h) == 2 and now - float(h[0]) <= 86400]
        avail = (sum(1 for h in within if h[1]) / len(within) * 100.0) if within else 0.0
        try:
            link = X.node_to_link(n)
        except Exception:
            link = ""
        tags = "、".join(str(x) for x in (n.get("_tags") or [])) or "-"
        delays = st.get("delays") if isinstance(st.get("delays"), list) else []
        lines = [
            T("节点详情"), "----------------------------------------",
            T("名称: ") + str(n.get("_name") or n.get("ps") or ""),
            T("协议: ") + str(n.get("type", "")),
            T("服务器: ") + f"{n.get('server', '')}:{n.get('server_port', '')}",
            T("来源: ") + str(n.get("_source") or n.get("_sub_name") or "-"),
            T("标签: ") + tags,
            T("收藏: ") + (T("是") if n.get("_fav") else T("否")) + "   " + T("置顶: ") + (T("是") if n.get("_pin") else T("否")),
            T("权重: ") + str(n.get("_weight", 1.0)),
            T("延迟: ") + (f"{self.delays.get(idx)} ms" if self.delays.get(idx) else (f"{n.get('_delay')} ms" if n.get("_delay") else "-")),
            T("测速: ") + (f"{self._speed_of(idx):.2f} MB/s" if self._speed_of(idx) else "-"),
            T("成功率: ") + (f"{ok}/{total} ({rate:.0f}%)" if total else "-"),
            T("稳定性评分: ") + f"{self._stability_of(n):.3f}",
            T("24小时可用率: ") + (T("{:.0f}% ({}次探活)").format(avail, len(within)) if within else "-"),
            T("最近延迟: ") + (", ".join(str(x) for x in delays[-10:]) if delays else "-"),
            T("冷却中: ") + (T("是") if self._is_cooling(idx) else T("否")),
            "----------------------------------------",
            T("链接: ") + link,
        ]
        win = getattr(self, "_node_detail_win", None)
        try:
            if win is not None and win.winfo_exists():
                win.destroy()
        except Exception:
            pass
        win = tk.Toplevel(self.root)
        self._node_detail_win = win
        win.title(T("节点详情"))
        win.configure(bg=BG)
        win.transient(self.root)
        try:
            set_window_icon(win)
        except Exception:
            pass
        box = tk.Text(win, bg=PANEL, fg=FG, relief="flat", font=("Microsoft YaHei UI", 9), wrap="word")
        box.pack(fill="both", expand=True, padx=14, pady=(14, 8))
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")
        bar = tk.Frame(win, bg=BG)
        bar.pack(fill="x", padx=14, pady=(0, 12))
        uk.Btn(bar, "重新测试", lambda: self._test_nodes([idx]), kind="primary", height=30, pad=12, parent_bg=BG).pack(side="left")
        uk.Btn(bar, "编辑标签", lambda: self._edit_tags([idx]), kind="secondary", height=30, pad=12, parent_bg=BG).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "设置权重", lambda: self._set_weight([idx]), kind="secondary", height=30, pad=12, parent_bg=BG).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "复制链接", lambda: self._copy_links([idx]), kind="secondary", height=30, pad=12, parent_bg=BG).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "关闭", win.destroy, kind="ghost", height=30, pad=12, parent_bg=BG).pack(side="right")
        uk.center_window(win, self.root, 660, 540)
        for _d in (60, 250):
            win.after(_d, lambda: uk.dark_titlebar(win))

    def _edit_tags(self, idxs):
        idxs = [i for i in (idxs or []) if 0 <= i < len(self.nodes)]
        if not idxs:
            return
        cur = ""
        if len(idxs) == 1:
            cur = ",".join(str(x) for x in (self.nodes[idxs[0]].get("_tags") or []))
        val = uk.ask_input(self.root, T("编辑标签"), T("多个标签用逗号分隔："), initialvalue=cur)
        if val is None:
            return
        tags = [x.strip() for x in re.split(r"[,，;；]+", val) if x.strip()]
        for i in idxs:
            if tags:
                self.nodes[i]["_tags"] = tags
            else:
                self.nodes[i].pop("_tags", None)
        F.save_nodes(self.nodes)
        self.refresh_tree()
        self._log(T("已更新 {} 个节点的标签").format(len(idxs)), "ok")

    def _set_weight(self, idxs):
        idxs = [i for i in (idxs or []) if 0 <= i < len(self.nodes)]
        if not idxs:
            return
        cur = float(self.nodes[idxs[0]].get("_weight", 1.0) or 1.0)
        val = uk.ask_input(self.root, T("设置权重"), T("0.1 - 5 之间，越大越优先："),
                           initialvalue=str(cur), numeric=True, minvalue=0.1, maxvalue=5.0)
        if val is None:
            return
        for i in idxs:
            self.nodes[i]["_weight"] = round(float(val), 2)
        F.save_nodes(self.nodes)
        self.refresh_tree()
        self._log(T("已设置 {} 个节点权重为 {}").format(len(idxs), round(float(val), 2)), "ok")

    def _copy_links(self, idxs):
        links = []
        for i in idxs:
            if 0 <= i < len(self.nodes):
                try:
                    v = X.node_to_link(self.nodes[i])
                    if v:
                        links.append(v)
                except Exception:
                    pass
        if not links:
            self._log("没有可复制的节点链接", "warn")
            return
        try:
            self.root.clipboard_clear(); self.root.clipboard_append("\n".join(links))
            self._log(T("已复制 {} 个节点链接").format(len(links)), "ok")
        except Exception as e:
            self._log(T("复制失败: {}").format(e), "err")

    def _cycle_node(self, step=1):
        idxs = self._filtered_indices()
        if not idxs:
            return None
        cur = self.selected()
        pos = idxs.index(cur) if cur in idxs else -1
        pos = (pos + step) % len(idxs)
        idx = idxs[pos]
        try:
            self.tree.selection_set(str(idx))
            self.tree.focus(str(idx))
            self.tree.see(str(idx))
        except Exception:
            pass
        self._set_status(T("已选择: ") + str(self.nodes[idx].get("_name", ""))[:40])
        return idx

    def _test_nodes(self, idxs, mode=None):
        if self.busy:
            self._log(T("正在忙，等一下再测"), "warn")
            return
        idxs = list(dict.fromkeys(i for i in (idxs or []) if 0 <= i < len(self.nodes)))
        if not idxs:
            return
        mode = str(mode or self.settings.get("test_mode") or "http").lower()
        if mode not in ("tcp", "http", "bandwidth"):
            mode = "http"
        self.busy = True
        try:
            url = self.settings.get("test_url") or "http://www.gstatic.com/generate_204"
            timeout_ms = int(self.settings.get("test_timeout_ms", 6000) or 6000)
            conc = int(self.settings.get("batch_concurrency", 16) or 16)
        except Exception:
            url, timeout_ms, conc = "http://www.gstatic.com/generate_204", 6000, 16
        self._log(T("开始测试 {} 个节点（{}）…").format(len(idxs), mode), "hl")

        def work():
            try:
                if mode == "bandwidth":
                    sub = [self.nodes[i] for i in idxs[:10]]
                    res = F.test_speed(sub, seconds=4, threads=1, concurrency=3,
                                       on_result=lambda k, kb: self.q.put(("speed", (idxs[k], (kb or 0) / 1024.0))))
                    okn = sum(1 for v in res.values() if v and v > 0)
                else:
                    res = F.batch_test([self.nodes[i] for i in idxs], mode=mode, url=url,
                                       timeout_ms=timeout_ms, concurrency=conc,
                                       on_result=lambda k, d: self.q.put(("delay", (idxs[k], d or 0))))
                    okn = sum(1 for v in res.values() if v)
                try:
                    F.save_nodes(self.nodes)
                except Exception:
                    pass
                self._log(T("测试完成：{} 个里 {} 个可用").format(len(idxs), okn), "ok" if okn else "warn")
                self._set_status(T("测试完成，可用 {} 个").format(okn))
                self.q.put(("tree", None))
            except Exception as e:
                self._log(T("测试出错: {}").format(e), "err")
            finally:
                self.busy = False

        threading.Thread(target=work, daemon=True).start()

    def _toggle_node_flag(self, idx, flag):
        if idx < 0 or idx >= len(self.nodes):
            return
        self.nodes[idx][flag] = not bool(self.nodes[idx].get(flag))
        F.save_nodes(self.nodes)
        self.refresh_tree()

    def _delete_node(self, idx):
        if idx < 0 or idx >= len(self.nodes):
            return
        if not messagebox.askyesno(T("删除节点"), T("确认删除选中的节点？")):
            return
        self.nodes.pop(idx)
        self.delays = {}
        self.speeds = {}
        self.current_idx = None
        F.save_nodes(self.nodes)
        self.refresh_tree()

    def _test_node_at(self, idx):
        if idx is None or not (0 <= idx < len(self.nodes)):
            return
        if self.busy:
            self._log("正在忙，等一下再测", "warn")
            return
        self.busy = True
        name = F.clean_name(self.nodes[idx].get("_name", ""))
        self._log(T("单独测试节点：{}…").format(name), "hl")

        def work():
            def on_res(k, d):
                self.q.put(("delay", (idx, d if d else 0)))
            try:
                F.batch_test([self.nodes[idx]], on_result=on_res, concurrency=1, timeout_ms=7000)
            except Exception as e:
                self._log(T("测速失败: {}").format(e), "err")
            try:
                F.save_nodes(self.nodes)
            except Exception:
                pass
            self.busy = False
            self.q.put(("btn", ("btn_smart", "normal")))
        threading.Thread(target=work, daemon=True).start()

    def _copy_node_link(self, idx):
        if idx is None or not (0 <= idx < len(self.nodes)):
            return
        try:
            txt = X.node_to_link(self.nodes[idx])
            self.root.clipboard_clear()
            self.root.clipboard_append(txt)
            self.root.update()
            self._log(T("节点链接已复制到剪贴板"), "ok")
        except Exception as e:
            self._log(T("复制失败: {}").format(e), "err")

    def _merge_duplicate_nodes(self):
        seen = {}
        keep = []
        removed = 0
        for n in self.nodes:
            try:
                fp = F.node_fingerprint(n)
            except Exception:
                fp = id(n)
            if fp in seen:
                old = seen[fp]
                try:
                    old["_fav"] = bool(old.get("_fav") or n.get("_fav"))
                    old["_pin"] = bool(old.get("_pin") or n.get("_pin"))
                    if float(n.get("_speed") or 0) > float(old.get("_speed") or 0):
                        old["_speed"] = n.get("_speed")
                    if n.get("_stats") and not old.get("_stats"):
                        old["_stats"] = n.get("_stats")
                except Exception:
                    pass
                removed += 1
            else:
                seen[fp] = n
                keep.append(n)
        if not removed:
            self._log(T("没有发现重复节点"), "info")
            return
        self.nodes[:] = keep
        self.delays = {}
        self.speeds = {}
        try:
            F.save_nodes(self.nodes)
        except Exception:
            pass
        self.refresh_tree()
        self._log(T("已合并 {} 个重复节点").format(removed), "ok")

    def on_clean_invalid(self):
        if not messagebox.askyesno(T("清理失效"), T("删除已测出失效的节点？未测速的节点会保留。")):
            return
        removed = X.clean_invalid_nodes(self.nodes)
        if removed:
            self.delays = {}
            self.speeds = {}
            self.current_idx = None
            F.save_nodes(self.nodes)
            self.refresh_tree()
            self._log(T("已清理 {} 个失效节点").format(removed), "ok")
        else:
            self._log(T("没有需要清理的失效节点"))

    # -------------------------------------------------------------- 工具
    def _bind_shortcuts(self):
        try:
            self.root.bind_all("<Control-Shift-C>", lambda e: self.on_smart())
            self.root.bind_all("<Control-Shift-c>", lambda e: self.on_smart())
            self.root.bind_all("<Control-Shift-D>", lambda e: self.on_disconnect())
            self.root.bind_all("<Control-Shift-d>", lambda e: self.on_disconnect())
            self.root.bind_all("<Control-Shift-H>", lambda e: self._minimize_to_tray())
            self.root.bind_all("<Control-Shift-h>", lambda e: self._minimize_to_tray())
            self.root.bind_all("<Control-f>", lambda e: (self.ent_search.focus_set(), "break"))
        except Exception:
            pass

    def _open_toolbox(self, tab=None):
        try:
            if self._toolbox is not None and self._toolbox.win.winfo_exists():
                self._toolbox.show()
                if tab:
                    self._toolbox.show_tab(tab)
                return
        except Exception:
            pass
        import toolbox
        self._toolbox = toolbox.Toolbox(self, tab or "subs")
        self._toolbox.show()

    def _toggle_mini(self):
        import toolbox
        if self.mini_panel is None:
            self.mini_panel = toolbox.MiniPanel(self)
        self.mini_panel.toggle()

    def _sync_pac_server(self):
        """按设置启动/停止内置 PAC HTTP 服务"""
        try:
            if self.pac_server is not None:
                self.pac_server.stop()
                self.pac_server = None
            if self.settings.get("lan_share"):
                port = int(self.settings.get("pac_port", 7891) or 7891)
                self.pac_server = X.PacServer(port, int(self.settings.get("mixed_port", 7890) or 7890))
                url = self.pac_server.start()
                self._log(T("局域网 PAC 已启动: ") + url, "ok")
                self._set_status("局域网共享已开启，PAC: " + url)
            else:
                self._set_status("局域网共享已关闭")
        except Exception as e:
            self._log(T("局域网 PAC 启动失败: {}").format(e), "err")

    def _update_tray_tip(self):
        if not self.tray:
            return
        try:
            if self.connected and self.current_idx is not None and 0 <= self.current_idx < len(self.nodes):
                nm = self.nodes[self.current_idx].get("_name", "")
                state = "已连接" if self.connected else "未连接"
            else:
                nm = ""
                state = "已连接" if self.connected else "未连接"
            tr = self.traffic or {}
            tip = "云屿 · %s%s · ↓%.2f MB/s ↑%.2f MB/s" % (
                state, (" · " + str(nm)[:18]) if nm else "",
                (tr.get("down_speed") or 0) / 1048576.0,
                (tr.get("up_speed") or 0) / 1048576.0)
            self.tray.set_tip(tip)
        except Exception:
            pass

    # -------------------------------------------------------------- 导入
    def on_import_sub(self):
        url = self.var_sub.get().strip()
        if not url:
            messagebox.showinfo("提示", "先把订阅链接填到输入框里")
            return

        def work():
            try:
                if url.lower().startswith("http"):
                    self.q.put(("log", (T("拉取订阅… {}").format(url[:70]), "dim")))
                    nodes = F.load_nodes()
                    parsed, added, sid, nm = X.import_subscription(url, "", nodes)
                    F.save_nodes(nodes)
                    self.q.put(("log", (T("导入成功: 解析 {} 个，新增 {} 个").format(parsed, added), "ok")))
                    self.q.put(("log", (T("订阅已保存: ") + nm, "dim")))
                    try:
                        rec = next((x for x in X.load_subs() if x.get("id") == sid), {})
                        if rec.get("dns_override"):
                            self.q.put(("dns_warn", nm))
                    except Exception:
                        pass
                else:
                    objs = F.parse_subscription(url)
                    if not objs:
                        self.q.put(("log", (T("订阅里没解析出节点，检查链接格式"), "err")))
                        return
                    nodes = F.load_nodes()
                    added = F.add_nodes(objs, nodes)
                    F.save_nodes(nodes)
                    self.q.put(("log", (T("导入成功: 解析 {} 个，新增 {} 个").format(len(objs), added), "ok")))
                self.q.put(("nodes_reloaded", None))
            except Exception as e:
                self.q.put(("log", (T("导入失败: {}").format(e), "err")))

        threading.Thread(target=work, daemon=True).start()

    def on_paste(self):
        win = tk.Toplevel(self.root)
        win.title(T("粘贴分享链接 / 订阅内容"))
        win.geometry("700x460")
        win.configure(bg=BG)
        win.transient(self.root)

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 0))
        tk.Label(head, text=T("一行一个：vmess:// vless:// ss:// trojan:// 或订阅地址"),
                 bg=BG, fg=DIM, font=("Microsoft YaHei UI", 9)).pack(side="left")

        # Text 默认贴 BG 一样是黑的，看不出是输入框。给一档浅底 + 细边框，
        # 空的时候再压一行灰字当占位。
        box = tk.Frame(win, bg=BORDER, padx=1, pady=1)
        box.pack(fill="both", expand=True, padx=14, pady=(8, 0))
        t = tk.Text(box, bg="#151b26", fg=FG, insertbackground=FG, relief="flat",
                    font=("Consolas", 9), padx=10, pady=10, undo=True,
                    selectbackground="#2b4f7a")
        t.pack(fill="both", expand=True)

        PH = T("在这里粘贴，Ctrl+V")
        t.insert("1.0", PH)
        t.configure(fg=DIM)

        def clear_ph(_=None):
            if t.get("1.0", "end-1c") == PH:
                t.delete("1.0", "end")
                t.configure(fg=FG)

        def put_ph(_=None):
            if not t.get("1.0", "end-1c").strip():
                t.insert("1.0", PH)
                t.configure(fg=DIM)

        t.bind("<FocusIn>", clear_ph)
        t.bind("<FocusOut>", put_ph)
        t.bind("<Button-1>", clear_ph)
        t.focus_set()
        clear_ph()

        def ok(_=None):
            txt = t.get("1.0", "end")
            if txt.strip() == PH:
                txt = ""
            objs = F.parse_subscription(txt)
            if not objs:
                messagebox.showwarning(T("没解析到"), T("内容里没有可识别的节点"))
                return
            added = F.add_nodes(objs, self.nodes)
            F.save_nodes(self.nodes)
            self._log(T("粘贴导入: 解析 {} 个，新增 {} 个").format(len(objs), added), "ok")
            self.refresh_tree()
            win.destroy()

        def from_clip():
            try:
                data = self.root.clipboard_get()
            except Exception:
                data = ""
            if not data.strip():
                self._set_status(T("剪贴板是空的"))
                return
            t.delete("1.0", "end")
            t.insert("1.0", data)
            t.configure(fg=FG)

        bf = tk.Frame(win, bg=BG)
        bf.pack(fill="x", padx=14, pady=12)
        uk.Btn(bf, T("导入"), ok, kind="primary", width=110, height=34).pack(side="right")
        uk.Btn(bf, T("取消"), win.destroy, kind="secondary", width=90, height=34).pack(side="right", padx=(0, 8))
        uk.Btn(bf, T("从剪贴板读"), from_clip, kind="secondary", width=130, height=34).pack(side="left")

        def from_qr():
            path = filedialog.askopenfilename(title=T("选择二维码图片"),
                                              filetypes=[("图片", "*.png *.jpg *.jpeg *.bmp *.webp"), ("所有文件", "*.*")])
            if not path:
                return
            try:
                txt = X.decode_qr_image(path)
            except Exception as e:
                messagebox.showwarning(T("二维码识别失败"), str(e))
                return
            if txt.strip():
                t.delete("1.0", "end"); t.insert("1.0", txt); t.configure(fg=FG)
                self._set_status(T("已识别二维码"))
            else:
                messagebox.showwarning(T("二维码识别失败"), T("没有识别出内容"))
        uk.Btn(bf, T("从二维码图片"), from_qr, kind="secondary", width=120, height=34).pack(side="left", padx=(8, 0))
        win.bind("<Control-Return>", ok)
        uk.center_window(win, self.root, 700, 460)

    def on_fetch_free(self):
        if self.busy:
            return
        self.busy = True
        self.q.put(("btn", ("btn_smart", "disabled")))
        self._set_status("正在抓取免费节点…")

        def work():
            self._log("开始从公开源抓节点…", "hl")
            objs, report = F.fetch_free_nodes(log=self._log)
            if not objs:
                self._log("所有源都没拉到，可能是网络问题，过会儿再试", "err")
                self.busy = False
                self.q.put(("btn", ("btn_smart", "normal")))
                return
            objs.sort(key=proto_rank)
            before_ids = {n.get("_id") for n in self.nodes}
            added = F.add_nodes(objs, self.nodes)
            new_indices = [i for i, n in enumerate(self.nodes) if n.get("_id") not in before_ids]
            F.save_nodes(self.nodes)
            self._log(T("抓取完成: {} 个节点，新增 {} 个进库").format(len(objs), added), "ok")
            self.q.put(("tree", None))
            self.busy = False
            self.q.put(("btn", ("btn_smart", "normal")))
            self._set_status(T("节点库共 {} 个").format(len(self.nodes)))

            # 未连接时随机多批抽检：免费源里死节点很多，只测一小批经常抽不到。
            if not self.connected and len(self.nodes) > 0:
                self.busy = True
                self.q.put(("btn", ("btn_smart", "disabled")))
                total = len(self.nodes)
                tested = set()
                alive_total = 0
                try:
                    for rnd in range(3):
                        if alive_total >= 3:
                            break
                        base_pool = new_indices if (self.settings.get("only_test_new") and new_indices) else list(range(total))
                        remaining = [i for i in base_pool
                                     if i not in tested and not self.nodes[i].get("_dead")]
                        if not remaining:
                            break
                        k = min(60, len(remaining))
                        pick = self._stratified_pick(remaining, k)
                        tested.update(pick)
                        self._log(T("自动测活第 {} 批：随机抽检 {} 个…").format(rnd + 1, k), "hl")
                        alive = {"n": 0}
                        alive_nodes = []

                        def on_res(kk, d, pick=pick):
                            gi = pick[kk]
                            self.q.put(("delay", (gi, d or 0)))
                            if d:
                                alive["n"] += 1
                                alive_nodes.append(self.nodes[gi])

                        try:
                            F.batch_test([self.nodes[i] for i in pick], on_result=on_res,
                                         url=self.settings.get("test_url") or None,
                                         concurrency=int(self.settings.get("batch_concurrency", 16) or 16),
                                         timeout_ms=int(self.settings.get("test_timeout_ms", 6000) or 6000))
                        except Exception as e:
                            self._log(T("自动测活出错: {}").format(e), "err")
                        if alive_nodes:
                            try:
                                F.note_source_alive(alive_nodes)
                            except Exception:
                                pass
                        alive_total += alive["n"]
                        self._log(T("本批 {} 个里 {} 个能连").format(k, alive["n"]), "ok")
                    self._log(T("测活完成: 共抽检 {} 个，{} 个能连").format(len(tested), alive_total), "ok")
                    self._set_status(T("节点库共 {} 个，{} 个可用").format(total, alive_total))
                    try:
                        F.save_nodes(self.nodes)
                    except Exception:
                        pass
                finally:
                    self.busy = False
                    self.q.put(("btn", ("btn_smart", "normal")))

        threading.Thread(target=work, daemon=True).start()

    def on_clear(self):
        if not messagebox.askyesno("确认", "清空全部节点？（订阅链接不会删）"):
            return
        self.nodes = []
        self.delays = {}
        self.speeds = {}
        F.save_nodes(self.nodes)
        self.refresh_tree()
        self._log("节点库已清空")

    # -------------------------------------------------------------- 连接
    def _wait_port(self, port, sec=10):
        end = time.time() + sec
        while time.time() < end:
            if self.kernel.port_busy(port):
                return True
            if self.kernel.proc and self.kernel.proc.poll() is not None:
                return False
            time.sleep(0.2)
        return False

    def _connect_idx(self, idx):
        if idx is None or idx >= len(self.nodes):
            return
        self._conn_busy = False
        if self.busy:
            self._log("正在忙，等一下", "warn")
            return
        self.busy = True
        self._conn_gen = getattr(self, "_conn_gen", 0) + 1
        gen = self._conn_gen
        self._slow_switches = 0
        node = self.nodes[idx]
        self.q.put(("state", (False, "连接中…")))
        self._set_status("正在启动内核…")

        def work():
            try:
                if gen != self._conn_gen:
                    return
                self.kernel.stop()  # 先清干净
                settings = dict(self.settings)
                settings["tun"] = bool(self.var_tun.get())
                settings["system_proxy"] = bool(self.var_sysproxy.get())
                if settings.get("kernel_urltest"):
                    pool_idx = [idx]
                    others = [i for i in range(len(self.nodes))
                              if i != idx and not self.nodes[i].get("_dead")
                              and not self._is_cooling(i)]
                    others.sort(key=lambda i: (0 if (self.delays.get(i) or 0) > 0 else 1,
                                               -self._route_score(i)))
                    pool_idx += others[:7]
                    path = F.write_config_pool([self.nodes[i] for i in pool_idx], settings)
                    self._log(T("内核自动择速已启用，候选 {} 个节点").format(len(pool_idx)), "hl")
                else:
                    path = F.write_config(node, settings)
                ok, out = F.check_config(path)
                if not ok:
                    self._log("配置校验失败: " + out.strip().replace("\n", " ")[:300], "err")
                    self.q.put(("state", (False, "配置错误")))
                    return
                if gen != self._conn_gen:
                    return
                self._log(T("连接 → {}  [{} {}:{}]").format(node.get('_name'), node.get('type'), node.get('server'), node.get('server_port')), "hl")
                self.kernel.start(path)
                if not self._wait_port(int(settings["mixed_port"]), 12):
                    tail = self.kernel.tail(12).strip().replace("\n", " ")[-300:]
                    self._log("内核没起来: " + (tail or "无输出"), "err")
                    self.kernel.stop()
                    self.q.put(("state", (False, "启动失败")))
                    return
                if gen != self._conn_gen:
                    self.kernel.stop()
                    return
                if settings["system_proxy"]:
                    F.set_system_proxy("127.0.0.1", int(settings["mixed_port"]), True)
                    self._log("系统代理已开启 127.0.0.1:" + str(settings["mixed_port"]))
                self.current_idx = idx
                self.connected = True
                self._want_connected = True
                self._touch_stats(idx, ok=True)
                self.settings["current"] = node.get("_id", "")
                F.save_settings(self.settings)
                d0 = self.delays.get(idx) or node.get("_delay") or 0
                self.latency_history = [(time.time(), int(d0))] if d0 else []
                self.q.put(("state", (True, "已连接")))
                self.q.put(("tree", None))
                self._set_status("已连接，可以上网了")
                self._log("已连接 ✔", "ok")
                # 出口 IP
                j, err = F.local_ip_via_proxy(int(settings["mixed_port"]))
                if j:
                    self.q.put(("ip", f"{j.get('country','?')} · {j.get('query','?')}"))
                    self._log(T("出口 IP: {} ({} / {})").format(j.get('query'), j.get('country'), j.get('isp')), "ok")
                else:
                    # 502/503 是查 IP 的服务挂了，跟节点通不通没关系 —— 别乱切
                    if isinstance(err, F.ProbeUnavailable):
                        self._log(T("出口检测服务暂时不可用（{}），按已连接处理").format(err), "warn")
                        self._set_status("已连接（出口未知）")
                    else:
                        self._log(T("出口检测失败（节点可能不通）: {}").format(err), "warn")
                        nxt = self.fallback.pop(0) if self.fallback else None
                        if nxt is not None and nxt < len(self.nodes):
                            self._log("自动切换到备用节点: "
                                      + F.clean_name(self.nodes[nxt].get("_name", "")), "warn")
                            self.q.put(("retry", nxt))
                        else:
                            self._set_status("这个节点不通，手动换一个")
            except Exception as e:
                self._log(T("连接异常: {}").format(e), "err")
                self.q.put(("state", (False, "出错")))
            finally:
                if gen == self._conn_gen:
                    self.busy = False

        threading.Thread(target=work, daemon=True).start()

    def _refresh_pill(self, connected=None, text=None):
        try:
            if connected is None:
                connected = getattr(self, "connected", False)
            if connected:
                idx = getattr(self, "current_idx", None)
                nm = ""
                if isinstance(idx, int) and 0 <= idx < len(self.nodes):
                    nm = self.nodes[idx].get("_name", "")
                try:
                    if nm:
                        nm = i18n.localize_node(nm)
                except Exception:
                    pass
                d = None
                if isinstance(idx, int):
                    d = self.delays.get(idx)
                    if d is None and 0 <= idx < len(self.nodes):
                        d = self.nodes[idx].get("_delay")
                s = T("已连接")
                if nm:
                    s += " · " + nm[:16]
                if d:
                    s += " · %d ms" % d
                self.pill_state.set(s, OKC)
            else:
                raw = text if text is not None else "未连接"
                if raw == "未连接" and getattr(self, "_conn_busy", False):
                    raw = "连接中…"
                color = WARNC if raw == "连接中…" else DIM
                if raw == "连接中…":
                    txt = T("连接中") + "…"
                else:
                    txt = T(raw)
                self.pill_state.set(txt, color)
        except Exception:
            pass

    def _apply_state(self, connected, text):
        self.connected = connected
        self._conn_text = "" if connected else str(text or "")
        self._refresh_pill(connected, text)
        self.btn_disc.set_state("normal" if connected else "disabled")
        self.btn_conn.set_state("disabled" if connected else "normal")
        if self._alive_job:
            try:
                self.root.after_cancel(self._alive_job)
            except Exception:
                pass
            self._alive_job = None
        self._fail_streak = 0
        if self._speed_job:
            try:
                self.root.after_cancel(self._speed_job)
            except Exception:
                pass
            self._speed_job = None
        if connected:
            self._alive_job = self.root.after(5000, self._watch_alive)
            self._speed_job = self.root.after(30000, self._check_connected_speed)
        self._update_tray_tip()

    # ---------------------------------------------------------- 自动换节点
    def _watch_alive(self):
        """连上以后隔 25 秒问一次 Clash API：当前节点还活着吗"""
        self._alive_job = None
        if not self.connected:
            return
        if self.settings.get("kernel_urltest"):
            # 内核 urltest 自己负责择速切换，客户端不再单点探活踢节点
            self._alive_job = self.root.after(25000, self._watch_alive)
            return
        if self.busy:
            self._alive_job = self.root.after(8000, self._watch_alive)
            return

        cur_idx = self.current_idx
        cur_gen = getattr(self, "_conn_gen", 0)
        def work():
            # test_delay 返回的是 (延迟, 错误) 二元组，之前直接把整组塞进队列，
            # 日志就打成了「延迟 (949, None) ms」这种鬼样子
            d = 0
            try:
                delay, err = F.test_delay("proxy", timeout=6000)
                d = delay if (delay and not err) else 0
            except Exception:
                d = 0
            self.q.put(("alive", (d, cur_idx, cur_gen)))

        threading.Thread(target=work, daemon=True).start()
        self._alive_job = self.root.after(25000, self._watch_alive)

    def _auto_switch(self):
        """当前节点废了 —— 拉黑它再走一遍智能连接"""
        cur = self.settings.get("current")
        if cur:
            self._ban[cur] = time.time()
        self._log("当前节点已失效，自动换一个…", "warn")
        self.on_smart(auto=True)

    def _check_connected_speed(self):
        """连上后隔 30 秒实测一次真实下载速度，低于阈值就换下一个候选"""
        self._speed_job = None
        if not self.connected or self.busy:
            return
        if self._slow_switches >= 3:
            return
        port = int(self.settings.get("mixed_port", 7890))
        def work():
            try:
                kb = F._download_kbs(port, seconds=3, max_bytes=3 * 1024 * 1024)
            except Exception:
                kb = 0
            self.q.put(("speedcheck", kb))
        threading.Thread(target=work, daemon=True).start()

    def _auto_switch_slow(self):
        """实测速度低于阈值：不拉黑当前节点（免费节点可能一时慢），直接试下一个候选"""
        if self.busy or not self.connected:
            return
        self._slow_switches += 1
        nxt = self.fallback.pop(0) if self.fallback else None
        if nxt is None or nxt >= len(self.nodes):
            self._log("没有更多备用节点了，先凑合用当前这个", "warn")
            return
        self._log(T("自动换个试试: {}").format(F.clean_name(self.nodes[nxt].get("_name", ""))), "warn")
        self._connect_idx(nxt)

    def _route_score(self, i):
        n = self.nodes[i]
        mb = self._speed_of(i)
        dl = self.delays.get(i) or n.get("_delay") or 0
        if mb <= 0:
            return -1
        st = self._stability_of(n)
        goal = str(self.settings.get("prefer_goal") or "general").lower()
        if goal == "stream":
            base = (mb ** 0.8) / (1.0 + dl / 3000.0) * (0.75 + 0.25 * st)
        elif goal in ("ai", "github"):
            base = (mb ** 0.65) / (1.0 + dl / 650.0) * (0.85 + 0.15 * st)
        elif goal == "game":
            base = (1.0 / (1.0 + dl / 350.0)) * (0.55 + 0.45 * st) + min(mb, 2.0) * 0.08
        else:
            base = (mb / (1.0 + dl / 1500.0)) * (0.8 + 0.2 * st)
        try:
            w = float(n.get("_weight", 1.0) or 1.0)
        except Exception:
            w = 1.0
        return base * max(0.1, min(5.0, w))

    def on_connect(self):
        idx = self.selected()
        if idx is None:
            messagebox.showinfo("提示", "先在列表里选一个节点")
            return
        self._connect_idx(idx)

    def on_disconnect(self):
        self._conn_gen = getattr(self, "_conn_gen", 0) + 1
        self._conn_busy = False
        self._want_connected = False
        self.busy = False
        self.q.put(("state", (False, "未连接")))
        idx0 = self.current_idx
        if idx0 is not None:
            self._touch_stats(idx0, ok=False)
        def work():
            self.kernel.stop()
            try:
                F.set_system_proxy(enable=False)
            except Exception:
                pass
            self.connected = False
            self.current_idx = None
            self.q.put(("state", (False, "未连接")))
            self.q.put(("ip", "-"))
            self.q.put(("tree", None))
            self._set_status("已断开，系统代理已关闭")
            self._log("已断开，系统代理关闭", "warn")
        threading.Thread(target=work, daemon=True).start()

    def on_toggle_proxy(self):
        v = bool(self.var_sysproxy.get())
        self.settings["system_proxy"] = v
        F.save_settings(self.settings)
        if not self.connected:
            return
        try:
            if v:
                F.set_system_proxy("127.0.0.1", int(self.settings.get("mixed_port", 7890)), True)
                self._log("系统代理开启")
            else:
                F.set_system_proxy(enable=False)
                self._log("系统代理关闭（仍可用 127.0.0.1:7890 手动代理）", "warn")
        except Exception as e:
            self._log(T("系统代理设置失败: {}").format(e), "err")

    def _autostart_cmd(self):
        """写进注册表的命令行，带 --min 让开机时安静缩到任务栏"""
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}" --min'
        return f'"{sys.executable}" "{os.path.join(HERE, "app.py")}" --min'

    def on_toggle_autostart(self):
        v = bool(self.var_auto.get())
        try:
            F.set_autostart(v, self._autostart_cmd() if v else "")
            self._log("开机自启已" + ("开启（下次登录自动运行）" if v else "关闭"), "ok")
        except Exception as e:
            self.var_auto.set(not v)
            self._log(T("设置自启失败: {}").format(e), "err")

    GITHUB_URL = "https://github.com/1600131288/Cloudisle"

    def _open_more_menu(self):
        items = [(T("重启"), self.on_restart),
                 (T("检查更新"), self.on_check_update),
                 (T("取消更新"), self.on_cancel_update)]
        try:
            old = getattr(self, "_more_menu", None)
            if old is not None:
                # 菜单刚才因点击主窗口/失焦被关掉 → 这次点击是“收起”，别重新打开
                if time.time() - getattr(old, "_last_dismiss", 0) < 0.4:
                    self._more_menu = None
                    return
                old.close()
            self._more_menu = uk.ContextMenu(self.root, items)
            x = self.btn_more.winfo_rootx()
            y = self.btn_more.winfo_rooty() + self.btn_more.winfo_height() + 4
            self._more_menu.popup(x, y)
        except Exception:
            pass

    def _clear_search(self):
        try:
            self.var_search.set("")
        except Exception:
            pass

    def _toggle_log(self):
        self._log_collapsed = not getattr(self, "_log_collapsed", False)
        try:
            if self._log_collapsed:
                self.logcard.pack_forget()
                self.btn_log_toggle.configure(text=T("展开日志"))
            else:
                self.logcard.pack(fill="both", expand=True)
                self.btn_log_toggle.configure(text=T("收起日志"))
        except Exception:
            pass

    def _copy_log(self):
        try:
            text = self.txt.get("1.0", "end-1c")
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self._set_status("日志已复制到剪贴板")
        except Exception:
            pass

    def _clear_log(self):
        try:
            self.txt.configure(state="normal")
            self.txt.delete("1.0", "end")
            self.txt.configure(state="disabled")
        except Exception:
            pass

    def _log_font(self, delta):
        self._log_font_size = max(7, min(16, getattr(self, "_log_font_size", 9) + delta))
        try:
            self.txt.configure(font=("Consolas", self._log_font_size))
        except Exception:
            pass

    def _open_star(self):
        """打开仓库页 —— 点赞得在网页上点，客户端没法替用户点"""
        try:
            webbrowser.open(self.GITHUB_URL)
            self._log(T("已在浏览器打开项目主页，点右上角的 Star 就行"), "star")
        except Exception as e:
            messagebox.showwarning(T("打不开浏览器"), self.GITHUB_URL + "\n\n" + str(e))

    def _open_settings(self):
        """设置窗口：开机自启 + 关闭窗口时的行为"""
        old = getattr(self, "_settings_win", None)
        try:
            if old is not None and old.winfo_exists():
                old.lift()
                old.focus_force()
                return
        except Exception:
            pass

        w = tk.Toplevel(self.root)
        self._settings_win = w
        w.title(T("设置"))
        w.configure(bg=BG)
        w.resizable(False, False)
        w.transient(self.root)
        try:
            set_window_icon(w)
        except Exception:
            pass

        box = tk.Frame(w, bg=BG, padx=24, pady=20)
        box.pack(fill="both", expand=True)

        def section(text):
            text = T(text)
            f = tk.Frame(box, bg=BG)
            f.pack(fill="x", pady=(0, 6))
            tk.Label(f, text=text, bg=BG, fg=ACCENT,
                     font=("微软雅黑", 10, "bold")).pack(anchor="w")
            return f

        # ---- 启动
        section("启动")
        uk.Check(box, "开机自动启动（登录 Windows 后自动运行）",
                 self.var_auto, parent_bg=BG).pack(anchor="w")
        ttk.Label(box, text=T("开启后会在登录时静默缩到托盘，不弹窗口"),
                  style="Dim.TLabel").pack(anchor="w", padx=(24, 0), pady=(2, 0))

        # ---- 关闭行为
        tk.Frame(box, bg=PANEL2, height=1).pack(fill="x", pady=16)
        section("关闭窗口时")
        cur = self.settings.get("close_action")
        if cur not in ("minimize", "quit"):
            cur = "minimize"
        var_close = tk.StringVar(value=cur)
        self._var_close = var_close
        opts = [
            ("minimize", "最小化到托盘", "缩进右下角，代理继续工作（推荐）"),
            ("quit", "直接退出程序", "断开连接并关掉系统代理"),
        ]
        for val, label, tip in opts:
            row = tk.Frame(box, bg=BG)
            row.pack(fill="x", pady=(6, 0))
            uk.Radio(row, label, var_close, val, parent_bg=BG).pack(side="left")
            tk.Label(row, text="   " + T(tip), bg=BG, fg=DIM,
                     font=("微软雅黑", 9)).pack(side="left", pady=(1, 0))

        # ---- 更新下载
        tk.Frame(box, bg=PANEL2, height=1).pack(fill="x", pady=16)
        section("检查更新 / 下载")
        cur_src = self.settings.get("update_source")
        if cur_src not in ("auto", "direct", "mirror"):
            cur_src = "auto"
        var_src = tk.StringVar(value=cur_src)
        self._var_src = var_src
        src_opts = [
            ("auto", "自动", "直连和镜像同时试，谁快用谁（推荐）"),
            ("direct", "只走 GitHub 直连", "不碰第三方镜像，网络不好时可能失败"),
            ("mirror", "只走加速镜像", "全程走镜像，不直连 GitHub"),
        ]
        for val, label, tip in src_opts:
            row = tk.Frame(box, bg=BG)
            row.pack(fill="x", pady=(6, 0))
            uk.Radio(row, label, var_src, val, parent_bg=BG).pack(side="left")
            tk.Label(row, text="   " + T(tip), bg=BG, fg=DIM,
                     font=("微软雅黑", 9)).pack(side="left", pady=(1, 0))

        # ---- 自动化与订阅
        tk.Frame(box, bg=PANEL2, height=1).pack(fill="x", pady=16)
        section("自动化与订阅")
        self._var_auto_connect = tk.BooleanVar(value=bool(self.settings.get("auto_connect", False)))
        uk.Check(box, "启动后自动连接上次节点", self._var_auto_connect, parent_bg=BG).pack(anchor="w")
        self._var_auto_heal = tk.BooleanVar(value=bool(self.settings.get("auto_heal", True)))
        uk.Check(box, "断线自愈（网络恢复后自动重连）", self._var_auto_heal, parent_bg=BG).pack(anchor="w", pady=(6, 0))
        self._var_auto_update_subs = tk.BooleanVar(value=bool(self.settings.get("auto_update_subs", False)))
        uk.Check(box, "定时自动更新订阅", self._var_auto_update_subs, parent_bg=BG).pack(anchor="w", pady=(6, 0))
        row_h = tk.Frame(box, bg=BG)
        row_h.pack(anchor="w", pady=(6, 0))
        tk.Label(row_h, text=T("订阅更新间隔（小时）"), bg=BG, fg=FG,
                 font=("微软雅黑", 9)).pack(side="left")
        self._var_sub_hours = tk.StringVar(value=str(self.settings.get("sub_update_hours") or 6))
        ttk.Entry(row_h, textvariable=self._var_sub_hours, width=6).pack(side="left", padx=(8, 0))
        self._var_auto_download_update = tk.BooleanVar(value=bool(self.settings.get("auto_download_update", False)))
        uk.Check(box, "发现新版本后自动静默下载（完成后询问重启）", self._var_auto_download_update, parent_bg=BG).pack(anchor="w", pady=(6, 0))
        self._var_kernel_urltest = tk.BooleanVar(value=bool(self.settings.get("kernel_urltest", False)))
        uk.Check(box, "启用内核级自动择速（sing-box urltest，重连生效）", self._var_kernel_urltest, parent_bg=BG).pack(anchor="w", pady=(6, 0))

        # ---- 界面语言
        tk.Frame(box, bg=PANEL2, height=1).pack(fill="x", pady=16)
        section("界面语言")
        cur_lang = self.settings.get("lang") or i18n.detect()
        var_lang = tk.StringVar(value=cur_lang)
        self._var_lang = var_lang
        lrow = tk.Frame(box, bg=BG)
        lrow.pack(fill="x", pady=(6, 0))
        for code in i18n.ORDER:
            uk.Radio(lrow, i18n.lang_display(code), var_lang, code,
                     parent_bg=BG).pack(side="left", padx=(0, 18))
        tk.Label(box, text=T("改完重启程序生效"), bg=BG, fg=DIM,
                 font=("微软雅黑", 9)).pack(anchor="w", padx=(24, 0), pady=(4, 0))

        # ---- 底部按钮
        tk.Frame(box, bg=PANEL2, height=1).pack(fill="x", pady=16)
        btns = tk.Frame(box, bg=BG)
        btns.pack(fill="x")
        uk.Btn(btns, "保存", lambda: self._save_settings_win(var_close, var_src, var_lang),
               kind="primary", height=33, pad=24, parent_bg=BG).pack(side="right")
        uk.Btn(btns, "取消", w.destroy, kind="secondary", height=33, pad=20,
               parent_bg=BG).pack(side="right", padx=(0, 10))
        uk.Btn(btns, "恢复默认", self._reset_settings_win, kind="ghost", height=33,
               pad=16, parent_bg=BG).pack(side="left")

        w.update_idletasks()
        px = self.root.winfo_rootx() + (self.root.winfo_width() - w.winfo_width()) // 2
        py_ = self.root.winfo_rooty() + (self.root.winfo_height() - w.winfo_height()) // 3
        w.geometry(f"+{max(0, px)}+{max(0, py_)}")
        w.grab_set()
        for _d in (60, 250):
            w.after(_d, lambda: uk.dark_titlebar(w))

    def _reset_settings_win(self):
        try:
            self.var_auto.set(False)
        except Exception:
            pass
        try:
            self._var_close.set("minimize")
        except Exception:
            pass
        try:
            self._var_src.set("auto")
        except Exception:
            pass
        for attr, val in (("_var_auto_connect", False), ("_var_auto_heal", True),
                          ("_var_auto_update_subs", False), ("_var_sub_hours", "6"),
                          ("_var_auto_download_update", False), ("_var_kernel_urltest", False)):
            try:
                getattr(self, attr).set(val)
            except Exception:
                pass

    def _save_settings_win(self, var_close, var_src=None, var_lang=None):
        v = bool(self.var_auto.get())
        old_auto = F.autostart_enabled()
        if v != old_auto:
            try:
                F.set_autostart(v, self._autostart_cmd() if v else "")
                self._log("开机自启已" + ("开启（下次登录自动运行）" if v else "关闭"), "ok")
            except Exception as e:
                self.var_auto.set(old_auto)
                self._log(T("设置自启失败: {}").format(e), "err")
                messagebox.showwarning("设置", "开机自启没有写入成功：\n" + str(e))
                return
        mode = var_close.get()
        old_mode = self.settings.get("close_action", "minimize")
        self.settings["close_action"] = mode
        if var_src is not None:
            src = var_src.get()
            if src not in ("auto", "direct", "mirror"):
                src = "auto"
            old_src = self.settings.get("update_source", "auto")
            self.settings["update_source"] = src
            if src != old_src:
                self._log("更新源：已改为「" + {
                    "auto": "自动（直连 + 镜像）",
                    "direct": "只走 GitHub 直连",
                    "mirror": "只走加速镜像"}[src] + "」", "cfg")
        if var_lang is not None:
            lg = var_lang.get()
            if lg in i18n.LANG_NAMES:
                old_lang = self.settings.get("lang") or i18n.get_lang()
                self.settings["lang"] = lg
                if lg != old_lang:
                    self._log(T("界面语言：{}（重启后生效）").format(i18n.LANG_NAMES[lg]), "cfg")
        for attr, key in (("_var_auto_connect", "auto_connect"), ("_var_auto_heal", "auto_heal"),
                          ("_var_auto_update_subs", "auto_update_subs"),
                          ("_var_auto_download_update", "auto_download_update"),
                          ("_var_kernel_urltest", "kernel_urltest")):
            try:
                self.settings[key] = bool(getattr(self, attr).get())
            except Exception:
                pass
        try:
            hrs = float(str(self._var_sub_hours.get()).strip())
            if not (1 <= hrs <= 168):
                raise ValueError
            self.settings["sub_update_hours"] = hrs
        except Exception:
            self._log("订阅更新间隔无效，保持原值", "warn")
        F.save_settings(self.settings)
        if mode != old_mode:
            self._log(T("关闭行为：已改为「{}」").format(
                T({"minimize": "最小化到托盘", "quit": "直接退出"}.get(mode, "最小化到托盘"))), "cfg")
        try:
            self._settings_win.destroy()
        except Exception:
            pass
        self._set_status("设置已保存")

    def on_tun_help(self):
        messagebox.showinfo(T("TUN 模式是什么"), T(TUN_TIP))

    def on_toggle_tun(self):
        v = bool(self.var_tun.get())
        if v and not F.is_admin():
            self.var_tun.set(False)
            if messagebox.askyesno("需要管理员", "TUN 模式需要管理员权限，现在以管理员身份重启？"):
                self._relaunch_admin()
            return
        self.settings["tun"] = v
        F.save_settings(self.settings)
        self._log(T("TUN 模式已开启（重连生效）") if v else T("TUN 模式已关闭（重连生效）"))

    def _relaunch_admin(self):
        try:
            if getattr(sys, "frozen", False):
                exe, params = os.path.abspath(sys.executable), ""
            else:
                exe, params = sys.executable, f'"{os.path.abspath(__file__)}"'
            ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, HERE, 1)
            self.root.after(500, self.root.destroy)
        except Exception as e:
            self._log(T("提权失败: {}").format(e), "err")

    # -------------------------------------------------------------- 测速
    def on_test_one(self):
        if not self.connected:
            messagebox.showinfo("提示", "先连接一个节点再测延迟")
            return
        idx = self.current_idx

        def work():
            self._set_status("测延迟…")
            d, err = F.test_delay("proxy", self.settings)
            if d:
                self.delays[idx] = d
                self.q.put(("delay", (idx, d)))
                self._log(T("延迟 {} ms").format(d), "ok")
                self._set_status(T("延迟 {} ms").format(d))
            else:
                self.delays[idx] = 0
                self.q.put(("delay", (idx, 0)))
                self._log(T("延迟测试失败: {}").format(err), "err")
                self._set_status("节点不通")

        threading.Thread(target=work, daemon=True).start()

    def on_test_batch(self):
        if self.busy:
            return
        if not self.nodes:
            return
        if self.connected:
            if not messagebox.askyesno("需要断开", "批量测速会先断开当前连接，继续？"):
                return
            self.on_disconnect()
            time.sleep(1.2)
        # 按当前筛选/排序后的前 50 个测试，而不是永远测全库最前面 50 个
        indices = self._filtered_indices()[:50]
        if not indices:
            indices = list(range(min(50, len(self.nodes))))
        n = len(indices)
        self.busy = True
        self._log(T("开始批量测速（前 {} 个），约 1 分钟…").format(n), "hl")
        self._set_status("批量测速中…")
        self.q.put(("btn", ("btn_testall", "disabled")))

        def work():
            subset = [self.nodes[i] for i in indices]
            cnt = {"ok": 0, "bad": 0}

            def on_res(k, d):
                gi = indices[k]
                self.q.put(("delay", (gi, d if d else 0)))
                cnt["ok" if d else "bad"] += 1

            try:
                F.batch_test(subset, on_result=on_res, url=self.settings.get("test_url") or None,
                             concurrency=int(self.settings.get("batch_concurrency", 16) or 16),
                             timeout_ms=int(self.settings.get("test_timeout_ms", 6000) or 6000))
            except Exception as e:
                self._log(T("批量测速出错: {}").format(e), "err")
            self._log(T("测速完成: 可用 {} / 不通 {}").format(cnt['ok'], cnt['bad']), "ok" if cnt['ok'] > 0 else "err")
            self._set_status(T("测速完成，可用 {} 个").format(cnt['ok']))
            try:
                F.save_nodes(self.nodes)
            except Exception:
                pass
            self.busy = False
            self.q.put(("btn", ("btn_testall", "normal")))

        threading.Thread(target=work, daemon=True).start()

    def on_smart(self, auto=False):
        if not auto:
            self._smart_retry = 0
            self._smart_tried = set()
        if self.busy:
            return
        if not self.nodes:
            messagebox.showinfo("提示", "还没有节点，先点「获取免费节点」")
            return
        policy = (self.settings.get("policy_mode") or "auto").strip().lower()
        if policy == "manual" and not auto:
            idx = self.selected()
            if idx is None and self.current_idx is not None:
                idx = self.current_idx
            if idx is not None:
                self._log("策略组：手动模式，连接所选节点", "hl")
                self._connect_idx(idx)
                return
        if self.connected:
            self.on_disconnect()
            time.sleep(1.2)
        self.busy = True
        self._conn_busy = True
        self._conn_gen = getattr(self, "_conn_gen", 0) + 1
        gen = self._conn_gen
        self.q.put(("state", (False, "连接中…")))
        self._log("智能连接：先测一批节点，挑最快的…", "hl")
        self._set_status("正在挑最快的节点…")
        self.q.put(("btn", ("btn_smart", "disabled")))

        def work():
            tried = 0
            # 候选池：先用本次已测可用的，再按历史带宽，再随机补满 60 个；
            # 每次重试都换一批没抽过的节点，避免多次抽到同一批死节点。
            now = time.time()
            tried_set = getattr(self, "_smart_tried", None)
            if tried_set is None:
                self._smart_tried = tried_set = set()
            alive_all = [i for i in range(len(self.nodes))
                         if now - self._ban.get(self.nodes[i].get("_id") or "", 0) > 600]
            alive = [i for i in alive_all if not self.nodes[i].get("_dead") and not self._is_cooling(i)]
            if not alive:
                alive = [i for i in alive_all if not self.nodes[i].get("_dead")]
            if not alive:
                alive = alive_all
            psub = (self.settings.get("policy_sub") or "").strip()
            if psub:
                filtered = [i for i in alive if self.nodes[i].get("_sub_name") == psub]
                if filtered:
                    alive = filtered
                    self._log(T("策略组：仅使用订阅「{}」的节点").format(psub), "hl")
                else:
                    self._log("策略组指定的订阅没有可用节点，退回全部节点", "warn")
            fresh = [i for i in alive if i not in tried_set]
            if not fresh:
                tried_set.clear()
                fresh = list(alive)
            pool = []
            # 1) 本次会话已测出可用的节点最优先
            known = [i for i in fresh if isinstance(self.delays.get(i), (int, float)) and self.delays.get(i) > 0]
            known.sort(key=lambda i: self.delays.get(i, 99999))
            pool.extend(known[:16])
            # 2) 历史带宽高的其次
            rated = [i for i in fresh if i not in pool and self._speed_of(i) > 0]
            rated.sort(key=lambda i: -self._route_score(i))
            pool.extend(rated[:24])
            # 3) 其余按历史延迟优先，再随机补满 60 个
            rest = [i for i in fresh if i not in pool]
            def _fill_key(i):
                dl = self.delays.get(i)
                return (dl is None, dl or 99999, -self._route_score(i))
            rest.sort(key=_fill_key)
            if len(pool) < 60:
                pool.extend(self._stratified_pick(rest, 60 - len(pool)))
            pool = pool[:60]
            for i in pool:
                tried_set.add(i)
            self._log(T("候选 {} 个（历史带宽优先），先测延迟…").format(len(pool)), "hl")
            subset = [self.nodes[i] for i in pool]

            def on_res(k, d):
                self.q.put(("delay", (pool[k], d if d else 0)))

            try:
                res = F.batch_test(subset, on_result=on_res, url=self.settings.get("test_url") or None,
                                   concurrency=int(self.settings.get("batch_concurrency", 16) or 16),
                                   timeout_ms=int(self.settings.get("test_timeout_ms", 6000) or 6000))
            except Exception as e:
                self._log(T("测速失败: {}").format(e), "err")
                res = {}
            if gen != self._conn_gen:
                return
            tried = len(res)

            cands = [(pool[k], d) for k, d in res.items() if d]
            cands.sort(key=lambda x: x[1])
            cands = cands[:8]        # 多留两个决赛选手，实测带宽再淘汰
            if cands:
                try:
                    F.note_source_alive([self.nodes[i] for i, _d in cands])
                except Exception:
                    pass
            if not cands:
                # 一个都不通 —— 自动换一批节点再挑一次，不用人管
                if getattr(self, "_smart_retry", 0) < 4:
                    self._smart_retry = getattr(self, "_smart_retry", 0) + 1
                    if self._smart_retry == 1:
                        self._log(T("测了 {} 个全不通，自动刷新节点库再挑…").format(tried), "warn")
                        self._set_status("节点全不通，正在刷新节点…")
                        try:
                            objs, _rep = F.fetch_free_nodes(log=self._log)
                            if objs:
                                objs.sort(key=proto_rank)
                                added = F.add_nodes(objs, self.nodes)
                                F.save_nodes(self.nodes)
                                self.q.put(("tree", None))
                                self._log(T("刷新到 {} 个，新增 {} 个，重新挑…").format(len(objs), added), "ok")
                            else:
                                self._log("没抓到新节点", "err")
                        except Exception as e:
                            self._log(T("刷新节点失败: {}").format(e), "err")
                    else:
                        self._log("再换一批候选节点重试…", "hl")
                        self._set_status("正在换一批节点重试…")
                    self.busy = False
                    self._conn_busy = False
                    self.q.put(("state", (False, "未连接")))
                    self.q.put(("btn", ("btn_smart", "normal")))
                    self.q.put(("smart_retry", None))
                    return
                self._smart_retry = 0
                self.busy = False
                self._conn_busy = False
                self.q.put(("state", (False, "未连接")))
                self.q.put(("btn", ("btn_smart", "normal")))
                self._log(T("连续抽检 {} 个都没通，免费节点可用率很低，稍后再试或导入订阅").format(tried), "err")
                self._set_status("没有可用节点")
                return

            # 第二轮：带宽决赛（延迟最低的 6 个，实测下载速度）
            self._log(T("延迟最低的 {} 个进决赛，实测带宽…").format(len(cands)), "hl")
            self._set_status("决赛：实测带宽…")
            sub = [self.nodes[i] for i, _ in cands]

            def on_sp(k, kb):
                self.q.put(("speed", (cands[k][0], kb)))

            try:
                sp = F.test_speed(sub, seconds=5, threads=1, concurrency=3, on_result=on_sp)
            except Exception as e:
                self._log(T("带宽测试失败: {}").format(e), "err")
                sp = {}
            if gen != self._conn_gen:
                return

            ranked = []
            for k, (idx, d) in enumerate(cands):
                kb = sp.get(k, 0) or 0
                mb = kb / 1024.0
                # 带宽为主、延迟为辅：1 MB/s ≈ 100 分，500ms 延迟只扣 25 分
                score = (min(mb, 4.0) * 100 - min(d, 600) / 20.0
                         + self._stability_of(self.nodes[idx]) * 15.0)
                ranked.append((score, idx, d, mb))
            ranked.sort(key=lambda x: -x[0])
            self.busy = False
            self._conn_busy = False
            self.q.put(("state", (False, "未连接")))
            self.q.put(("btn", ("btn_smart", "normal")))
            if not ranked:
                self._log(T("测了 {} 个都没通，再点一次「获取免费节点」换一批").format(tried), "err")
                self._set_status("没有可用节点")
                return
            good = [r for r in ranked if r[3] >= MIN_SPEED_MB]
            if good:
                if policy == "balance" and len(good) > 1:
                    self._balance_turn = getattr(self, "_balance_turn", 0) + 1
                    pick = good[self._balance_turn % len(good)]
                    good = [pick] + [r for r in good if r is not pick]
                _, idx, d, mb = good[0]
                if len(good) < len(ranked):
                    self._log(T("跳过 {} 个低于 {:.1f} MB/s 的慢节点").format(len(ranked) - len(good), MIN_SPEED_MB), "hl")
            else:
                _, idx, d, mb = ranked[0]
                self._log(T("候选节点都低于 {:.1f} MB/s，先用最快的").format(MIN_SPEED_MB), "warn")
            # 备用队列：主节点不通或实测太慢时自动往下试
            self.fallback = [r[1] for r in ranked if r[1] != idx]
            self._slow_switches = 0
            self.q.put(("speed", (idx, mb * 1024)))
            self._smart_tried.clear()
            F.save_nodes(self.nodes)
            self._log(f"选定: {F.clean_name(self.nodes[idx].get('_name',''))}  "
                      f"{d} ms / {mb:.2f} MB/s，开始连接", "ok")
            if gen != self._conn_gen:
                return
            self._conn_busy = False
            self._connect_idx(idx)

        threading.Thread(target=work, daemon=True).start()

    # -------------------------------------------------------------- 兜底
    def _fix_stale_proxy(self):
        """上次被强杀会留下系统代理，导致整机上不了网，启动时自动擦掉"""
        try:
            port = int(self.settings.get("mixed_port", 7890))
            if _proxy_matches_local(port) and not self.kernel.port_busy(port):
                F.set_system_proxy(enable=False)
                self._log("检测到上次残留的系统代理，已自动关掉", "warn")
        except Exception:
            pass

    # -------------------------------------------------------------- 退出
    # -------------------------------------------------------------- 重启 / 更新
    def _stop_all(self):
        try:
            if self.connected:
                self.kernel.stop()
        except Exception:
            pass
        try:
            F.set_system_proxy(enable=False)
        except Exception:
            pass
        self.connected = False

    def _self_cmd(self):
        if getattr(sys, "frozen", False):
            return [sys.executable]
        return [sys.executable, os.path.join(HERE, "app.py")]

    def on_restart(self):
        if not messagebox.askyesno(T("重启程序"), T(RESTART_TIP)):
            return
        self._log("正在重启程序…", "hl")
        self._set_status("正在重启…")
        self._stop_all()
        try:
            subprocess.Popen(self._self_cmd(), cwd=HERE, close_fds=True,
                             creationflags=0x00000008)
        except Exception as e:
            self._log("重启失败: " + str(e), "err")
            self._set_status("重启失败")
            return
        self.root.destroy()

    def _auto_refresh_nodes(self):
        """节点太少或太旧就静默抓一次；每 2 小时复查，程序开着也会持续找新节点"""
        try:
            if not self.connected and not self.busy:
                need = 0
                if not self.nodes:
                    need = 1
                    self._log("节点库是空的，自动抓取免费节点…", "warn")
                elif len(self.nodes) < 500:
                    need = 1
                    self._log(T("库里只有 {} 个节点，自动扩充…").format(len(self.nodes)), "warn")
                else:
                    try:
                        age = time.time() - os.path.getmtime(F.NODES_FILE)
                        if age > 4 * 3600:
                            need = 1
                            self._log("节点库超过 4 小时没更新，后台找新节点…", "warn")
                    except Exception:
                        need = 1
                if need:
                    self.on_fetch_free()
        finally:
            self.root.after(2 * 3600 * 1000, self._auto_refresh_nodes)

    def _draw_dl_bar(self, pct=None):
        try:
            cv = self.pb_update
            if pct is None:
                pct = float(self.var_dl_progress.get())
            pct = max(0.0, min(100.0, float(pct)))
            w = max(80, cv.winfo_width())
            h = max(18, cv.winfo_height())
            cv.delete("all")
            drawn = False
            try:
                from PIL import Image, ImageDraw, ImageTk
                S = 3
                im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                r = 9 * S
                d.rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=r,
                                    fill=(22, 30, 43, 255),
                                    outline=(54, 69, 92, 255), width=S)
                pad = 2 * S
                fw = int((w * S - 2 * pad) * pct / 100.0)
                if fw > 0:
                    rr = min(r - pad, max(1, fw // 2))
                    fill = (77, 159, 255, 255) if pct < 100 else (61, 220, 151, 255)
                    d.rounded_rectangle([pad, pad, pad + fw, h * S - pad],
                                        radius=rr, fill=fill)
                im = im.resize((w, h), Image.LANCZOS)
                cv._bg_photo = ImageTk.PhotoImage(im)
                cv.create_image(0, 0, image=cv._bg_photo, anchor="nw")
                drawn = True
            except Exception:
                drawn = False
            if not drawn:
                cv.create_rectangle(0, 0, w, h, fill="#161e2b", outline="#36455c")
                if pct > 0:
                    cv.create_rectangle(2, 2, 2 + (w - 4) * pct / 100.0, h - 2,
                                        fill=ACCENT, outline="")
            detail = getattr(self, "_dl_detail", "")
            txt = ("%d%%" % round(pct)) + ("   " + detail if detail else "")
            cv.create_text(w / 2, h / 2 - 1, text=txt, fill="#f4f8ff",
                           font=("Microsoft YaHei UI", 8, "bold"))
        except Exception:
            pass

    def _show_dl_bar(self, show=True):
        try:
            cv = self.pb_update
            if show:
                if not getattr(cv, "_shown", False):
                    cv.pack(side="right", padx=(8, 0))
                    cv._shown = True
                self._draw_dl_bar()
            else:
                if getattr(cv, "_shown", False):
                    cv.pack_forget()
                    cv._shown = False
        except Exception:
            pass

    def _set_dl_progress(self, pct, show=True, detail=None):
        try:
            self.var_dl_progress.set(float(pct))
        except Exception:
            pass
        if detail is not None:
            self._dl_detail = str(detail)
        elif float(pct) <= 0:
            self._dl_detail = ""
        self._show_dl_bar(show)
        self._draw_dl_bar(pct)

    def on_check_update(self):
        if getattr(self, "_busy_update", False):
            return
        self._busy_update = True
        self._cancel_update = False
        try:
            self.var_dl_progress.set(0)
        except Exception:
            pass
        self._show_dl_bar(False)
        self.btn_update.configure(text=T("检查中…"), state="disabled")
        self.btn_cancel_update.configure(text=T("取消更新"), state="normal")
        self._set_status("正在检查更新…")
        threading.Thread(target=self._check_update_worker, args=(True,), daemon=True).start()

    def on_cancel_update(self):
        if not getattr(self, "_busy_update", False):
            return
        self._cancel_update = True
        self.btn_cancel_update.configure(text=T("正在取消…"), state="disabled")
        self._set_status("正在取消更新…")
        self._log("正在取消更新…", "warn")

    def _set_update_idle(self):
        self._busy_update = False
        self._cancel_update = False
        self.btn_update.configure(text=T("检查更新"), state="normal")
        self.btn_cancel_update.configure(text=T("取消更新"), state="disabled")

    def _update_sources(self):
        """按设置返回本次要用的源列表：空串=GitHub 直连"""
        mode = self.settings.get("update_source") or "auto"
        if mode == "direct":
            return [""]
        mirrors = [m for m in MIRRORS if m]
        if mode == "mirror":
            return mirrors or [""]
        return list(MIRRORS)

    def _check_update_worker(self, manual):
        try:
            data, src = http_json_multi(
                UPDATE_API, timeout=14, mirrors=self._update_sources(),
                should_stop=lambda: getattr(self, "_cancel_update", False))
            if src != "GitHub 直连":
                self.q.put(("log", (T("更新检查走镜像：") + src, "dim")))
        except Exception as e:
            if manual:
                if getattr(self, "_cancel_update", False):
                    self.q.put(("update", ("cancelled", None)))
                else:
                    self.q.put(("update", ("err", str(e))))
            return
        if getattr(self, "_cancel_update", False):
            if manual:
                self.q.put(("update", ("cancelled", None)))
            return
        tag = str(data.get("tag_name", "")).lstrip("vV") or "0"
        if not is_newer(tag, APP_VERSION):
            self.q.put(("update", ("latest", manual)))
            return
        setup = None
        checksum = None
        for a in data.get("assets", []) or []:
            nm = str(a.get("name", "")).lower()
            if setup is None and nm.endswith("-setup.exe"):
                setup = a
            if checksum is None and ("sha256" in nm or "checksum" in nm):
                checksum = a
        self.q.put(("update", ("new", {
            "tag": tag, "setup": setup, "checksum": checksum,
            "body": data.get("body") or "", "manual": manual,
            "page": data.get("html_url") or UPDATE_PAGE})))

    def _on_update_msg(self, payload):
        kind = payload[0]
        if kind == "btntext":
            # 下载线程每 2% 推一次百分比，只改按钮文字，不碰其它控件
            try:
                self.btn_update.configure(text=str(payload[1]), state="disabled")
            except Exception:
                pass
            return
        if kind == "dlcancel":
            self._set_update_idle()
            self._set_dl_progress(0, False)
            self._set_status("已取消更新")
            self._log("已取消更新", "warn")
            return
        if kind == "cancelled":
            self._set_update_idle()
            self._set_status("已取消更新")
            self._log("已取消更新", "warn")
            return
        if kind == "err":
            self._set_update_idle()
            self._set_status("检查更新失败，网络不通")
            self._log("检查更新失败: " + str(payload[1]), "err")
            mode = self.settings.get("update_source") or "auto"
            _tip = {
                "direct": "现在设置的是「只走 GitHub 直连」。\n"
                          "网络不好时可以到设置里改成「自动」或「只走加速镜像」。",
                "mirror": "现在设置的是「只走加速镜像」，镜像也没连上。\n"
                          "可以到设置里改成「自动」，让程序也试试直连。",
            }.get(mode, "先点「智能连接」连上节点，再点检查更新。\n"
                        "（连上节点后流量走加速器，通常就能访问 GitHub 了）")
            messagebox.showwarning("检查更新", T("连不上更新服务器。") + "\n\n" + T(_tip))
            return
        if kind == "latest":
            manual = payload[1]
            self._set_update_idle()
            self._set_status(T("已是最新版本 v") + APP_VERSION)
            if manual:
                self._log(T("已是最新版本 v") + APP_VERSION, "ok")
                messagebox.showinfo(T("检查更新"), T("当前已是最新版本 v") + APP_VERSION)
            return
        if kind == "new":
            info = payload[1]
            self._busy_update = False
            self._cancel_update = False
            self.btn_cancel_update.configure(text=T("取消更新"), state="disabled")
            self.btn_update.configure(text=T("更新到 v") + info["tag"], state="normal")
            self._set_status("发现新版本 v" + info["tag"])
            self._log("发现新版本 v" + info["tag"] + "（当前 v" + APP_VERSION + "）", "hl")
            if info.get("manual"):
                notes = (info.get("body") or "").strip()
                msg = ("发现新版本 v" + info["tag"] + "\n当前 v" + APP_VERSION)
                if notes:
                    msg += "\n\n" + notes[:700]
                msg += "\n\n现在下载并安装？"
                if messagebox.askyesno("发现新版本", msg):
                    self._start_update(info)
            elif self.settings.get("auto_download_update", False):
                self._log("发现新版本 v" + info["tag"] + "，自动静默下载…", "hl")
                self._start_update(info)
            return
        if kind == "dlerr":
            self._set_update_idle()
            self._set_dl_progress(0, False)
            self._set_status("下载失败")
            self._log("下载失败: " + str(payload[1]), "err")
            messagebox.showerror("下载失败", str(payload[1]))
            return
        if kind == "ready":
            info, dest = payload[1]
            self._busy_update = False
            self._cancel_update = False
            self._set_dl_progress(100, True)
            try: self.root.after(800, lambda: self._show_dl_bar(False))
            except Exception: pass
            self.btn_cancel_update.configure(text=T("取消更新"), state="disabled")
            if not messagebox.askyesno(
                    "安装更新",
                    "安装包下载完成。\n\n点「是」后程序关闭并自动安装，装完自动打开新版本。"):
                self._ready_update_path = dest
                self._ready_update_tag = info.get("tag", "")
                self.btn_update.configure(text=T("更新到 v") + info["tag"], state="normal")
                self.btn_install_ready.configure(
                    text=T("安装更新") + (" v" + info["tag"] if info.get("tag") else ""),
                    state="normal")
                try:
                    if not self.btn_install_ready.winfo_ismapped():
                        self.btn_install_ready.pack(side="right", before=self.btn_star, padx=14)
                except Exception:
                    pass
                self._set_status(T("更新已下载，点「安装更新」可安装"))
                return
            self._apply_update(dest)

    def _install_ready_update(self):
        path = getattr(self, "_ready_update_path", None)
        if path and os.path.exists(path):
            self._apply_update(path)
        else:
            self._ready_update_path = None
            try:
                self.btn_install_ready.pack_forget()
            except Exception:
                pass
            self._set_status(T("安装包不存在，请重新下载更新"))

    def _start_update(self, info):
        if getattr(self, "_busy_update", False):
            return
        self._dl_detail = ""
        self._set_dl_progress(0, True)
        setup = info.get("setup")
        if not setup:
            self._log("该版本没有安装包，打开下载页", "warn")
            try:
                os.startfile(info.get("page") or UPDATE_PAGE)
            except Exception as e:
                self._log("打开下载页失败: " + str(e), "err")
            return
        self._busy_update = True
        self._cancel_update = False
        self.btn_update.configure(text=T("下载中…"), state="disabled")
        self.btn_cancel_update.configure(text=T("取消更新"), state="normal")
        threading.Thread(target=self._download_update, args=(info,), daemon=True).start()

    def _download_update(self, info):
        setup = info["setup"]
        url = setup.get("browser_download_url") or ""
        name = setup.get("name") or ("Cloudisle-" + info["tag"] + "-Setup.exe")
        dest = os.path.join(os.environ.get("TEMP") or HERE, name)
        self._set_status(T("开始下载 {}").format(name))
        self._log(T("开始下载"), "hl")
        expect = int(setup.get("size") or 0)
        last_err = None

        def gave_up():
            return getattr(self, "_cancel_update", False)

        def _finish_verify():
            size = os.path.getsize(dest)
            if size < 1024 or (expect and size < expect):
                raise IOError("下载不完整（%d/%d 字节）" % (size, expect or size))
            self._log(T("下载完成"), "ok")
            if not self.settings.get("verify_update", True):
                return
            ck = info.get("checksum")
            if not (ck and ck.get("browser_download_url")):
                self._log("该版本未提供 SHA256 校验文件，跳过校验", "warn")
                return
            curl = ck.get("browser_download_url")
            txt = None
            for b in self._update_sources():
                for up in ((True,) if b else (True, False)):
                    try:
                        reqc = urllib.request.Request(b + curl, headers={"User-Agent": "Cloudisle"})
                        with _opener(up).open(reqc, timeout=20) as rc:
                            txt = rc.read().decode("utf-8", "replace")
                        if txt:
                            break
                    except Exception:
                        continue
                if txt:
                    break
            if not txt:
                self._log("无法下载校验文件，跳过 SHA256 校验", "warn")
                return
            okc, msgc = X.verify_file(dest, txt)
            self._log(msgc, "ok" if okc else "err")
            if not okc:
                try:
                    os.remove(dest)
                except Exception:
                    pass
                raise IOError("安装包校验失败: " + msgc)

        for base in self._update_sources():
            if gave_up():
                break
            for use_proxy in ((True,) if base else (True, False)):
                if gave_up():
                    break
                # 每个源最多尝试两次；第一次超时会保留已下载的部分，第二次用 Range 续传
                for attempt in range(2):
                    if gave_up():
                        break
                    try:
                        existing = os.path.getsize(dest) if os.path.exists(dest) else 0
                        if expect and existing >= expect:
                            existing = 0
                        headers = {"User-Agent": "Cloudisle"}
                        if existing > 0:
                            headers["Range"] = "bytes=%d-" % existing
                        req = urllib.request.Request(base + url, headers=headers)
                        t0 = time.time()
                        got = existing
                        mark = existing
                        with _opener(use_proxy).open(req, timeout=30) as r, open(dest, "ab" if existing > 0 else "wb") as f:
                            status = getattr(r, "status", 200) or 200
                            if existing > 0 and status != 206:
                                # 服务器不支持断点续传，清空后从头来
                                f.seek(0)
                                f.truncate(0)
                                existing = 0
                                got = 0
                                mark = 0
                            clen = int(r.headers.get("Content-Length") or 0)
                            if status == 206:
                                cr = r.headers.get("Content-Range") or ""
                                mm = re.search(r"/(\d+)\s*$", cr)
                                total = int(mm.group(1)) if mm else (expect or (existing + clen))
                            else:
                                total = clen or expect or 0
                            reader = getattr(r, "read1", r.read)
                            while True:
                                if gave_up():
                                    raise IOError("用户取消")
                                buf = reader(65536)
                                if not buf:
                                    break
                                f.write(buf)
                                got += len(buf)
                                step = max(min(total // 50, 512 * 1024), 64 * 1024) if total else 512 * 1024
                                if got - mark >= step:
                                    mark = got
                                    dt = max(time.time() - t0, 0.1)
                                    speed = got / dt / 1048576.0
                                    if total:
                                        pct = min(100, int(got * 100 // total))
                                        self.q.put(("dlstatus",
                                                    "下载中 %d%%（%.1f/%.1f MB，%.2f MB/s）"
                                                    % (pct, got / 1048576.0, total / 1048576.0, speed)))
                                        self.q.put(("btntext", ("更新 %d%%" % pct,)))
                                        self.q.put(("dlprogress", (pct,
                                                    "%.1f/%.1f MB · %.2f MB/s"
                                                    % (got / 1048576.0, total / 1048576.0, speed))))
                                    else:
                                        self.q.put(("dlstatus",
                                                    "下载中 %.1f MB（%.2f MB/s）"
                                                    % (got / 1048576.0, speed)))
                                        self.q.put(("dlprogress", (0,
                                                    "%.1f MB · %.2f MB/s"
                                                    % (got / 1048576.0, speed))))
                        _finish_verify()
                        self.q.put(("update", ("ready", (info, dest))))
                        return
                    except Exception as e:
                        last_err = e
                        if gave_up():
                            self.q.put(("update", ("dlcancel", None)))
                            return
                        self._log("%s 下载失败（第 %d 次）: %s" % (base or "GitHub 直连", attempt + 1, e), "warn")
                        if attempt == 0:
                            time.sleep(0.5)
                        continue
        self.q.put(("update", ("dlerr", str(last_err))))

    def _apply_update(self, setup_path):
        self._log("准备安装更新，即将退出…", "hl")
        self._set_status("正在安装更新…")
        try:
            os.makedirs(X.BACKUP_DIR, exist_ok=True)
            bpath = os.path.join(X.BACKUP_DIR, "pre-update-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
            X.export_backup(bpath)
            self._log(T("已备份当前配置: ") + bpath, "ok")
        except Exception as e:
            self._log("更新前备份配置失败: " + str(e), "warn")
        self._stop_all()
        pid = os.getpid()
        try:
            subprocess.Popen(
                [setup_path, "--dir", HERE, "--wait-pid", str(pid), "--auto-finish"],
                cwd=os.path.dirname(setup_path) or HERE,
                close_fds=True, creationflags=0x00000008)
        except Exception as e:
            self._log("启动安装器失败: " + str(e), "err")
            self._set_status("启动安装器失败")
            return
        self.root.destroy()

    def on_close(self):
        """点 X 按设置来：缩托盘，或者直接退出"""
        mode = self.settings.get("close_action")
        if mode not in ("minimize", "quit"):
            mode = "minimize"
        if mode == "minimize":
            self._minimize_to_tray()
        else:
            self._do_exit()

    def _do_exit(self):
        """真正退出：断连 + 关代理 + 销毁窗口"""
        try:
            try:
                F.save_nodes(self.nodes)
            except Exception:
                pass
            if self.tray:
                try:
                    self.tray.hide()
                except Exception:
                    pass
            if self.pac_server is not None:
                try:
                    self.pac_server.stop()
                except Exception:
                    pass
                self.pac_server = None
            if self.traffic_monitor is not None:
                try:
                    self.traffic_monitor.stop()
                except Exception:
                    pass
            try:
                tid = int(getattr(self, "_hotkey_tid", 0) or 0)
                if tid:
                    ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)  # WM_QUIT
            except Exception:
                pass
            self._stop_all()
        finally:
            self.root.destroy()

    def _ensure_tray(self):
        """第一次缩托盘时才创建图标，创建失败返回 False"""
        if Tray is None:
            return False
        if self.tray is None:
            try:
                ico = _asset_file("icon.ico")
                self.tray = Tray(sys.executable, T("云屿 · 双击显示"),
                                 self._restore_from_tray, self._quit_from_tray,
                                 icon_path=ico, menu_provider=self._tray_menu,
                                 on_action=self._tray_action,
                                 on_menu_request=lambda: self.q.put(("tray_menu", None)))
            except Exception:
                self.tray = None
                return False
        try:
            return self.tray.show()
        except Exception:
            return False

    def _open_tray_menu(self):
        try:
            items = [(T("显示主窗口"), self._restore_from_tray), None]
            for it in (self._tray_menu() or []):
                if it is None:
                    items.append(None)
                else:
                    key, label = it[0], it[1]
                    items.append((label, lambda k=key: self._tray_action(k)))
            items += [None, (T("退出 云屿"), self._quit_from_tray)]
            old = getattr(self, "_tray_ctx_menu", None)
            if old is not None:
                old.close()
            self._tray_ctx_menu = uk.ContextMenu(self.root, items, close_on_focus=False)
            self._tray_ctx_menu.popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        except Exception:
            pass

    def _tray_menu(self):
        """右键托盘菜单：连接/断开、开关、常用节点、工具箱入口"""
        out = []
        out.append(("connect", T("智能连接")))
        if self.connected:
            out.append(("disconnect", T("断开连接")))
        out.append(None)
        mark = lambda b: "✓ " if b else "    "
        out.append(("toggle_proxy", mark(self.settings.get("system_proxy", True)) + T("系统代理")))
        tun_admin = False
        try:
            tun_admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
        except Exception:
            pass
        if tun_admin:
            out.append(("toggle_tun", mark(self.settings.get("tun", False)) + T("TUN 模式")))
        else:
            out.append(("toggle_tun", T("TUN 模式（需管理员）"), True))
        out.append(("toggle_auto", mark(self.settings.get("auto_connect", False)) + T("启动自动连接")))
        # 常用节点：按评分取前 5 个可用或历史可用
        try:
            nodes = self._filtered_indices() if not self.var_search.get().strip() else list(range(len(F.load_nodes())))
        except Exception:
            nodes = []
        nodes = [i for i in nodes if i < len(self.nodes)]
        nodes.sort(key=lambda i: -self._route_score(i))
        if nodes:
            out.append(None)
            for i in nodes[:5]:
                n = self.nodes[i]
                nm = i18n.localize_node(n.get("_name") or n.get("name") or n.get("ps") or f"node {i+1}")
                if len(nm) > 24:
                    nm = nm[:23] + "…"
                out.append((f"node|{i}", T("连接：") + nm))
        out.append(None)
        out.append(("test_current", T("测试当前节点")))
        out.append(("next_node", T("下一个节点")))
        out.append(("toggle_bg_inspect", mark(self.settings.get("bg_inspect", False)) + T("后台巡检")))
        out.append(None)
        out.append(("mini", T("迷你面板")))
        out.append(("toolbox", T("工具箱")))
        return out

    def _tray_action(self, key):
        if key == "connect":
            self.on_smart()
        elif key == "disconnect":
            self.on_disconnect()
        elif key in ("toggle_proxy", "toggle_tun"):
            k = "system_proxy" if key == "toggle_proxy" else "tun"
            if k == "tun" and not (ctypes.windll.shell32.IsUserAnAdmin() != 0):
                self._log(T("TUN 模式需要管理员权限，请以管理员身份运行云屿"), "warn")
                return
            self.settings[k] = not bool(self.settings.get(k, False))
            F.save_settings(self.settings)
            try:
                (self.var_proxy if k == "system_proxy" else self.var_tun).set(bool(self.settings[k]))
            except Exception:
                pass
            self._log(T("托盘开关已切换（重连后生效）"), "hl")
        elif key == "toggle_auto":
            self.settings["auto_connect"] = not bool(self.settings.get("auto_connect", False))
            F.save_settings(self.settings)
            try:
                self._var_auto_connect.set(bool(self.settings["auto_connect"]))
            except Exception:
                pass
            self._log(T("启动自动连接：") + (T("已开启") if self.settings["auto_connect"] else T("已关闭")), "ok")
        elif key == "test_current":
            if self.connected:
                self.on_test_one()
            else:
                self._log(T("先连接一个节点再测延迟"), "warn")
        elif key == "next_node":
            self._cycle_node(1)
        elif key == "toggle_bg_inspect":
            self.settings["bg_inspect"] = not bool(self.settings.get("bg_inspect", False))
            F.save_settings(self.settings)
            self._log(T("后台巡检：") + (T("已开启") if self.settings["bg_inspect"] else T("已关闭")), "ok")
        elif key == "mini":
            self._toggle_mini()
        elif key == "toolbox":
            self._open_toolbox()
        elif key.startswith("node|"):
            try:
                self._connect_idx(int(key.split("|", 1)[1]))
            except Exception:
                pass

    def _minimize_to_tray(self):
        """缩进右下角托盘，代理保持工作（图标常驻，不反复增删）"""
        try:
            self.root.withdraw()
        except Exception:
            pass
        if not self._ensure_tray():
            try:
                self.root.deiconify()
                self.root.iconify()
            except Exception:
                pass
            self._log("托盘图标没起来，已最小化到任务栏", "err")
            return
        self._log(T("已缩到右下角托盘，点纸飞机图标回来，右键可以退出"), "hl")

    def _restore_from_tray(self):
        """从托盘点回来，同时把托盘图标摘掉，避免任务栏和托盘各一份"""
        try:
            if self.tray is not None:
                self.tray.hide()
        except Exception:
            pass
        try:
            self.root.deiconify()
            self.root.state("normal")
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def _quit_from_tray(self):
        """托盘右键 → 退出"""
        self._do_exit()


_SINGLE_INSTANCE_MUTEX = None


def _single_instance_guard():
    """全局单实例互斥锁；返回句柄或 None（表示已有实例）。"""
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        h = k32.CreateMutexW(None, False, "Local\\Cloudisle_SingleInstance_Mutex")
        if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return None
        return h
    except Exception:
        return True


def _activate_existing_instance():
    try:
        lang = F.load_settings().get("lang") or i18n.detect()
        i18n.set_lang(lang)
    except Exception:
        pass
    try:
        u = ctypes.windll.user32
        for title in (T("云屿"), "云屿", "云嶼", "Cloudisle", "クラウドアイル"):
            h = u.FindWindowW(None, title)
            if h:
                try:
                    u.ShowWindow(h, 9)   # SW_RESTORE
                    u.SetForegroundWindow(h)
                except Exception:
                    pass
                return
    except Exception:
        pass


def main():
    global _SINGLE_INSTANCE_MUTEX
    _SINGLE_INSTANCE_MUTEX = _single_instance_guard()
    if _SINGLE_INSTANCE_MUTEX is None:
        _activate_existing_instance()
        return
    if not os.path.exists(F.CORE):
        ctypes.windll.user32.MessageBoxW(0, "找不到 core\\sing-box.exe。\n\n请运行 setup_core.py 自动下载内核，\n或手动把 sing-box.exe 放进 core 目录。", "云屿", 0x10)
        return
    _start_proxy_watchdog()
    root = tk.Tk()
    try:
        ico = _asset_file("icon.ico")
        if not os.path.exists(ico):
            ico = os.path.join(HERE, "core", "sing-box.exe")
        root.iconbitmap(default=ico)
        set_window_icon(root)
    except Exception:
        pass
    app = App(root)
    # 开机自启时带 --min：直接缩进托盘，不弹窗抢焦点
    if "--min" in sys.argv:
        def _quiet_start():
            try:
                if app._ensure_tray():
                    root.withdraw()
                else:
                    root.iconify()
                    root.after(200, root.iconify)
            except Exception:
                pass
        root.after(1200, _quiet_start)
    mode = os.environ.get("FEIYU_AUTOTEST", "").strip()
    if mode:
        def _auto():
            try:
                root.attributes("-topmost", True)
                root.lift()
                if mode in ("smart", "connect"):
                    app.on_smart()
                elif mode == "import":
                    pass
                elif mode == "settings":
                    app._open_settings()
            except Exception as e:
                print("autotest err", e)
        root.after(1200, _auto)
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--proxy-watchdog":
        _proxy_watchdog(sys.argv[2])
    else:
        main()
