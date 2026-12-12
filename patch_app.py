# -*- coding: utf-8 -*-
"""给 app.py 加重启 + 更新功能（可重复执行，幂等）"""
import io
import re

P = r"D:\FeiyuAccel\app.py"
s = io.open(P, encoding="utf-8").read()
orig = s

if "APP_VERSION" in s:
    print("already patched, abort")
    raise SystemExit(0)


def rep(old, new, label):
    global s
    assert old in s, "MISS: " + label
    s = s.replace(old, new, 1)
    print("ok:", label)


# 1. imports
rep(
    "import threading\nimport time\nimport tkinter as tk\n",
    "import re\nimport threading\nimport time\nimport tkinter as tk\nimport urllib.request\n",
    "imports",
)

# 2. 常量与工具函数
rep(
    "sys.path.insert(0, HERE)\nimport feiyu_core as F\n",
    '''sys.path.insert(0, HERE)
import feiyu_core as F

APP_VERSION = "1.0.2"
GITHUB_REPO = "1600131288/FeiyuAccel"
UPDATE_API = "https://api.github.com/repos/" + GITHUB_REPO + "/releases/latest"
UPDATE_PAGE = "https://github.com/" + GITHUB_REPO + "/releases"


def _ver_tuple(v):
    out = []
    for part in re.split(r"[.\\-+_]", str(v).strip().lstrip("vV")):
        m = re.match(r"\\d+", part)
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
                "User-Agent": "FeiyuAccel/" + APP_VERSION,
                "Accept": "application/vnd.github+json"})
            with _opener(use_proxy).open(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as exc:
            last = exc
    raise last
''',
    "constants",
)

# 3. 顶部按钮
rep(
    '''        self.lbl_state = ttk.Label(top, text="● 未连接", style="State.TLabel", foreground=DIM)
        self.lbl_state.pack(side="right")''',
    '''        ttk.Label(top, text="v" + APP_VERSION, style="Dim.TLabel").pack(
            side="left", pady=(8, 0), padx=(10, 0))
        self.lbl_state = ttk.Label(top, text="● 未连接", style="State.TLabel", foreground=DIM)
        self.lbl_state.pack(side="right")
        self.btn_update = ttk.Button(top, text="检查更新", command=self.on_check_update, width=11)
        self.btn_update.pack(side="right", padx=(0, 10))
        ttk.Button(top, text="重启", command=self.on_restart, width=6).pack(side="right", padx=(0, 6))''',
    "top buttons",
)

# 4. 启动 6 秒后静默查一次
rep(
    "        self.root.after(200, self._drain)",
    '''        self.root.after(200, self._drain)
        self.root.after(6000, lambda: threading.Thread(
            target=self._check_update_worker, args=(False,), daemon=True).start())''',
    "auto check",
)

# 5. 消息分发
rep(
    '''                elif kind == "retry":
                    self.root.after(200, lambda ix=payload: self._connect_idx(ix))''',
    '''                elif kind == "retry":
                    self.root.after(200, lambda ix=payload: self._connect_idx(ix))
                elif kind == "update":
                    self._on_update_msg(payload)''',
    "drain branch",
)

# 6. 新方法（插在 on_close 前）
METHODS = '''    # -------------------------------------------------------------- 重启 / 更新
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
        if not messagebox.askyesno(
                "重启程序", "重启 FeiyuAccel？\\n\\n当前连接会断开，程序关闭后自动重新打开。"):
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

    def on_check_update(self):
        if getattr(self, "_busy_update", False):
            return
        self._busy_update = True
        self.btn_update.configure(text="检查中…", state="disabled")
        self._set_status("正在检查更新…")
        threading.Thread(target=self._check_update_worker, args=(True,), daemon=True).start()

    def _check_update_worker(self, manual):
        try:
            data = http_json(UPDATE_API, timeout=12)
        except Exception as e:
            if manual:
                self.q.put(("update", ("err", str(e))))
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
        if kind == "err":
            self._busy_update = False
            self.btn_update.configure(text="检查更新", state="normal")
            self._set_status("检查更新失败，网络不通")
            self._log("检查更新失败: " + str(payload[1]), "err")
            messagebox.showwarning(
                "检查更新", "连不上 GitHub。\\n\\n先在软件里连上节点，或者稍后再试。")
            return
        if kind == "latest":
            manual = payload[1]
            self._busy_update = False
            self.btn_update.configure(text="检查更新", state="normal")
            self._set_status("已是最新版本 v" + APP_VERSION)
            if manual:
                self._log("已是最新版本 v" + APP_VERSION, "ok")
                messagebox.showinfo("检查更新", "当前已是最新版本 v" + APP_VERSION)
            return
        if kind == "new":
            info = payload[1]
            self._busy_update = False
            self.btn_update.configure(text="更新到 v" + info["tag"], state="normal")
            self._set_status("发现新版本 v" + info["tag"])
            self._log("发现新版本 v" + info["tag"] + "（当前 v" + APP_VERSION + "）", "hl")
            if info.get("manual"):
                if messagebox.askyesno(
                        "发现新版本",
                        "发现新版本 v" + info["tag"] + "\\n当前 v" + APP_VERSION
                        + "\\n\\n现在下载并安装？"):
                    self._start_update(info)
            return
        if kind == "dlerr":
            self._busy_update = False
            self.btn_update.configure(text="检查更新", state="normal")
            self._set_status("下载失败")
            self._log("下载失败: " + str(payload[1]), "err")
            messagebox.showerror("下载失败", str(payload[1]))
            return
        if kind == "ready":
            info, dest = payload[1]
            self._busy_update = False
            if not messagebox.askyesno(
                    "安装更新",
                    "安装包下载完成。\\n\\n点「是」后程序关闭并自动安装，装完自动打开新版本。"):
                self.btn_update.configure(text="更新到 v" + info["tag"], state="normal")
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
        self.btn_update.configure(text="下载中…", state="disabled")
        threading.Thread(target=self._download_update, args=(info,), daemon=True).start()

    def _download_update(self, info):
        setup = info["setup"]
        url = setup.get("browser_download_url") or ""
        name = setup.get("name") or ("FeiyuAccel-" + info["tag"] + "-Setup.exe")
        dest = os.path.join(os.environ.get("TEMP") or HERE, name)
        self._set_status("开始下载 " + name)
        self._log("开始下载 " + name, "hl")
        expect = int(setup.get("size") or 0)
        last_err = None
        for use_proxy in (True, False):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "FeiyuAccel"})
                with _opener(use_proxy).open(req, timeout=30) as r, open(dest, "wb") as f:
                    total = int(r.headers.get("Content-Length") or expect or 0)
                    got = 0
                    mark = 0
                    while True:
                        buf = r.read(262144)
                        if not buf:
                            break
                        f.write(buf)
                        got += len(buf)
                        if total and got - mark >= max(total // 10, 1):
                            mark = got
                            self._set_status("下载中 %d%%" % (got * 100 // total))
                size = os.path.getsize(dest)
                if size < 1024 or (expect and size < expect * 0.9):
                    raise IOError("下载不完整（%d 字节）" % size)
                self._log("下载完成（%.1f MB）" % (size / 1048576.0), "ok")
                self.q.put(("update", ("ready", (info, dest))))
                return
            except Exception as e:
                last_err = e
                if use_proxy:
                    self._log("走代理下载失败，改直连重试: " + str(e), "warn")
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

    def on_close(self):'''

rep("    def on_close(self):", METHODS, "methods")

io.open(P, "w", encoding="utf-8", newline="").write(s)
print("WRITTEN", len(orig), "->", len(s))
