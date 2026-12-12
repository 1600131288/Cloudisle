# -*- coding: utf-8 -*-
"""
FeiyuAccel —— 免费节点一键连 (sing-box 客户端)
D:\\FeiyuAccel\\app.py
"""
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox, simpledialog

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import feiyu_core as F

# ------------------------------------------------------------------ 配色
BG = "#0f1115"
PANEL = "#171a21"
PANEL2 = "#1e222b"
ACCENT = "#4ea8ff"
OKC = "#35d07f"
WARNC = "#ffb64d"
BADC = "#ff5566"
FG = "#e6e8ee"
DIM = "#8b93a7"

PRIORITY = {"vless": 0, "hysteria2": 1, "tuic": 2, "trojan": 3, "vmess": 4, "shadowsocks": 5, "socks": 8, "http": 9}


def proto_rank(n):
    return PRIORITY.get(n.get("type", ""), 7)


class App:
    def __init__(self, root):
        self.root = root
        self.kernel = F.Kernel()
        self.settings = F.load_settings()
        self.nodes = F.load_nodes()
        # 高速节点排前面：历史实测带宽降序
        self.nodes.sort(key=lambda n: -(n.get("_speed") or 0))
        self.delays = {}
        self.speeds = {}
        self.fallback = []
        self.kernel_busy = False
        self.connected = False
        self.current_idx = None
        self.busy = False
        self.q = queue.Queue()

        root.title("FeiyuAccel")
        w, h = 1120, 760
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{(sw - w)//2}+{max(0, (sh - h)//2 - 20)}")
        root.minsize(880, 600)
        root.configure(bg=BG)
        self._setup_style()
        self._build()
        self._log("内核: sing-box 1.14.9  内核路径: core\\sing-box.exe")
        self._log(f"节点库: {len(self.nodes)} 个节点")
        if not F.is_admin():
            self._log("提示: 当前非管理员，TUN 模式不可用（普通模式够用）")
        self.refresh_tree()
        self._fix_stale_proxy()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(200, self._drain)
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
        st.map("TCheckbutton", background=[("active", BG)])
        st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG,
                     rowheight=26, borderwidth=0, font=("微软雅黑", 9))
        st.configure("Treeview.Heading", background=PANEL2, foreground=DIM,
                     font=("微软雅黑", 9), relief="flat", padding=6)
        st.map("Treeview.Heading", background=[("active", PANEL2)])
        st.map("Treeview", background=[("selected", "#1d3550")], foreground=[("selected", "#dceaff")])
        st.configure("TScrollbar", background=PANEL2, troughcolor=BG, borderwidth=0,
                     arrowcolor=DIM)

    # -------------------------------------------------------------- 布局
    def _build(self):
        root = self.root
        top = ttk.Frame(root, padding=(18, 14, 18, 6))
        top.pack(fill="x")
        ttk.Label(top, text="FeiyuAccel", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="  免费节点 · 一键连", style="Dim.TLabel").pack(side="left", pady=(6, 0))
        self.lbl_state = ttk.Label(top, text="● 未连接", style="State.TLabel", foreground=DIM)
        self.lbl_state.pack(side="right")

        sub = ttk.Frame(root, padding=(18, 0, 18, 8))
        sub.pack(fill="x")
        self.var_sub = tk.StringVar()
        self.ent_sub = ttk.Entry(sub, textvariable=self.var_sub)
        self.ent_sub.pack(side="left", fill="x", expand=True)
        self.ent_sub.insert(0, "")
        ttk.Button(sub, text="导入订阅", command=self.on_import_sub).pack(side="left", padx=(8, 0))
        ttk.Button(sub, text="粘贴节点", command=self.on_paste).pack(side="left", padx=(6, 0))
        ttk.Button(sub, text="获取免费节点", style="Accent.TButton",
                   command=self.on_fetch_free).pack(side="left", padx=(6, 0))

        mid = ttk.Frame(root, padding=(18, 0, 18, 0))
        mid.pack(fill="both", expand=True)
        wrap = tk.Frame(mid, bg=PANEL, highlightthickness=1, highlightbackground="#232833")
        wrap.pack(fill="both", expand=True)

        cols = ("name", "proto", "server", "delay", "speed")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        heads = {"name": ("节点名", 420), "proto": ("协议", 105),
                 "server": ("服务器", 320), "delay": ("延迟", 80), "speed": ("实测", 90)}
        for c in cols:
            t, w = heads[c]
            self.tree.heading(c, text=t, command=lambda cc=c: self.sort_by(cc))
            self.tree.column(c, width=w, minwidth=60, stretch=(c == "name"),
                             anchor="w" if c in ("name", "server") else "center")
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        vs.pack(side="right", fill="y")
        self.tree.tag_configure("ok", foreground=OKC)
        self.tree.tag_configure("bad", foreground="#6b5460")
        self.tree.tag_configure("cur", background="#1d3550", foreground="#dceaff")
        self.tree.bind("<Double-1>", lambda e: self.on_connect())

        bar = ttk.Frame(root, padding=(18, 10, 18, 4))
        bar.pack(fill="x")
        self.btn_smart = ttk.Button(bar, text="智能连接", style="Accent.TButton",
                                    command=self.on_smart)
        self.btn_smart.pack(side="left")
        self.btn_conn = ttk.Button(bar, text="连接选中", command=self.on_connect)
        self.btn_conn.pack(side="left", padx=6)
        self.btn_disc = ttk.Button(bar, text="断开", style="Danger.TButton",
                                   command=self.on_disconnect, state="disabled")
        self.btn_disc.pack(side="left")
        self.btn_test = ttk.Button(bar, text="测延迟", command=self.on_test_one)
        self.btn_test.pack(side="left", padx=6)
        self.btn_testall = ttk.Button(bar, text="测速前50", command=self.on_test_batch)
        self.btn_testall.pack(side="left")
        ttk.Button(bar, text="清空节点", command=self.on_clear).pack(side="right")

        opt = ttk.Frame(root, padding=(18, 2, 18, 6))
        opt.pack(fill="x")
        self.var_sysproxy = tk.BooleanVar(value=bool(self.settings.get("system_proxy", True)))
        self.var_tun = tk.BooleanVar(value=bool(self.settings.get("tun", False)))
        ttk.Checkbutton(opt, text="系统代理（浏览器/软件走代理）",
                        variable=self.var_sysproxy, command=self.on_toggle_proxy).pack(side="left")
        ttk.Checkbutton(opt, text="TUN 模式（全局，需管理员）",
                        variable=self.var_tun, command=self.on_toggle_tun).pack(side="left", padx=18)
        self.lbl_ip = ttk.Label(opt, text="出口: -", style="Dim.TLabel")
        self.lbl_ip.pack(side="right")

        logwrap = tk.Frame(root, bg=BG, padx=18, pady=0)
        logwrap.pack(fill="both", pady=(0, 6))
        self.txt = tk.Text(logwrap, height=8, bg="#0b0d12", fg="#9aa4b8", insertbackground=FG,
                           relief="flat", font=("Consolas", 9), wrap="word", padx=10, pady=8)
        self.txt.pack(fill="both", expand=True)
        self.txt.configure(state="disabled")
        self.txt.tag_configure("ok", foreground=OKC)
        self.txt.tag_configure("err", foreground=BADC)
        self.txt.tag_configure("warn", foreground=WARNC)
        self.txt.tag_configure("hl", foreground=ACCENT)

        self.status = ttk.Label(root, text="就绪", style="Dim.TLabel", padding=(18, 4))
        self.status.pack(fill="x", side="bottom")

    # -------------------------------------------------------------- 日志
    def _log(self, msg, tag=None):
        self.q.put(("log", (msg, tag)))

    def _set_status(self, text):
        self.q.put(("status", text))

    def _drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    msg, tag = payload
                    ts = time.strftime("%H:%M:%S")
                    self.txt.configure(state="normal")
                    self.txt.insert("end", f"[{ts}] {msg}\n", tag or ())
                    self.txt.see("end")
                    self.txt.configure(state="disabled")
                elif kind == "status":
                    self.status.configure(text=payload)
                elif kind == "tree":
                    self.refresh_tree()
                elif kind == "delay":
                    idx, d = payload
                    self.delays[idx] = d
                    self._update_row(idx)
                elif kind == "speed":
                    idx, kb = payload
                    mb = round(kb / 1024.0, 2)
                    old = self.nodes[idx].get("_speed") or 0
                    # 平滑：一次并发测速不打翻历史统计
                    self.nodes[idx]["_speed"] = mb if old <= 0 else round(old * 0.6 + mb * 0.4, 2)
                    self.speeds[idx] = mb
                    self._update_row(idx)
                elif kind == "state":
                    self._apply_state(*payload)
                elif kind == "ip":
                    self.lbl_ip.configure(text=f"出口: {payload}")
                elif kind == "btn":
                    name, state = payload
                    getattr(self, name).configure(state=state)
                elif kind == "retry":
                    self.root.after(200, lambda ix=payload: self._connect_idx(ix))
        except queue.Empty:
            pass
        self.root.after(150, self._drain)

    # -------------------------------------------------------------- 列表
    def _row_cells(self, idx):
        n = self.nodes[idx]
        d = self.delays.get(idx)
        dtxt = "—" if d is None else (f"{d} ms" if d else "×")
        sp = self.speeds.get(idx)
        if sp is None:
            sp = n.get("_speed")
        stxt = "—" if sp is None else (f"{sp:.2f} MB/s" if sp else "×")
        return (n.get("_name", "")[:44], n.get("type", ""),
                f"{n.get('server','')}:{n.get('server_port','')}", dtxt, stxt)

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for i, n in enumerate(self.nodes):
            d = self.delays.get(i)
            tag = ""
            if d:
                tag = "ok"
            elif d == 0:
                tag = "bad"
            if i == self.current_idx and self.connected:
                tag = "cur"
            self.tree.insert("", "end", iid=str(i), values=self._row_cells(i),
                             tags=(tag,) if tag else ())

    def _update_row(self, idx):
        iid = str(idx)
        if not self.tree.exists(iid):
            return
        d = self.delays.get(idx)
        tag = "ok" if d else ("bad" if d == 0 else "")
        self.tree.item(iid, values=self._row_cells(idx), tags=(tag,) if tag else ())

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
                    self._log(f"拉取订阅… {url[:70]}")
                    txt = F.fetch_text(url, timeout=30)
                else:
                    txt = url
                objs = F.parse_subscription(txt)
                if not objs:
                    self._log("订阅里没解析出节点，检查链接格式", "err")
                    return
                added = F.add_nodes(objs, self.nodes)
                F.save_nodes(self.nodes)
                self._log(f"导入成功: 解析 {len(objs)} 个，新增 {added} 个", "ok")
                self.q.put(("tree", None))
            except Exception as e:
                self._log(f"导入失败: {e}", "err")

        threading.Thread(target=work, daemon=True).start()

    def on_paste(self):
        win = tk.Toplevel(self.root)
        win.title("粘贴分享链接 / 订阅内容")
        win.geometry("680x420")
        win.configure(bg=BG)
        t = tk.Text(win, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat",
                    font=("Consolas", 9), padx=10, pady=10)
        t.pack(fill="both", expand=True, padx=12, pady=12)
        t.insert("1.0", "")

        def ok():
            txt = t.get("1.0", "end")
            objs = F.parse_subscription(txt)
            if not objs:
                messagebox.showwarning("没解析到", "内容里没有可识别的节点")
                return
            added = F.add_nodes(objs, self.nodes)
            F.save_nodes(self.nodes)
            self._log(f"粘贴导入: 解析 {len(objs)} 个，新增 {added} 个", "ok")
            self.refresh_tree()
            win.destroy()

        bf = ttk.Frame(win, padding=(12, 0, 12, 12))
        bf.pack(fill="x")
        ttk.Button(bf, text="导入", style="Accent.TButton", command=ok).pack(side="right")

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
            self._log(f"抓取完成: {len(objs)} 个节点，新增 {added} 个进库", "ok")
            self.q.put(("tree", None))
            self.busy = False
            self.q.put(("btn", ("btn_smart", "normal")))
            self._set_status(f"节点库共 {len(self.nodes)} 个")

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
                self._log(f"连接 → {node.get('_name')}  [{node.get('type')} {node.get('server')}:{node.get('server_port')}]", "hl")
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
                    self._log(f"出口 IP: {j.get('query')} ({j.get('country')} / {j.get('isp')})", "ok")
                else:
                    self._log(f"出口检测失败（节点可能不通）: {err}", "warn")
                    nxt = self.fallback.pop(0) if self.fallback else None
                    if nxt is not None and nxt < len(self.nodes):
                        self._log("自动切换到备用节点: "
                                  + F.clean_name(self.nodes[nxt].get("_name", "")), "warn")
                        self.q.put(("retry", nxt))
                    else:
                        self._set_status("这个节点不通，手动换一个")
            except Exception as e:
                self._log(f"连接异常: {e}", "err")
                self.q.put(("state", (False, "出错")))
            finally:
                self.busy = False

        threading.Thread(target=work, daemon=True).start()

    def _apply_state(self, connected, text):
        self.connected = connected
        color = OKC if connected else (WARNC if text in ("连接中…",) else DIM)
        self.lbl_state.configure(text="● " + text, foreground=color)
        self.btn_disc.configure(state="normal" if connected else "disabled")
        self.btn_conn.configure(state="disabled" if connected else "normal")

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
            self._log(f"系统代理设置失败: {e}", "err")

    def on_toggle_tun(self):
        v = bool(self.var_tun.get())
        if v and not F.is_admin():
            self.var_tun.set(False)
            if messagebox.askyesno("需要管理员", "TUN 模式需要管理员权限，现在以管理员身份重启？"):
                self._relaunch_admin()
            return
        self.settings["tun"] = v
        F.save_settings(self.settings)
        self._log("TUN 模式已" + ("开启（重连生效）" if v else "关闭（重连生效）"))

    def _relaunch_admin(self):
        try:
            script = os.path.abspath(__file__)
            params = f'"{script}"'
            ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, HERE, 1)
            self.root.after(500, self.root.destroy)
        except Exception as e:
            self._log(f"提权失败: {e}", "err")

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
                self._log(f"延迟 {d} ms", "ok")
                self._set_status(f"延迟 {d} ms")
            else:
                self.delays[idx] = 0
                self.q.put(("delay", (idx, 0)))
                self._log(f"延迟测试失败: {err}", "err")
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
        self._log(f"开始批量测速（前 {n} 个），约 1 分钟…", "hl")
        self._set_status("批量测速中…")
        self.q.put(("btn", ("btn_testall", "disabled")))

        def work():
            subset = self.nodes[:n]
            cnt = {"ok": 0, "bad": 0}

            def on_res(i, d):
                self.q.put(("delay", (i, d if d else 0)))
                cnt["ok" if d else "bad"] += 1

            try:
                F.batch_test(subset, on_result=on_res, concurrency=12, timeout_ms=5000)
            except Exception as e:
                self._log(f"批量测速出错: {e}", "err")
            self._log(f"测速完成: 可用 {cnt['ok']} / 不通 {cnt['bad']}", "ok")
            self._set_status(f"测速完成，可用 {cnt['ok']} 个")
            self.busy = False
            self.q.put(("btn", ("btn_testall", "normal")))

        threading.Thread(target=work, daemon=True).start()

    def on_smart(self):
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
            rated = [i for i in range(len(self.nodes)) if self._speed_of(i) >= 0.15]
            rated.sort(key=lambda i: -self._speed_of(i))
            pool = rated[:15]
            if len(pool) < 6:
                for i in sorted(range(len(self.nodes)), key=lambda i: proto_rank(self.nodes[i])):
                    if i not in pool:
                        pool.append(i)
                    if len(pool) >= 18:
                        break
            pool = pool[:18]
            self._log(f"候选 {len(pool)} 个（历史带宽优先），先测延迟…", "hl")
            subset = [self.nodes[i] for i in pool]

            def on_res(k, d):
                self.q.put(("delay", (pool[k], d if d else 0)))

            try:
                res = F.batch_test(subset, on_result=on_res, concurrency=12, timeout_ms=4000)
            except Exception as e:
                self._log(f"测速失败: {e}", "err")
                res = {}
            tried = len(res)

            cands = [(pool[k], d) for k, d in res.items() if d]
            cands.sort(key=lambda x: x[1])
            cands = cands[:6]
            if not cands:
                self.busy = False
                self.q.put(("btn", ("btn_smart", "normal")))
                self._log(f"测了 {tried} 个都没通，再点一次「获取免费节点」换一批", "err")
                self._set_status("没有可用节点")
                return

            # 第二轮：带宽决赛（延迟最低的 6 个，实测下载速度）
            self._log(f"延迟最低的 {len(cands)} 个进决赛，实测带宽…", "hl")
            self._set_status("决赛：实测带宽…")
            sub = [self.nodes[i] for i, _ in cands]

            def on_sp(k, kb):
                self.q.put(("speed", (cands[k][0], kb)))

            try:
                sp = F.test_speed(sub, seconds=5, threads=1, concurrency=3, on_result=on_sp)
            except Exception as e:
                self._log(f"带宽测试失败: {e}", "err")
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
                self._log(f"测了 {tried} 个都没通，再点一次「获取免费节点」换一批", "err")
                self._set_status("没有可用节点")
                return
            _, idx, d, mb = ranked[0]
            # 备用队列：主节点不通时自动往下试
            self.fallback = [r[1] for r in ranked[1:]]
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
            on, srv = F.get_system_proxy()
            if on and "127.0.0.1:7890" in (srv or "") and not self.kernel.port_busy(7890):
                F.set_system_proxy(enable=False)
                self._log("检测到上次残留的系统代理，已自动关掉", "warn")
        except Exception:
            pass

    # -------------------------------------------------------------- 退出
    def on_close(self):
        try:
            if self.connected:
                self.kernel.stop()
                try:
                    F.set_system_proxy(enable=False)
                except Exception:
                    pass
        finally:
            self.root.destroy()


def main():
    if not os.path.exists(F.CORE):
        ctypes.windll.user32.MessageBoxW(0, "找不到 core\\sing-box.exe，内核没装好。", "FeiyuAccel", 0x10)
        return
    root = tk.Tk()
    try:
        root.iconbitmap(default=os.path.join(HERE, "core", "sing-box.exe"))
    except Exception:
        pass
    app = App(root)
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
            except Exception as e:
                print("autotest err", e)
        root.after(1200, _auto)
    root.mainloop()


if __name__ == "__main__":
    main()
