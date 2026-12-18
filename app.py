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
import threading
import time
import tkinter as tk
import webbrowser
import urllib.request
import tkinter.font as tkfont
from tkinter import ttk, simpledialog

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
try:
    from tray import Tray
except Exception:  # 托盘组件缺失时退回任务栏最小化
    Tray = None

APP_VERSION = "1.4.16"
MIN_SPEED_MB = 0.5   # 实测低于这个值就自动换下一个候选
GITHUB_REPO = "1600131288/FeiyuAccel"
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
        self._alive_job = None       # 探活定时器
        self._fail_streak = 0        # 连续探活失败次数
        self._ban = {}               # 失效节点 -> 拉黑时间（免费节点同一批一起死，不拉黑会反复选中）
        self.current_idx = None
        self.busy = False
        self.q = queue.Queue()
        self._busy_update = False
        self._cancel_update = False
        self.tray = None

        root.title(T("云屿"))
        w, h = 1120, 760
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{(sw - w)//2}+{max(0, (sh - h)//2 - 20)}")
        root.minsize(880, 600)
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
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(200, self._drain)
        self.root.after(3000, self._auto_refresh_nodes)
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
        self.btn_cancel_update = uk.Btn(top, "取消更新", self.on_cancel_update,
                                        kind="ghost", height=30)
        self.btn_cancel_update.pack(side="right", padx=(0, 4))
        self.btn_cancel_update.configure(state="disabled")
        self.btn_update = uk.Btn(top, "检查更新", self.on_check_update, kind="ghost", height=30)
        self.btn_update.pack(side="right", padx=(0, 8))
        uk.Btn(top, "重启", self.on_restart, kind="ghost", height=30).pack(side="right", padx=(0, 4))
        uk.Btn(top, "设置", self._open_settings, kind="ghost", height=30).pack(side="right", padx=(0, 4))
        self.btn_star = uk.Btn(top, T("★ 给个 Star"), self._open_star,
                               kind="star", height=30, font=("微软雅黑", 9, "bold"))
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

        mid = ttk.Frame(root, padding=(18, 0, 18, 0))
        mid.pack(fill="both", expand=True)
        wrap = tk.Frame(mid, bg=BORDER, highlightthickness=1, highlightbackground=BORDER)
        wrap.pack(fill="both", expand=True)

        cols = ("name", "proto", "server", "delay", "speed")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        heads = {"name": ("节点名", 420), "proto": ("协议", 105),
                 "server": ("服务器", 320), "delay": ("延迟", 80), "speed": ("实测", 90)}
        for c in cols:
            t, w = heads[c]
            self.tree.heading(c, text=T(t), command=lambda cc=c: self.sort_by(cc))
            self.tree.column(c, width=w, minwidth=60, stretch=(c == "name"),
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
        self.tree.bind("<Double-1>", lambda e: self.on_connect())

        bar = ttk.Frame(root, padding=(18, 10, 18, 4))
        bar.pack(fill="x")
        self.btn_smart = uk.Btn(bar, "智能连接", self.on_smart, kind="primary", height=34, pad=22)
        self.btn_smart.pack(side="left")
        self.btn_conn = uk.Btn(bar, "连接选中", self.on_connect, kind="secondary", height=34, pad=20)
        self.btn_conn.pack(side="left", padx=8)
        self.btn_disc = uk.Btn(bar, "断开", self.on_disconnect, kind="danger", height=34, pad=22)
        self.btn_disc.set_state("disabled")
        self.btn_disc.pack(side="left")
        self.btn_test = uk.Btn(bar, "测延迟", self.on_test_one, kind="ghost", height=34, pad=16)
        self.btn_test.pack(side="left", padx=(14, 0))
        self.btn_testall = uk.Btn(bar, "测速前50", self.on_test_batch, kind="ghost", height=34, pad=16)
        self.btn_testall.pack(side="left", padx=(4, 0))
        uk.Btn(bar, "清空节点", self.on_clear, kind="ghost", height=34, pad=16).pack(side="right")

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

        logwrap = tk.Frame(root, bg=BG, padx=18, pady=0)
        logwrap.pack(fill="both", pady=(0, 8))
        logcard = tk.Frame(logwrap, bg=BORDER, padx=1, pady=1)
        logcard.pack(fill="both", expand=True)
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
        self.txt.tag_configure("ok", foreground=OKC)
        self.txt.tag_configure("err", foreground=BADC)
        self.txt.tag_configure("warn", foreground=WARNC)
        self.txt.tag_configure("star", foreground="#f5c542")   # 和顶部 Star 按钮同色
        self.txt.tag_configure("hl", foreground=ACCENT)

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
                if kind == "log":
                    msg, tag = payload
                    ts = time.strftime("%H:%M:%S")
                    self.txt.configure(state="normal")
                    self.txt.tag_remove("sel", "1.0", "end")
                    self.txt.insert("end", f"[{ts}] {msg}\n", tag or ())
                    self.txt.see("end")
                    self.txt.tag_remove("sel", "1.0", "end")
                    self.txt.configure(state="disabled")
                elif kind == "status":
                    self.status.configure(text=payload)
                elif kind == "alive":
                    d = payload or 0
                    if d:
                        self._fail_streak = 0
                        self._log(T("节点恢复，延迟 {} ms").format(d), "ok")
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
                    if 0 <= idx < len(self.nodes):
                        if d:
                            self.nodes[idx]["_delay"] = d
                        else:
                            self.nodes[idx].pop("_delay", None)
                    self._update_row(idx)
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
        sp = self.speeds.get(idx)
        if sp is None:
            sp = n.get("_speed")
        stxt = "—" if sp is None else (f"{sp:.2f} MB/s" if sp else "×")
        raw = n.get("_name", "")
        try:
            raw = i18n.localize_node(raw)
        except Exception:
            pass
        return (raw[:44], n.get("type", ""),
                f"{n.get('server','')}:{n.get('server_port','')}", dtxt, stxt)

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for i, n in enumerate(self.nodes):
            d = self.delays.get(i)
            tags = ["odd" if i % 2 else "even"]
            if d:
                tags.append("ok")
            elif d == 0:
                tags.append("bad")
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
        if idx == self.current_idx and self.connected:
            tags.append("cur")
        self.tree.item(iid, values=self._row_cells(idx), tags=tuple(tags))

    def sort_by(self, col):
        keymap = {"name": lambda i: self.nodes[i].get("_name", ""),
                  "proto": lambda i: self.nodes[i].get("type", ""),
                  "server": lambda i: self.nodes[i].get("server", ""),
                  "delay": lambda i: (self.delays.get(i) is None,
                                      self.delays.get(i) or 99999),
                  "speed": lambda i: (self._speed_of(i) <= 0,
                                      -self._speed_of(i))}
        order = sorted(range(len(self.nodes)), key=keymap[col])
        self.nodes = [self.nodes[i] for i in order]
        self.delays = {}
        self.speeds = {}
        self.current_idx = None
        F.save_nodes(self.nodes)
        self.refresh_tree()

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

    # -------------------------------------------------------------- 导入
    def on_import_sub(self):
        url = self.var_sub.get().strip()
        if not url:
            messagebox.showinfo("提示", "先把订阅链接填到输入框里")
            return

        def work():
            try:
                if url.startswith("http"):
                    self._log(T("拉取订阅… {}").format(url[:70]))
                    txt = F.fetch_text(url, timeout=30)
                else:
                    txt = url
                objs = F.parse_subscription(txt)
                if not objs:
                    self._log("订阅里没解析出节点，检查链接格式", "err")
                    return
                added = F.add_nodes(objs, self.nodes)
                F.save_nodes(self.nodes)
                self._log(T("导入成功: 解析 {} 个，新增 {} 个").format(len(objs), added), "ok")
                self.q.put(("tree", None))
            except Exception as e:
                self._log(T("导入失败: {}").format(e), "err")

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
        win.bind("<Control-Return>", ok)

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
            added = F.add_nodes(objs, self.nodes)
            F.save_nodes(self.nodes)
            self._log(T("抓取完成: {} 个节点，新增 {} 个进库").format(len(objs), added), "ok")
            self.q.put(("tree", None))
            self.busy = False
            self.q.put(("btn", ("btn_smart", "normal")))
            self._set_status(T("节点库共 {} 个").format(len(self.nodes)))

            # 未连接时顺手把前面一批测活，死的标出来，省得一个个试
            if not self.connected and len(self.nodes) > 0:
                top_n = min(60, len(self.nodes))
                self._log(T("自动测活前 {} 个，先把真能用的挑出来…").format(top_n), "hl")
                subset = self.nodes[:top_n]
                alive = {"n": 0}

                def on_res(k, d):
                    self.q.put(("delay", (k, d or 0)))
                    if d:
                        alive["n"] += 1

                try:
                    F.batch_test(subset, on_result=on_res,
                                 concurrency=10, timeout_ms=7000)
                except Exception as e:
                    self._log(T("自动测活出错: {}").format(e), "err")
                self._log(T("测活完成: {} 个里 {} 个能连").format(top_n, alive['n']), "ok")
                self._set_status(T("节点库共 {} 个，{} 个可用").format(len(self.nodes), alive['n']))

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
        if self.busy:
            self._log("正在忙，等一下", "warn")
            return
        self.busy = True
        self._slow_switches = 0
        node = self.nodes[idx]
        self.q.put(("state", (False, "连接中…")))
        self._set_status("正在启动内核…")

        def work():
            try:
                self.kernel.stop()  # 先清干净
                settings = dict(self.settings)
                settings["tun"] = bool(self.var_tun.get())
                settings["system_proxy"] = bool(self.var_sysproxy.get())
                path = F.write_config(node, settings)
                ok, out = F.check_config(path)
                if not ok:
                    self._log("配置校验失败: " + out.strip().replace("\n", " ")[:300], "err")
                    self.q.put(("state", (False, "配置错误")))
                    return
                self._log(T("连接 → {}  [{} {}:{}]").format(node.get('_name'), node.get('type'), node.get('server'), node.get('server_port')), "hl")
                self.kernel.start(path)
                if not self._wait_port(int(settings["mixed_port"]), 12):
                    tail = self.kernel.tail(12).strip().replace("\n", " ")[-300:]
                    self._log("内核没起来: " + (tail or "无输出"), "err")
                    self.kernel.stop()
                    self.q.put(("state", (False, "启动失败")))
                    return
                if settings["system_proxy"]:
                    F.set_system_proxy("127.0.0.1", int(settings["mixed_port"]), True)
                    self._log("系统代理已开启 127.0.0.1:" + str(settings["mixed_port"]))
                self.current_idx = idx
                self.connected = True
                self.settings["current"] = node.get("_id", "")
                F.save_settings(self.settings)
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
                self.busy = False

        threading.Thread(target=work, daemon=True).start()

    def _apply_state(self, connected, text):
        self.connected = connected
        color = OKC if connected else (WARNC if text in ("连接中…",) else DIM)
        self.pill_state.set(text, color)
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
            self._alive_job = self.root.after(20000, self._watch_alive)
            self._speed_job = self.root.after(30000, self._check_connected_speed)

    # ---------------------------------------------------------- 自动换节点
    def _watch_alive(self):
        """连上以后隔 25 秒问一次 Clash API：当前节点还活着吗"""
        self._alive_job = None
        if not self.connected:
            return
        if self.busy:
            self._alive_job = self.root.after(8000, self._watch_alive)
            return

        def work():
            # test_delay 返回的是 (延迟, 错误) 二元组，之前直接把整组塞进队列，
            # 日志就打成了「延迟 (949, None) ms」这种鬼样子
            d = 0
            try:
                delay, err = F.test_delay("proxy", timeout=6000)
                d = delay if (delay and not err) else 0
            except Exception:
                d = 0
            self.q.put(("alive", d))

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
        """选路打分：带宽优先，但延迟太高的往下压。
        纯按带宽排会选到 700ms 的节点，用起来一样卡。"""
        mb = self._speed_of(i)
        dl = self.delays.get(i) or 0
        if mb <= 0:
            return -1
        return mb / (1.0 + dl / 1500.0)

    def on_connect(self):
        idx = self.selected()
        if idx is None:
            messagebox.showinfo("提示", "先在列表里选一个节点")
            return
        self._connect_idx(idx)

    def on_disconnect(self):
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

    GITHUB_URL = "https://github.com/1600131288/FeiyuAccel"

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

        # ---- 界面语言
        tk.Frame(box, bg=PANEL2, height=1).pack(fill="x", pady=16)
        section("界面语言")
        cur_lang = self.settings.get("lang") or i18n.detect()
        var_lang = tk.StringVar(value=cur_lang)
        self._var_lang = var_lang
        lrow = tk.Frame(box, bg=BG)
        lrow.pack(fill="x", pady=(6, 0))
        for code in i18n.ORDER:
            uk.Radio(lrow, i18n.LANG_NAMES[code], var_lang, code,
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
        self.settings["close_action"] = mode
        if var_src is not None:
            src = var_src.get()
            if src not in ("auto", "direct", "mirror"):
                src = "auto"
            self.settings["update_source"] = src
            self._log("更新源：已改为「" + {
                "auto": "自动（直连 + 镜像）",
                "direct": "只走 GitHub 直连",
                "mirror": "只走加速镜像"}[src] + "」", "ok")
        if var_lang is not None:
            lg = var_lang.get()
            if lg in i18n.LANG_NAMES:
                self.settings["lang"] = lg
                self._log(T("界面语言：{}（重启后生效）").format(i18n.LANG_NAMES[lg]), "ok")
        F.save_settings(self.settings)
        self._log(T("关闭行为：已改为「{}」").format(
            T({"minimize": "最小化到托盘", "quit": "直接退出"}.get(mode, "最小化到托盘"))), "ok")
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
        self.busy = True
        n = min(50, len(self.nodes))
        self._log(T("开始批量测速（前 {} 个），约 1 分钟…").format(n), "hl")
        self._set_status("批量测速中…")
        self.q.put(("btn", ("btn_testall", "disabled")))

        def work():
            subset = self.nodes[:n]
            cnt = {"ok": 0, "bad": 0}

            def on_res(i, d):
                self.q.put(("delay", (i, d if d else 0)))
                cnt["ok" if d else "bad"] += 1

            try:
                F.batch_test(subset, on_result=on_res, concurrency=16, timeout_ms=7000)
            except Exception as e:
                self._log(T("批量测速出错: {}").format(e), "err")
            self._log(T("测速完成: 可用 {} / 不通 {}").format(cnt['ok'], cnt['bad']), "ok")
            self._set_status(T("测速完成，可用 {} 个").format(cnt['ok']))
            self.busy = False
            self.q.put(("btn", ("btn_testall", "normal")))

        threading.Thread(target=work, daemon=True).start()

    def on_smart(self, auto=False):
        if not auto:
            self._smart_retry = 0
        if self.busy:
            return
        if not self.nodes:
            messagebox.showinfo("提示", "还没有节点，先点「获取免费节点」")
            return
        if self.connected:
            self.on_disconnect()
            time.sleep(1.2)
        self.busy = True
        self._log("智能连接：先测一批节点，挑最快的…", "hl")
        self._set_status("正在挑最快的节点…")
        self.q.put(("btn", ("btn_smart", "disabled")))

        def work():
            tried = 0
            # 候选池：优先历史实测带宽高的（免费节点低延迟的多半是小水管，
            # 纯按延迟选会选到 0.07 MB/s 的废物，必须先看带宽再看延迟）
            now = time.time()
            alive = [i for i in range(len(self.nodes))
                     if now - self._ban.get(self.nodes[i].get("_id") or "", 0) > 600]
            # 只要测过速的（>0）就进历史优先池；旧版测速会把快节点记成 0.04，
            # 之前卡 >=0.10 的硬门槛等于把真快节点永久踢出候选，越选越慢。
            rated = [i for i in alive if self._speed_of(i) > 0]
            rated.sort(key=lambda i: -self._route_score(i))
            pool = rated[:16]
            # 不管够不够都补到 24 个 —— 历史速度没测过的也要拉进来测延迟，
            # 先按历史延迟优先补（上次测过 200ms 的比没测过的强），
            # 不然第一次没测到的好节点永远进不了决赛（原来只在 pool<6 时才补）。
            if len(pool) < 24:
                def _fill_key(i):
                    dl = self.delays.get(i)
                    if dl is None:
                        dl = self.nodes[i].get("_delay")
                    return (dl is None, dl or 99999, -self._route_score(i))
                for i in sorted((i for i in alive if i not in pool), key=_fill_key):
                    pool.append(i)
                    if len(pool) >= 24:
                        break
            pool = pool[:24]
            self._log(T("候选 {} 个（历史带宽优先），先测延迟…").format(len(pool)), "hl")
            subset = [self.nodes[i] for i in pool]

            def on_res(k, d):
                self.q.put(("delay", (pool[k], d if d else 0)))

            try:
                res = F.batch_test(subset, on_result=on_res, concurrency=20, timeout_ms=8000)
            except Exception as e:
                self._log(T("测速失败: {}").format(e), "err")
                res = {}
            tried = len(res)

            cands = [(pool[k], d) for k, d in res.items() if d]
            cands.sort(key=lambda x: x[1])
            cands = cands[:8]        # 多留两个决赛选手，实测带宽再淘汰
            if not cands:
                # 一个都不通 —— 自动换一批节点再挑一次，不用人管
                if getattr(self, "_smart_retry", 0) < 1:
                    self._smart_retry = getattr(self, "_smart_retry", 0) + 1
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
                    self.busy = False
                    self.q.put(("btn", ("btn_smart", "normal")))
                    self.q.put(("smart_retry", None))
                    return
                self._smart_retry = 0
                self.busy = False
                self.q.put(("btn", ("btn_smart", "normal")))
                self._log(T("刷新后还是不通（{} 个全挂），当前网络本身可能有问题").format(tried), "err")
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

            ranked = []
            for k, (idx, d) in enumerate(cands):
                kb = sp.get(k, 0) or 0
                mb = kb / 1024.0
                # 带宽为主、延迟为辅：1 MB/s ≈ 100 分，500ms 延迟只扣 25 分
                score = min(mb, 4.0) * 100 - min(d, 600) / 20.0
                ranked.append((score, idx, d, mb))
            ranked.sort(key=lambda x: -x[0])
            self.busy = False
            self.q.put(("btn", ("btn_smart", "normal")))
            if not ranked:
                self._log(T("测了 {} 个都没通，再点一次「获取免费节点」换一批").format(tried), "err")
                self._set_status("没有可用节点")
                return
            good = [r for r in ranked if r[3] >= MIN_SPEED_MB]
            if good:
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
            F.save_nodes(self.nodes)
            self._log(f"选定: {F.clean_name(self.nodes[idx].get('_name',''))}  "
                      f"{d} ms / {mb:.2f} MB/s，开始连接", "ok")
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

    def on_check_update(self):
        if getattr(self, "_busy_update", False):
            return
        self._busy_update = True
        self._cancel_update = False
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
        for a in data.get("assets", []) or []:
            if str(a.get("name", "")).lower().endswith("-setup.exe"):
                setup = a
                break
        self.q.put(("update", ("new", {
            "tag": tag, "setup": setup, "manual": manual,
            "page": data.get("html_url") or UPDATE_PAGE})))

    def _on_update_msg(self, payload):
        kind = payload[0]
        if kind == "btntext":
            # 下载线程每 2% 推一次百分比，只改按钮文字，不碰其它控件
            try:
                self.btn_update.configure(text=T("更新 %s") % payload[1] if "%s" in T("更新 %s")
                                          else "更新 " + payload[1], state="disabled")
            except Exception:
                pass
            return
        if kind == "dlcancel":
            self._set_update_idle()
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
                if messagebox.askyesno(
                        "发现新版本",
                        "发现新版本 v" + info["tag"] + "\n当前 v" + APP_VERSION
                        + "\n\n现在下载并安装？"):
                    self._start_update(info)
            return
        if kind == "dlerr":
            self._set_update_idle()
            self._set_status("下载失败")
            self._log("下载失败: " + str(payload[1]), "err")
            messagebox.showerror("下载失败", str(payload[1]))
            return
        if kind == "ready":
            info, dest = payload[1]
            self._busy_update = False
            self._cancel_update = False
            self.btn_cancel_update.configure(text=T("取消更新"), state="disabled")
            if not messagebox.askyesno(
                    "安装更新",
                    "安装包下载完成。\n\n点「是」后程序关闭并自动安装，装完自动打开新版本。"):
                self.btn_update.configure(text=T("更新到 v") + info["tag"], state="normal")
                self._set_status("已取消安装")
                return
            self._apply_update(dest)

    def _start_update(self, info):
        if getattr(self, "_busy_update", False):
            return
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
        self._log(T("开始下载 {}").format(name), "hl")
        expect = int(setup.get("size") or 0)
        last_err = None

        def gave_up():
            return getattr(self, "_cancel_update", False)

        for base in self._update_sources():
            if gave_up():
                break
            for use_proxy in ((True,) if base else (True, False)):
                if gave_up():
                    break
                try:
                    url2 = base + url
                    req = urllib.request.Request(url2, headers={"User-Agent": "Cloudisle"})
                    t0 = time.time()
                    got = 0
                    mark = 0
                    stalled = 0
                    with _opener(use_proxy).open(req, timeout=8) as r, open(dest, "wb") as f:
                        total = int(r.headers.get("Content-Length") or expect or 0)
                        reader = getattr(r, "read1", r.read)
                        while True:
                            if gave_up():
                                raise IOError("用户取消")
                            buf = reader(65536)
                            if not buf:
                                break
                            f.write(buf)
                            got += len(buf)
                            stalled = 0
                            # 每 512KB 或 2% 刷一次，别等 10% —— 慢的时候 10% 要等几分钟
                            step = max(min(total // 50, 512 * 1024), 64 * 1024) if total else 512 * 1024
                            if got - mark >= step:
                                mark = got
                                dt = max(time.time() - t0, 0.1)
                                speed = got / dt / 1048576.0
                                if total:
                                    pct = got * 100 // total
                                    self._set_status(
                                        "下载中 %d%%（%.1f/%.1f MB，%.2f MB/s）"
                                        % (pct, got / 1048576.0, total / 1048576.0, speed))
                                    self.q.put(("btntext", ("更新 %d%%" % pct,)))
                                else:
                                    self._set_status("下载中 %.1f MB（%.2f MB/s）"
                                                     % (got / 1048576.0, speed))
                    size = os.path.getsize(dest)
                    if size < 1024 or (expect and size < expect * 0.9):
                        raise IOError("下载不完整（%d 字节）" % size)
                    self._log("下载完成（%.1f MB，源：%s）"
                              % (size / 1048576.0, base or "GitHub 直连"), "ok")
                    self.q.put(("update", ("ready", (info, dest))))
                    return
                except Exception as e:
                    last_err = e
                    if gave_up():
                        self.q.put(("update", ("dlcancel", None)))
                        return
                    self._log("%s 下载失败: %s" % (base or "GitHub 直连", e), "warn")
        self.q.put(("update", ("dlerr", str(last_err))))

    def _apply_update(self, setup_path):
        self._log("准备安装更新，即将退出…", "hl")
        self._set_status("正在安装更新…")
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
            if self.tray:
                try:
                    self.tray.hide()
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
                                 icon_path=ico)
            except Exception:
                self.tray = None
                return False
        try:
            return self.tray.show()
        except Exception:
            return False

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


def main():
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
