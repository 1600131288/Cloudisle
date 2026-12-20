# -*- coding: utf-8 -*-
"""Cloudisle 工具箱界面：订阅、分流、诊断、解锁、流量、备份、局域网、更新安全。"""
import os
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog

import ui_kit as uk
from ui_kit import T, BG, CARD, CARD2, CARD3, BORDER, ACCENT, FG, DIM, OKC, BADC, WARNC
import feiyu_core as F
import cloud_extras as X

messagebox = uk.MB


def _localize_static(root):
    """把标准 Tk 控件上的静态中文文字按当前语言替换（uk 自绘控件已自行翻译）。"""
    def walk(w):
        yield w
        try:
            for c in w.winfo_children():
                yield from walk(c)
        except Exception:
            pass
    for w in walk(root):
        try:
            if isinstance(w, (tk.Label, tk.Button, tk.Checkbutton, tk.Radiobutton)):
                old = w.cget("text")
                if old:
                    new = T(old)
                    if new != old:
                        w.configure(text=new)
        except Exception:
            pass


def _split_lines(text):
    return [x.strip() for x in (text or "").splitlines() if x.strip()]


def _pil_font(size, bold=False):
    from PIL import ImageFont
    names = ("msyhbd.ttc" if bold else "msyh.ttc", "msyh.ttc", "simhei.ttf", "arial.ttf")
    for name in names:
        try:
            return ImageFont.truetype("C:/Windows/Fonts/" + name, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def _catmull(pts, steps=10):
    if len(pts) < 3:
        return list(pts)
    pts = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for j in range(steps):
            t = j / steps
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(pts[-2])
    return out


def _dashed_line(draw, pts, fill, width, dash=14, gap=9):
    if len(pts) < 2:
        return
    import math
    phase = 0.0
    period = dash + gap
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        if L <= 0.01:
            continue
        n = max(1, int(L))
        for k in range(n):
            a0 = k / n
            a1 = (k + 1) / n
            pa = (phase + L * a0) % period
            pb = (phase + L * a1) % period
            if pa <= dash or pb < pa:
                draw.line([(x0 + (x1 - x0) * a0, y0 + (y1 - y0) * a0),
                           (x0 + (x1 - x0) * a1, y0 + (y1 - y0) * a1)],
                          fill=fill, width=width)
        phase = (phase + L) % period


def _area_fill(img, pts, rgb, y0, y1, a_top=95, a_bot=2):
    from PIL import Image, ImageDraw
    if len(pts) < 2:
        return
    W, H = img.size
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.polygon(list(pts) + [(pts[-1][0], y1), (pts[0][0], y1)], fill=255)
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    span = max(1, y1 - y0)
    for y in range(max(0, int(y0)), min(H, int(y1) + 1)):
        a = int(a_top + (a_bot - a_top) * (y - y0) / span)
        gd.line([(0, y), (W, y)], fill=(rgb[0], rgb[1], rgb[2], max(0, min(255, a))))
    layer = Image.composite(grad, Image.new("RGBA", (W, H), (0, 0, 0, 0)), mask)
    img.alpha_composite(layer)


def _fmt_rate(v):
    if v >= 1.0:
        return "%.1f MB/s" % v
    return "%.2f MB/s" % v


def _traffic_chart_image(hist, W, H):
    from PIL import Image, ImageDraw
    import math
    S = 2
    W2, H2 = W * S, H * S
    img = Image.new("RGBA", (W2, H2), (11, 15, 23, 255))
    d = ImageDraw.Draw(img)
    pad_l, pad_r, pad_t, pad_b = 12 * S, 62 * S, 26 * S, 22 * S
    x0, y0 = pad_l, pad_t
    x1, y1 = W2 - pad_r, H2 - pad_b
    cw, ch = max(10, x1 - x0), max(10, y1 - y0)
    for i in range(5):
        yy = y0 + ch * i / 4
        d.line([(x0, yy), (x1, yy)], fill=(27, 38, 54, 255), width=S)
    for i in range(7):
        xx = x0 + cw * i / 6
        d.line([(xx, y0), (xx, y1)], fill=(20, 28, 41, 255), width=S)
    try:
        d.rounded_rectangle([2 * S, 2 * S, W2 - 2 * S, H2 - 2 * S], radius=8 * S,
                            outline=(27, 38, 54, 255), width=S)
    except Exception:
        pass
    if len(hist) < 2:
        d.text((W2 / 2, H2 / 2), T("实时流量"), font=_pil_font(9 * S),
               fill=(124, 138, 158, 255), anchor="mm")
        return img.resize((W, H), Image.LANCZOS)
    hist = list(hist[-120:])
    last_t = hist[-1][0]
    first_t = hist[0][0]
    span = max(1.0, min(60.0, last_t - first_t)) if len(hist) >= 2 else 60.0
    t_start = last_t - span
    vals = [max(float(a or 0), float(b or 0)) for _, a, b in hist]
    vmax = max(vals + [0.05])
    vmax = math.ceil(vmax * 1.2 * 100) / 100.0
    if vmax < 0.1:
        vmax = 0.1
    down_color = (88, 183, 255, 255)
    up_color = (245, 197, 66, 255)

    def pts_for(col):
        arr = []
        for ts, dval, uval in hist:
            if ts < t_start - 2:
                continue
            x = x0 + cw * max(0.0, min(1.0, (ts - t_start) / span))
            val = float(dval if col == 1 else uval) or 0.0
            y = y0 + ch * (1.0 - min(1.0, val / vmax))
            arr.append((x, y))
        return arr

    pd = pts_for(1)
    pu = pts_for(2)
    if len(pd) >= 2:
        sd = _catmull(pd, 12)
        _area_fill(img, sd, (88, 183, 255), y0, y1, 95, 2)
        d.line(sd, fill=down_color, width=2 * S, joint="curve")
    if len(pu) >= 2:
        su = _catmull(pu, 12)
        _area_fill(img, su, (245, 197, 66), y0, y1, 34, 0)
        _dashed_line(d, su, up_color, 2 * S, dash=8 * S, gap=5 * S)
    if pd:
        lx, ly = pd[-1]
        d.line([(lx, y0), (lx, y1)], fill=(55, 76, 105, 180), width=S)
        r = 3.2 * S
        d.ellipse([lx - r, ly - r, lx + r, ly + r], fill=down_color,
                  outline=(11, 15, 23, 255), width=int(1.2 * S))
    if pu:
        lx, ly = pu[-1]
        r = 2.7 * S
        d.ellipse([lx - r, ly - r, lx + r, ly + r], fill=up_color,
                  outline=(11, 15, 23, 255), width=S)
    fsmall = _pil_font(8 * S)
    ftiny = _pil_font(7 * S)
    legend_d = T("下载")
    legend_u = T("上传")
    lx, ly = 12 * S, 12 * S
    d.line([(lx, ly + 4 * S), (lx + 14 * S, ly + 4 * S)], fill=down_color, width=2 * S)
    d.text((lx + 18 * S, ly - 2 * S), legend_d, font=fsmall, fill=(150, 166, 188, 255))
    tw = d.textlength(legend_d, font=fsmall)
    lx2 = lx + 18 * S + tw + 12 * S
    _dashed_line(d, [(lx2, ly + 4 * S), (lx2 + 14 * S, ly + 4 * S)], up_color, 2 * S,
                 dash=4 * S, gap=3 * S)
    d.text((lx2 + 18 * S, ly - 2 * S), legend_u, font=fsmall, fill=(150, 166, 188, 255))
    d.text((W2 - 6 * S, 4 * S), _fmt_rate(vmax), font=ftiny, fill=(150, 166, 188, 255), anchor="rt")
    d.text((W2 - 6 * S, y1 + 6 * S), "0", font=ftiny, fill=(150, 166, 188, 255), anchor="rt")
    d.text((x0, y1 + 6 * S), ("-60s" if span >= 59 else "-%ds" % int(round(span))),
           font=ftiny, fill=(124, 138, 158, 255), anchor="la")
    return img.resize((W, H), Image.LANCZOS)


def _latency_chart_image(hist, W, H):
    from PIL import Image, ImageDraw
    S = 2
    W2, H2 = W * S, H * S
    img = Image.new("RGBA", (W2, H2), (11, 15, 23, 255))
    d = ImageDraw.Draw(img)
    pad_l, pad_r, pad_t, pad_b = 16 * S, 60 * S, 26 * S, 22 * S
    x0, y0 = pad_l, pad_t
    x1, y1 = W2 - pad_r, H2 - pad_b
    cw, ch = max(10, x1 - x0), max(10, y1 - y0)
    for i in range(5):
        yy = y0 + ch * i / 4
        d.line([(x0, yy), (x1, yy)], fill=(27, 38, 54, 255), width=S)
    for i in range(7):
        xx = x0 + cw * i / 6
        d.line([(xx, y0), (xx, y1)], fill=(20, 28, 41, 255), width=S)
    if len(hist) < 1:
        d.text((W2 / 2, H2 / 2), T("延迟走势"), font=_pil_font(9 * S),
               fill=(124, 138, 158, 255), anchor="mm")
        return img.resize((W, H), Image.LANCZOS)
    hist = list(hist[-240:])
    vals = [float(dd or 0) for _, dd in hist]
    ok = [v for v in vals if v > 0] or [1.0]
    vmax = max(50.0, max(ok) * 1.2)
    t1 = hist[-1][0]
    span = max(60.0, t1 - hist[0][0])
    t0 = t1 - span
    pts = []
    fails = []
    for ts, dd in hist:
        x = x0 + cw * min(1.0, max(0.0, (ts - t0) / span))
        val = float(dd or 0)
        if val > 0:
            y = y0 + ch * (1 - min(1.0, val / vmax))
            pts.append((x, y))
        else:
            fails.append(x)
    if len(pts) >= 2:
        sp = _catmull(pts, 10)
        _area_fill(img, sp, (88, 183, 255), y0, y1, 92, 2)
        d.line(sp, fill=(88, 183, 255, 255), width=2 * S, joint="curve")
    elif len(pts) == 1:
        x, y = pts[0]
        r = 3 * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=(88, 183, 255, 255))
    for x in fails[-40:]:
        r = 2.5 * S
        d.ellipse([x - r, y1 - r, x + r, y1 + r], fill=(255, 107, 107, 255))
    fsmall = _pil_font(8 * S)
    ftiny = _pil_font(7 * S)
    d.text((x0, 8 * S), T("延迟走势") + " (ms)", font=fsmall, fill=(150, 166, 188, 255))
    d.text((W2 - 6 * S, 4 * S), "%d ms" % int(vmax), font=ftiny,
           fill=(150, 166, 188, 255), anchor="rt")
    d.text((W2 - 6 * S, y1 + 6 * S), "0", font=ftiny, fill=(150, 166, 188, 255), anchor="rt")
    d.text((x0, y1 + 6 * S), time.strftime("%H:%M:%S", time.localtime(t0)), font=ftiny,
           fill=(124, 138, 158, 255), anchor="la")
    d.text((x1, y1 + 6 * S), time.strftime("%H:%M:%S", time.localtime(t1)), font=ftiny,
           fill=(124, 138, 158, 255), anchor="rt")
    if len(hist) == 1:
        d.text((W2 / 2, y0 + ch * 0.35), T("刚连接，等待下一次探活自动记录"),
               font=ftiny, fill=(124, 138, 158, 255), anchor="mm")
    if fails:
        fx = x0 + 250 * S
        r = 2.5 * S
        d.ellipse([fx - r, 12 * S - r, fx + r, 12 * S + r], fill=(255, 107, 107, 255))
        d.text((fx + 7 * S, 5 * S), T("失败"), font=ftiny, fill=(150, 166, 188, 255))
    return img.resize((W, H), Image.LANCZOS)


class Toolbox:
    def __init__(self, app, tab="subs"):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title(T("云屿工具箱"))
        self.win.configure(bg=BG)
        self.win.geometry("900x740")
        self.win.minsize(820, 620)
        self.win.transient(app.root)
        try:
            from app import set_window_icon
            set_window_icon(self.win)
        except Exception:
            pass
        self._tabs = {}
        self._nav = {}
        self._current = None
        left = tk.Frame(self.win, bg=CARD, width=150)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Label(left, text=T("云屿"), bg=CARD, fg=FG,
                 font=("Microsoft YaHei UI", 13, "bold"), padx=16, pady=16).pack(fill="x")
        self.right = tk.Frame(self.win, bg=BG)
        self.right.pack(side="left", fill="both", expand=True)
        self._nav_items()
        self._build_all()
        _localize_static(self.win)
        self.show_tab(tab)
        for _d in (60, 250):
            self.win.after(_d, lambda: uk.dark_titlebar(self.win))
        self.win.bind("<Destroy>", self._on_destroy)
        uk.center_window(self.win, app.root, 900, 740)

    def show(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
        except Exception:
            pass

    def _on_destroy(self, e):
        if e.widget is self.win:
            try:
                if getattr(self, "_stats_job", None):
                    self.win.after_cancel(self._stats_job)
            except Exception:
                pass

    def _nav_items(self):
        items = [
            ("subs", "≡", "订阅管理"), ("nodes", "◎", "节点工坊"), ("route", "⑂", "分流规则"),
            ("diag", "◈", "网络诊断"), ("unlock", "✓", "解锁与质量"), ("stats", "∿", "流量与延迟"),
            ("backup", "⇄", "备份与同步"), ("lan", "⌂", "局域网共享"), ("update", "↑", "更新安全"),
        ]
        for key, icon, label in items:
            b = tk.Button(self.win, text=icon + "  " + T(label), anchor="w", padx=16, pady=9,
                          bg=BG, fg=FG, activebackground=CARD3, activeforeground=ACCENT,
                          relief="flat", bd=0, font=("Microsoft YaHei UI", 10),
                          command=lambda k=key: self.show_tab(k))
            b.pack(in_=self.win.winfo_children()[0], fill="x")
            self._nav[key] = b
        # pack order fix: buttons got packed into left; save ref via master
        # (winfo_children()[0] is left frame)

    def _build_all(self):
        builders = {
            "subs": self._build_subs, "nodes": self._build_nodes_tab, "route": self._build_route,
            "diag": self._build_diag, "unlock": self._build_unlock,
            "stats": self._build_stats, "backup": self._build_backup,
            "lan": self._build_lan, "update": self._build_update,
        }
        for key, fn in builders.items():
            fr = tk.Frame(self.right, bg=BG)
            self._tabs[key] = fr
            fn(fr)

    def show_tab(self, key):
        if key not in self._tabs:
            key = "subs"
        for k, fr in self._tabs.items():
            fr.pack_forget()
            self._nav[k].configure(bg=CARD3 if k == key else BG,
                                   fg=ACCENT if k == key else FG)
        self._tabs[key].pack(fill="both", expand=True, padx=16, pady=14)
        self._current = key
        if key == "subs":
            self._refresh_subs()
        elif key == "nodes":
            self._nodes_load()
        elif key == "stats":
            self._stats_loop()
        elif key == "update":
            self._refresh_backups()

    # ------------------------------------------------------------ 订阅
    def _build_subs(self, fr):
        top = tk.Label(fr, text="多订阅管理（每个订阅单独更新，节点按订阅标记）",
                       bg=BG, fg=FG, font=("Microsoft YaHei UI", 11, "bold"))
        top.pack(anchor="w", pady=(0, 8))
        box = tk.Frame(fr, bg=BORDER, padx=1, pady=1)
        box.pack(fill="both", expand=True)
        cols = ("name", "count", "auto", "updated", "next", "url")
        self.sub_tree = ttk.Treeview(box, columns=cols, show="headings", height=9)
        for c, (t, w) in {"name": ("名称", 94), "count": ("节点数", 78),
                          "auto": ("自动更新", 98), "updated": ("更新时间", 114),
                          "next": ("下次更新", 114), "url": ("订阅地址", 212)}.items():
            self.sub_tree.heading(c, text=T(t))
            self.sub_tree.column(c, width=w, anchor="w" if c in ("name", "url") else "center")
        self.sub_tree.pack(fill="both", expand=True)
        self.sub_tree.bind("<<TreeviewSelect>>", lambda e: self._sub_load_plan())
        row = tk.Frame(fr, bg=BG)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="名称", bg=BG, fg=DIM).pack(side="left")
        self.sub_name = tk.StringVar()
        ttk.Entry(row, textvariable=self.sub_name, width=12).pack(side="left", padx=(4, 8))
        tk.Label(row, text="订阅链接", bg=BG, fg=DIM).pack(side="left")
        self.sub_url = tk.StringVar()
        ttk.Entry(row, textvariable=self.sub_url).pack(side="left", fill="x", expand=True, padx=(4, 8))
        uk.Btn(row, "添加/更新", self._sub_add, kind="primary", height=30, pad=12).pack(side="left")
        row2 = tk.Frame(fr, bg=BG)
        row2.pack(fill="x", pady=(8, 0))
        uk.Btn(row2, "更新选中", self._sub_update_sel, kind="secondary", height=30, pad=14).pack(side="left")
        uk.Btn(row2, "更新全部", self._sub_update_all, kind="secondary", height=30, pad=14).pack(side="left", padx=(8, 0))
        uk.Btn(row2, "删除选中", self._sub_delete, kind="danger", height=30, pad=14).pack(side="left", padx=(8, 0))
        uk.Btn(row2, "回滚更新", self._sub_rollback, kind="secondary", height=30, pad=12).pack(side="left", padx=(8, 0))
        self.sub_info = tk.Label(row2, text="", bg=BG, fg=DIM, font=("Microsoft YaHei UI", 9),
                                 wraplength=260, justify="left")
        self.sub_info.pack(side="left", padx=(12, 0))
        row3 = tk.Frame(fr, bg=BG)
        row3.pack(fill="x", pady=(8, 0))
        self.var_sub_auto = tk.BooleanVar(value=True)
        uk.Check(row3, "选中订阅自动更新", self.var_sub_auto, parent_bg=BG).pack(side="left")
        tk.Label(row3, text="间隔(小时)", bg=BG, fg=DIM).pack(side="left", padx=(12, 0))
        self.var_sub_interval = tk.StringVar(value="6")
        ttk.Entry(row3, textvariable=self.var_sub_interval, width=5).pack(side="left", padx=(4, 8))
        uk.Btn(row3, "保存订阅计划", self._sub_save_plan, kind="secondary", height=28, pad=10).pack(side="left")

    def _refresh_subs(self):
        try:
            self.sub_tree.delete(*self.sub_tree.get_children())
            subs = X.load_subs()
            try:
                self.sub_info.configure(text=(T("还没有订阅，填写名称和链接后点「添加/更新」") if not subs else ""))
            except Exception:
                pass
            for s in subs:
                nxt = s.get("next_update")
                nxt_txt = time.strftime("%m-%d %H:%M", time.localtime(nxt)) if nxt else "-"
                self.sub_tree.insert("", "end", iid=s.get("id"), values=(
                    s.get("name", ""), s.get("count", 0),
                    T("开") if s.get("auto_update", True) else T("关"),
                    s.get("updated", ""), nxt_txt, s.get("url", "")))
                d = s.get("last_diff") or {}
                if d:
                    txt = T("上次更新：新增{}+ 删除{}− 保留{} 节点").format(
                        d.get("added", 0), d.get("removed", 0), d.get("kept", 0))
                    if d.get("changed"):
                        txt += T("，属性变化{}").format(d.get("changed", 0))
                    self.sub_tree.set(s.get("id"), "auto", T("开") if s.get("auto_update", True) else T("关"))
                    try:
                        self._sub_diff_text = getattr(self, "_sub_diff_text", "")
                    except Exception:
                        pass
        except Exception:
            pass

    def _sub_sel(self):
        sel = self.sub_tree.selection()
        return sel[0] if sel else None

    def _sub_add(self):
        url = self.sub_url.get().strip()
        name = self.sub_name.get().strip()
        if not url:
            messagebox.showinfo("订阅", "先填写订阅链接")
            return
        self._sub_work(None, url, name)

    def _sub_update_sel(self):
        sid = self._sub_sel()
        if not sid:
            messagebox.showinfo("订阅", "先在列表里选中一个订阅")
            return
        self._sub_work(sid)

    def _sub_update_all(self):
        subs = X.load_subs()
        if not subs:
            messagebox.showinfo("订阅", "还没有订阅")
            return
        self._sub_work(None, None, None, all_subs=True)

    def _sub_load_plan(self):
        sid = self._sub_sel()
        if not sid:
            return
        try:
            for rec in X.load_subs():
                if rec.get("id") == sid:
                    self.var_sub_auto.set(bool(rec.get("auto_update", True)))
                    self.var_sub_interval.set(str(rec.get("interval_hours", 6)))
                    d = rec.get("last_diff") or {}
                    if d:
                        txt = T("上次更新：新增{}+ 删除{}− 保留{} 节点").format(
                            d.get("added", 0), d.get("removed", 0), d.get("kept", 0))
                        if d.get("changed"):
                            txt += T("，属性变化{}").format(d.get("changed", 0))
                        try:
                            self.sub_info.configure(text=txt)
                        except Exception:
                            pass
                    break
        except Exception:
            pass

    def _sub_save_plan(self):
        sid = self._sub_sel()
        if not sid:
            messagebox.showinfo("订阅", "先在列表里选中一个订阅")
            return
        try:
            hrs = float(self.var_sub_interval.get().strip())
            if not (1 <= hrs <= 168):
                raise ValueError
        except Exception:
            messagebox.showwarning("订阅计划", "间隔需要是 1-168 小时")
            return
        subs = X.load_subs()
        for rec in subs:
            if rec.get("id") == sid:
                rec["auto_update"] = bool(self.var_sub_auto.get())
                rec["interval_hours"] = hrs
                rec["next_update"] = time.time() + (hrs * 3600 if rec["auto_update"] else 365 * 86400)
                break
        X.save_subs(subs)
        self._refresh_subs()
        self.app._log("订阅计划已保存", "ok")

    def _sub_delete(self):
        sid = self._sub_sel()
        if not sid:
            return
        if not messagebox.askyesno("删除订阅", "删除该订阅及其全部节点？"):
            return
        nodes = self.app.nodes
        X.delete_subscription(sid, nodes)
        F.save_nodes(nodes)
        self.app.refresh_tree()
        self._refresh_subs()
        self.app._log("已删除订阅 " + sid, "warn")

    def _sub_work(self, sid=None, url=None, name="", all_subs=False):
        self.sub_info.configure(text=T("正在更新…"))

        def job():
            try:
                nodes = list(self.app.nodes)
                msgs = []
                if all_subs:
                    for s in X.load_subs():
                        try:
                            p, a, sid2, nm = X.update_subscription(s.get("id"), nodes)
                            msgs.append("%s: 解析 %d / 新增 %d" % (nm, p, a))
                        except Exception as e:
                            msgs.append("%s 失败: %s" % (s.get("name"), e))
                elif sid:
                    p, a, sid2, nm = X.update_subscription(sid, nodes)
                    msgs.append("%s: 解析 %d / 新增 %d" % (nm, p, a))
                else:
                    p, a, sid2, nm = X.import_subscription(url, name, nodes)
                    msgs.append("%s: 解析 %d / 新增 %d" % (nm, p, a))
                F.save_nodes(nodes)
                msg = "；".join(msgs)
                self.app.root.after(0, lambda: self._sub_done(nodes, msg))
            except Exception as e:
                err = str(e)
                self.app.root.after(0, lambda: self._sub_fail(err))

        threading.Thread(target=job, daemon=True).start()

    def _sub_done(self, nodes, msg):
        self.app.nodes = nodes
        self.app.delays = {}
        self.app.speeds = {}
        self.app.refresh_tree()
        self._refresh_subs()
        self.sub_info.configure(text=T("更新完成"))
        self.app._log("订阅更新: " + msg, "ok")

    def _sub_fail(self, err):
        self.sub_info.configure(text=T("失败: ") + err)
        self.app._log("订阅更新失败: " + err, "err")

    def _sub_rollback(self):
        sid = self._sub_sel()
        if not sid:
            messagebox.showinfo(T("回滚订阅"), T("先在列表里选中一个订阅"))
            return
        if not messagebox.askyesno(T("回滚订阅"), T("用这个订阅上一次更新前的节点覆盖当前节点？")):
            return
        def job():
            try:
                count = X.rollback_subscription(sid, self.app.nodes)
                F.save_nodes(self.app.nodes)
                msg = T("已回滚订阅节点：{} 个").format(count)
                self.app.root.after(0, lambda: (self._sub_done(self.app.nodes, msg), self.app.refresh_tree()))
            except Exception as e:
                self.app.root.after(0, lambda: self._sub_fail(str(e)))
        self.app._log(T("正在回滚订阅节点…"), "hl")
        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------ 节点工坊
    def _build_nodes_tab(self, fr):
        tk.Label(fr, text="节点工坊（场景优选 / 测速 / 巡检 / 全项诊断）", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        # scene
        row = tk.Frame(fr, bg=BG); row.pack(fill="x", pady=(2, 6))
        tk.Label(row, text="优选场景", bg=BG, fg=DIM).pack(side="left")
        self.var_goal = tk.StringVar(value="general")
        for val, label in (("general", "通用"), ("stream", "视频流媒体"), ("ai", "AI 接口"),
                           ("github", "GitHub"), ("game", "游戏低延迟")):
            uk.Radio(row, label, self.var_goal, val, parent_bg=BG).pack(side="left", padx=(10, 0))
        # urltest
        row = tk.Frame(fr, bg=BG); row.pack(fill="x", pady=(2, 6))
        self.var_kernel_urltest = tk.BooleanVar(value=False)
        uk.Check(row, "启用内核级自动择速 (urltest)", self.var_kernel_urltest, parent_bg=BG).pack(side="left")
        tk.Label(row, text="候选数", bg=BG, fg=DIM).pack(side="left", padx=(10, 0))
        self.var_ut_cand = tk.StringVar(value="8")
        ttk.Entry(row, textvariable=self.var_ut_cand, width=4).pack(side="left", padx=(3, 8))
        tk.Label(row, text="间隔", bg=BG, fg=DIM).pack(side="left")
        self.var_ut_int = tk.StringVar(value="3m")
        ttk.Entry(row, textvariable=self.var_ut_int, width=5).pack(side="left", padx=(3, 8))
        tk.Label(row, text="容差(ms)", bg=BG, fg=DIM).pack(side="left")
        self.var_ut_tol = tk.StringVar(value="50")
        ttk.Entry(row, textvariable=self.var_ut_tol, width=5).pack(side="left", padx=(3, 8))
        # test row
        row = tk.Frame(fr, bg=BG); row.pack(fill="x", pady=(2, 6))
        tk.Label(row, text="测试模式", bg=BG, fg=DIM).pack(side="left")
        self.var_test_mode = tk.StringVar(value="http")
        self.dd_test_mode = uk.Dropdown(row, ("http", "tcp", "bandwidth"), self.var_test_mode,
                                        parent_bg=BG, height=30, width=112)
        self.dd_test_mode.pack(side="left", padx=(4, 8))
        tk.Label(row, text="测试地址", bg=BG, fg=DIM).pack(side="left")
        self.var_test_url = tk.StringVar(value="http://www.gstatic.com/generate_204")
        ttk.Entry(row, textvariable=self.var_test_url, width=24).pack(side="left", padx=(4, 8), fill="x", expand=True)
        tk.Label(row, text="超时ms", bg=BG, fg=DIM).pack(side="left")
        self.var_test_timeout = tk.StringVar(value="6000")
        ttk.Entry(row, textvariable=self.var_test_timeout, width=6).pack(side="left", padx=(3, 8))
        tk.Label(row, text="并发", bg=BG, fg=DIM).pack(side="left")
        self.var_test_conc = tk.StringVar(value="16")
        ttk.Entry(row, textvariable=self.var_test_conc, width=4).pack(side="left", padx=(3, 0))
        # check row
        row = tk.Frame(fr, bg=BG); row.pack(fill="x", pady=(2, 6))
        self.var_only_new = tk.BooleanVar(value=False)
        uk.Check(row, "刷新后只测新节点", self.var_only_new, parent_bg=BG).pack(side="left")
        self.var_bg_inspect = tk.BooleanVar(value=False)
        uk.Check(row, "后台定时巡检", self.var_bg_inspect, parent_bg=BG).pack(side="left", padx=(12, 0))
        tk.Label(row, text="间隔(分钟)", bg=BG, fg=DIM).pack(side="left", padx=(8, 0))
        self.var_bg_min = tk.StringVar(value="30")
        ttk.Entry(row, textvariable=self.var_bg_min, width=5).pack(side="left", padx=(3, 0))
        # buttons row
        row = tk.Frame(fr, bg=BG); row.pack(fill="x", pady=(4, 4))
        uk.Btn(row, "保存节点设置", self._nodes_save, kind="primary", height=30, pad=12).pack(side="left")
        uk.Btn(row, "测试选中节点", lambda: self.app._test_nodes(self.app._selected_indices()), kind="secondary", height=30, pad=10).pack(side="left", padx=(6, 0))
        uk.Btn(row, "批量改标签", lambda: self.app._edit_tags(self.app._selected_indices()), kind="secondary", height=30, pad=10).pack(side="left", padx=(6, 0))
        uk.Btn(row, "设置权重", lambda: self.app._set_weight(self.app._selected_indices()), kind="secondary", height=30, pad=10).pack(side="left", padx=(6, 0))
        uk.Btn(row, "复制链接", lambda: self.app._copy_links(self.app._selected_indices()), kind="secondary", height=30, pad=10).pack(side="left", padx=(6, 0))
        # export row
        row = tk.Frame(fr, bg=BG); row.pack(fill="x", pady=(2, 6))
        tk.Label(row, text="导出", bg=BG, fg=DIM).pack(side="left")
        uk.Btn(row, "分享链接", self._export_links, kind="secondary", height=28, pad=10).pack(side="left", padx=(6, 0))
        uk.Btn(row, "V2Ray", self._export_v2ray, kind="secondary", height=28, pad=10).pack(side="left", padx=(6, 0))
        uk.Btn(row, "Clash", self._export_clash, kind="secondary", height=28, pad=10).pack(side="left", padx=(6, 0))
        uk.Btn(row, "sing-box", self._export_singbox, kind="secondary", height=28, pad=10).pack(side="left", padx=(6, 0))
        uk.Btn(row, "二维码", self._export_qr, kind="secondary", height=28, pad=10).pack(side="left", padx=(6, 0))
        # full diag row
        row = tk.Frame(fr, bg=BG); row.pack(fill="x", pady=(2, 4))
        uk.Btn(row, "全项诊断（出口/解锁/泄漏/质量）", self._full_diag_run, kind="primary", height=30, pad=12).pack(side="left")
        uk.Btn(row, "复制诊断结果", self._full_diag_copy, kind="ghost", height=30, pad=10).pack(side="left", padx=(6, 0))
        self.nodes_diag = tk.Text(fr, height=12, bg="#0b0d12", fg="#b8c2d6", relief="flat",
                                  font=("Consolas", 9), wrap="word", padx=10, pady=8)
        self.nodes_diag.pack(fill="both", expand=True, pady=(4, 0))
        self.nodes_diag.insert("1.0", T("这里是节点工坊：可设置优选场景、urltest、测试模式、后台巡检，并运行全项诊断。") + "\n")
        self.nodes_diag.configure(state="disabled")

    def _nodes_load(self):
        s = F.load_settings()
        try:
            self.var_goal.set(str(s.get("prefer_goal") or "general"))
            self.var_kernel_urltest.set(bool(s.get("kernel_urltest", False)))
            self.var_ut_cand.set(str(s.get("urltest_candidates", 8)))
            self.var_ut_int.set(str(s.get("urltest_interval", "3m")))
            self.var_ut_tol.set(str(s.get("urltest_tolerance", 50)))
            self.var_test_mode.set(str(s.get("test_mode", "http") or "http"))
            try:
                self.dd_test_mode._refresh_btn()
            except Exception:
                pass
            self.var_test_url.set(str(s.get("test_url", "http://www.gstatic.com/generate_204")))
            self.var_test_timeout.set(str(s.get("test_timeout_ms", 6000)))
            self.var_test_conc.set(str(s.get("batch_concurrency", 16)))
            self.var_only_new.set(bool(s.get("only_test_new", False)))
            self.var_bg_inspect.set(bool(s.get("bg_inspect", False)))
            self.var_bg_min.set(str(s.get("bg_inspect_min", 30)))
        except Exception:
            pass

    def _nodes_save(self):
        s = F.load_settings()
        try:
            s["prefer_goal"] = self.var_goal.get() or "general"
            s["kernel_urltest"] = bool(self.var_kernel_urltest.get())
            s["urltest_candidates"] = max(1, min(16, int(float(self.var_ut_cand.get() or 8))))
            s["urltest_interval"] = (self.var_ut_int.get().strip() or "3m")
            s["urltest_tolerance"] = max(0, int(float(self.var_ut_tol.get() or 50)))
            mode = (self.var_test_mode.get() or "http").lower()
            s["test_mode"] = mode if mode in ("http", "tcp", "bandwidth") else "http"
            s["test_url"] = self.var_test_url.get().strip() or "http://www.gstatic.com/generate_204"
            s["test_timeout_ms"] = max(1000, min(60000, int(float(self.var_test_timeout.get() or 6000))))
            s["batch_concurrency"] = max(1, min(64, int(float(self.var_test_conc.get() or 16))))
            s["only_test_new"] = bool(self.var_only_new.get())
            s["bg_inspect"] = bool(self.var_bg_inspect.get())
            s["bg_inspect_min"] = max(5, min(1440, int(float(self.var_bg_min.get() or 30))))
            F.save_settings(s)
            self.app.settings = s
            self.app._log(T("节点设置已保存（部分设置需重连生效）"), "ok")
            messagebox.showinfo(T("节点工坊"), T("节点设置已保存（部分设置需重连生效）"))
        except Exception as e:
            messagebox.showerror(T("节点工坊"), str(e))

    def _full_diag_run(self):
        try:
            self.nodes_diag.configure(state="normal"); self.nodes_diag.delete("1.0", "end")
            self.nodes_diag.insert("1.0", T("正在做全项诊断（出口/解锁/DNS/IPv6/WebRTC/质量）…") + "\n")
            self.nodes_diag.configure(state="disabled")
        except Exception:
            pass
        port = int(self.app.settings.get("mixed_port", 7890) or 7890)
        cport = int(self.app.settings.get("clash_port", 9090) or 9090)
        def job():
            try:
                txt = X.full_diagnostics(port, cport)
            except Exception as e:
                txt = T("全项诊断失败: ") + str(e)
            def show():
                try:
                    self.nodes_diag.configure(state="normal"); self.nodes_diag.delete("1.0", "end")
                    self.nodes_diag.insert("1.0", txt); self.nodes_diag.configure(state="disabled")
                except Exception:
                    pass
                self.app._log(T("全项诊断完成"), "ok")
            self.app.root.after(0, show)
        threading.Thread(target=job, daemon=True).start()

    def _full_diag_copy(self):
        try:
            txt = self.nodes_diag.get("1.0", "end-1c")
            self.win.clipboard_clear(); self.win.clipboard_append(txt)
            self.app._set_status(T("诊断结果已复制到剪贴板"))
        except Exception:
            pass

    # ------------------------------------------------------------ 分流规则
    def _build_route(self, fr):
        tk.Label(fr, text="分流模式、策略与自定义规则（保存后重连生效）", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 4))
        st = F.load_settings()
        self.var_route_mode = tk.StringVar(value=st.get("route_mode", "rule"))
        row = tk.Frame(fr, bg=BG)
        row.pack(anchor="w", pady=(0, 4))
        for val, label in (("rule", "规则分流 (推荐)"), ("global", "全局代理"), ("direct", "全部直连")):
            uk.Radio(row, label, self.var_route_mode, val, parent_bg=BG).pack(side="left", padx=(0, 14))
        # 策略组 & 订阅来源
        p1 = tk.Frame(fr, bg=BG)
        p1.pack(fill="x", pady=(2, 2))
        tk.Label(p1, text="选路策略", bg=BG, fg=DIM).pack(side="left")
        raw_labels = {"auto": "自动选择 (推荐)", "manual": "手动选择", "balance": "负载均衡", "failover": "故障转移"}
        labels = {k: T(v) for k, v in raw_labels.items()}
        self.var_policy = tk.StringVar(value=labels.get(st.get("policy_mode", "auto"), labels["auto"]))
        uk.Dropdown(p1, [labels[k] for k in ("auto", "manual", "balance", "failover")],
                    self.var_policy, parent_bg=BG, width=150, height=28).pack(side="left", padx=(6, 12))
        tk.Label(p1, text="策略限制订阅分组", bg=BG, fg=DIM).pack(side="left")
        self.var_policy_sub = tk.StringVar(value=str(st.get("policy_sub", "") or ""))
        ttk.Entry(p1, textvariable=self.var_policy_sub, width=18).pack(side="left", padx=(6, 0))

        c1 = tk.Frame(fr, bg=BG)
        c1.pack(fill="x", pady=(2, 2))
        self.var_default_rules = tk.BooleanVar(value=bool(st.get("default_rules", True)))
        uk.Check(c1, "启用默认国内直连规则", self.var_default_rules, parent_bg=BG).pack(side="left")
        self.var_tls_frag = tk.BooleanVar(value=bool(st.get("tls_fragment", False)))
        uk.Check(c1, "TLS 分片混淆", self.var_tls_frag, parent_bg=BG).pack(side="left", padx=(12, 0))
        c1b = tk.Frame(fr, bg=BG)
        c1b.pack(fill="x", pady=(2, 2))
        self.var_tls_record = tk.BooleanVar(value=bool(st.get("tls_record_fragment", False)))
        uk.Check(c1b, "TLS 记录分片", self.var_tls_record, parent_bg=BG).pack(side="left")
        self.var_dns_protect = tk.BooleanVar(value=bool(st.get("dns_protect", True)))
        uk.Check(c1b, "DNS 覆写保护", self.var_dns_protect, parent_bg=BG).pack(side="left", padx=(12, 0))

        d1 = tk.Frame(fr, bg=BG)
        d1.pack(fill="x", pady=(2, 2))
        tk.Label(d1, text="远程 DNS", bg=BG, fg=DIM).pack(side="left")
        self.var_dns_remote = tk.StringVar(value=str(st.get("dns_remote", "8.8.8.8") or "8.8.8.8"))
        ttk.Entry(d1, textvariable=self.var_dns_remote, width=16).pack(side="left", padx=(6, 12))
        tk.Label(d1, text="本地 DNS", bg=BG, fg=DIM).pack(side="left")
        self.var_dns_local = tk.StringVar(value=str(st.get("dns_local", "223.5.5.5") or "223.5.5.5"))
        ttk.Entry(d1, textvariable=self.var_dns_local, width=16).pack(side="left", padx=(6, 0))

        self.route_texts = {}
        def area(key, label, hint=""):
            lf = tk.Frame(fr, bg=BG)
            lf.pack(fill="both", expand=True, pady=(3, 0))
            tk.Label(lf, text=label, bg=BG, fg=FG, anchor="w", font=("Microsoft YaHei UI", 8)).pack(fill="x")
            if hint:
                tk.Label(lf, text=hint, bg=BG, fg=DIM, font=("Microsoft YaHei UI", 8)).pack(anchor="w")
            t = tk.Text(lf, height=2, bg=CARD2, fg=FG, insertbackground=FG, relief="flat",
                        font=("Consolas", 9), padx=6, pady=3)
            t.pack(fill="both", expand=True)
            val = st.get(key, [])
            if isinstance(val, (list, tuple)):
                val = "\n".join(str(x) for x in val)
            t.insert("1.0", val or "")
            self.route_texts[key] = t
            return t
        area("custom_proxy_domains", "强制走代理的域名 (每行一个，支持后缀匹配)")
        area("custom_direct_domains", "强制直连的域名 (每行一个)")
        area("custom_proxy_ips", "强制走代理的 IP/CIDR (每行一个)")
        area("custom_direct_ips", "强制直连的 IP/CIDR (每行一个)")
        area("process_proxy", "强制走代理的进程名 (如 chrome.exe，每行一个)")
        area("process_direct", "强制直连的进程名 (如 steam.exe，每行一个)")
        area("custom_rules", "自定义兜底规则（每行: proxy|direct 条件，如 proxy domain:example.com 或 direct process:steam.exe）")
        bar = tk.Frame(fr, bg=BG)
        bar.pack(fill="x", pady=(6, 0))
        uk.Btn(bar, "保存分流设置", self._save_route, kind="primary", height=30, pad=16).pack(side="left")
        tk.Label(bar, text="保存后重连生效", bg=BG, fg=DIM,
                 font=("Microsoft YaHei UI", 8)).pack(side="left", padx=(10, 0))

    def _save_route(self):
        s = F.load_settings()
        s["route_mode"] = self.var_route_mode.get()
        labels = {"auto": "auto", "manual": "manual", "balance": "balance", "failover": "failover"}
        raw_labels = {"auto": "自动选择 (推荐)", "manual": "手动选择", "balance": "负载均衡", "failover": "故障转移"}
        rev = {T(v): k for k, v in raw_labels.items()}
        rev.update({v: k for k, v in raw_labels.items()})
        s["policy_mode"] = rev.get(self.var_policy.get(), "auto")
        s["policy_sub"] = self.var_policy_sub.get().strip()
        s["default_rules"] = bool(self.var_default_rules.get())
        s["tls_fragment"] = bool(self.var_tls_frag.get())
        s["tls_record_fragment"] = bool(self.var_tls_record.get())
        s["dns_protect"] = bool(self.var_dns_protect.get())
        remote = self.var_dns_remote.get().strip() or "8.8.8.8"
        local = self.var_dns_local.get().strip() or "223.5.5.5"
        s["dns_remote"] = remote; s["dns_remote2"] = remote
        s["dns_local"] = local
        for k, t in self.route_texts.items():
            s[k] = _split_lines(t.get("1.0", "end"))
        F.save_settings(s)
        self.app.settings.update(s)
        self.app._log(T("分流设置已保存（重连生效）：") + s["route_mode"], "ok")
        self.app._set_status(T("分流设置已保存，重连生效"))
        messagebox.showinfo(T("分流设置"), T("已保存，重连节点后生效。"))

    # ------------------------------------------------------------ 诊断
    def _build_diag(self, fr):
        tk.Label(fr, text="网络诊断与一键修复", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        bar = tk.Frame(fr, bg=BG)
        bar.pack(fill="x")
        uk.Btn(bar, "一键诊断", self._diag_run, kind="primary", height=32, pad=18).pack(side="left")
        uk.Btn(bar, "防泄漏检测", self._diag_leak, kind="secondary", height=32, pad=18).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "一键修复网络", self._diag_repair, kind="secondary", height=32, pad=18).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "复制结果", self._diag_copy, kind="ghost", height=32, pad=14).pack(side="left", padx=(8, 0))
        self.diag_out = tk.Text(fr, height=18, bg="#0b0d12", fg="#b8c2d6", relief="flat",
                                font=("Consolas", 9), wrap="word", padx=10, pady=8)
        self.diag_out.pack(fill="both", expand=True, pady=(8, 0))
        self.diag_out.insert("1.0", T("点「一键诊断」检查内核、端口、系统代理、出口和日志错误。\n"
                                    "点「一键修复网络」会停掉内核/清理系统代理/刷新 DNS 后重连当前节点。\n"))
        self.diag_out.configure(state="disabled")

    def _set_text(self, widget, text):
        try:
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", T(text))
            widget.configure(state="disabled")
        except Exception:
            pass

    def _append_text(self, widget, text):
        try:
            widget.configure(state="normal")
            widget.insert("end", T(text) + "\n")
            widget.see("end")
            widget.configure(state="disabled")
        except Exception:
            pass

    def _diag_run(self):
        self._append_text(self.diag_out, T("正在诊断…"))
        def job():
            try:
                txt = X.run_diagnostics(self.app)
            except Exception as e:
                txt = T("诊断失败: ") + str(e)
            self.app.root.after(0, lambda: self._set_text(self.diag_out, txt))
        threading.Thread(target=job, daemon=True).start()

    def _diag_leak(self):
        port = int(self.app.settings.get("mixed_port", 7890) or 7890)
        cport = int(self.app.settings.get("clash_port", 9090) or 9090)
        self._append_text(self.diag_out, T("正在做 DNS/IPv6/WebRTC 泄漏检测…"))
        def job():
            try:
                txt = X.check_leaks(port, cport)
            except Exception as e:
                txt = T("泄漏检测失败: ") + str(e)
            self.app.root.after(0, lambda: self._append_text(self.diag_out, txt))
        threading.Thread(target=job, daemon=True).start()

    def _diag_repair(self):
        if not messagebox.askyesno("一键修复", "将断开当前连接、关闭系统代理、刷新 DNS，然后重连当前/选中节点，继续？"):
            return
        idx = self.app.current_idx
        if idx is None or idx < 0 or idx >= len(self.app.nodes):
            idx = self.app.selected()
        self._append_text(self.diag_out, T("开始一键修复…"))

        def job():
            lines = ["=== 一键修复 ==="]
            try:
                self.app._stop_all()
                F.set_system_proxy(enable=False)
                lines.append("已停止内核并关闭系统代理")
                X.flush_dns()
                lines.append("已刷新 DNS")
                self.app.root.after(0, lambda: self.app._apply_state(False, "未连接"))
                lines.append("准备重连: " + ("节点 #%s" % idx if idx is not None else "智能连接"))
            except Exception as e:
                lines.append("修复过程出错: " + str(e))
            out = "\n".join(lines)
            self.app.root.after(0, lambda: self._append_text(self.diag_out, out))
            if idx is not None and 0 <= idx < len(self.app.nodes):
                self.app.root.after(500, lambda: self.app._connect_idx(idx))
            elif self.app.nodes:
                self.app.root.after(500, lambda: self.app.on_smart())
        threading.Thread(target=job, daemon=True).start()

    def _diag_copy(self):
        try:
            txt = self.diag_out.get("1.0", "end-1c")
            self.win.clipboard_clear()
            self.win.clipboard_append(txt)
            self.app._set_status("诊断结果已复制到剪贴板")
        except Exception:
            pass

    # ------------------------------------------------------------ 解锁与质量
    def _build_unlock(self, fr):
        tk.Label(fr, text="解锁检测 / 节点质量（需要先连接节点）", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        bar = tk.Frame(fr, bg=BG)
        bar.pack(fill="x")
        uk.Btn(bar, "解锁 / 可访问性检测", self._unlock_run, kind="primary", height=32, pad=16).pack(side="left")
        uk.Btn(bar, "当前节点质量", self._quality_run, kind="secondary", height=32, pad=16).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "导出分享链接", self._export_links, kind="secondary", height=32, pad=12).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "导出 V2Ray", self._export_v2ray, kind="secondary", height=32, pad=12).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "导出 Clash", self._export_clash, kind="secondary", height=32, pad=12).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "导出二维码", self._export_qr, kind="secondary", height=32, pad=12).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "清空", lambda: self._set_text(self.unlock_out, ""), kind="ghost", height=32, pad=10).pack(side="left", padx=(8, 0))
        self.unlock_out = tk.Text(fr, height=18, bg="#0b0d12", fg="#b8c2d6", relief="flat",
                                  font=("Consolas", 9), wrap="word", padx=10, pady=8)
        self.unlock_out.pack(fill="both", expand=True, pady=(8, 0))
        self.unlock_out.insert("1.0", T("通过当前本地代理测试 Google/YouTube/ChatGPT/OpenAI API/Netflix/Disney+ 的 HTTP 可达性，"
                                     "\n并解析当前出口地区。结果为可访问性参考，不等同于严格流媒体版权解锁判定。\n"))
        self.unlock_out.configure(state="disabled")

    def _save_export(self, title, default_name, content):
        path = filedialog.asksaveasfilename(title=T(title), initialfile=default_name,
                                            defaultextension=".txt",
                                            filetypes=[("文本", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(content)
            self.app._log(T("已导出：") + path, "ok")
            messagebox.showinfo(T("导出"), T("已保存到：") + path)
        except Exception as e:
            messagebox.showerror(T("导出失败"), str(e))

    def _export_links(self):
        self._save_export("导出分享链接", "cloudisle-links.txt", X.export_links(self.app.nodes))

    def _export_v2ray(self):
        self._save_export("导出 V2Ray 订阅", "cloudisle-v2ray.txt", X.export_v2ray_subscription(self.app.nodes))

    def _export_clash(self):
        self._save_export("导出 Clash 订阅", "cloudisle-clash.yaml", X.export_clash_subscription(self.app.nodes))

    def _export_singbox(self):
        self._save_export("导出 sing-box 订阅", "cloudisle-singbox.json", X.export_singbox_subscription(self.app.nodes))

    def _export_qr(self):
        idx = self.app.selected()
        if idx is None or idx < 0 or idx >= len(self.app.nodes):
            idx = 0
        if not self.app.nodes:
            messagebox.showinfo("导出二维码", "还没有节点")
            return
        n = self.app.nodes[idx]
        txt = X.node_to_link(n)
        if not txt:
            messagebox.showwarning("导出二维码", "该节点不支持导出分享链接")
            return
        path = filedialog.asksaveasfilename(title="保存二维码", initialfile="cloudisle-node.png",
                                            defaultextension=".png",
                                            filetypes=[("PNG 图片", "*.png"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            X.make_qr_png(txt, path)
            self.app._log(T("二维码已保存：") + path, "ok")
            messagebox.showinfo("导出二维码", "已保存到：" + chr(10) + path)
        except Exception as e:
            messagebox.showerror("导出二维码失败", str(e))

    def _unlock_run(self):
        port = int(self.app.settings.get("mixed_port", 7890) or 7890)
        if not self.app.connected:
            messagebox.showinfo("解锁检测", "先连接一个节点再检测")
            return
        self._append_text(self.unlock_out, "正在检测，请稍候…")
        def job():
            try:
                txt = X.check_unlock(port)
            except Exception as e:
                txt = "检测失败: " + str(e)
            self.app.root.after(0, lambda: self._append_text(self.unlock_out, txt))
        threading.Thread(target=job, daemon=True).start()

    def _quality_run(self):
        if not self.app.connected:
            messagebox.showinfo("节点质量", "先连接一个节点再测试")
            return
        port = int(self.app.settings.get("mixed_port", 7890) or 7890)
        cport = int(self.app.settings.get("clash_port", 9090) or 9090)
        self._append_text(self.unlock_out, "正在测试延迟波动/丢包/带宽…")
        def job():
            try:
                txt = X.node_quality(port, cport)
            except Exception as e:
                txt = "测试失败: " + str(e)
            self.app.root.after(0, lambda: self._append_text(self.unlock_out, txt))
        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------ 流量与延迟
    def _build_stats(self, fr):
        tk.Label(fr, text="今日流量与当前节点延迟走势", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        self.stats_lbl = tk.Label(fr, text="今日流量: —", bg=BG, fg=FG,
                                  font=("Microsoft YaHei UI", 10), anchor="w")
        self.stats_lbl.pack(fill="x")
        self.stats_speed = tk.Label(fr, text="实时速度: —", bg=BG, fg=DIM,
                                    font=("Microsoft YaHei UI", 9), anchor="w")
        self.stats_speed.pack(fill="x", pady=(2, 6))
        self.chart = tk.Canvas(fr, height=270, bg="#0b0d12", highlightthickness=0)
        self.chart.pack(fill="both", expand=True, pady=(4, 8))
        bar = tk.Frame(fr, bg=BG)
        bar.pack(fill="x")
        uk.Btn(bar, "刷新走势", lambda: self._draw_chart(), kind="secondary", height=30, pad=14).pack(side="left")
        uk.Btn(bar, "重置今日流量", self._reset_traffic, kind="ghost", height=30, pad=14).pack(side="left", padx=(8, 0))
        tk.Label(bar, text="延迟每 25 秒探活自动记录（最多 240 个点）", bg=BG, fg=DIM,
                 font=("Microsoft YaHei UI", 9)).pack(side="left", padx=(12, 0))

    def _reset_traffic(self):
        try:
            if self.app.traffic_monitor:
                self.app.traffic_monitor.reset_today()
            self.app._log("今日流量统计已重置", "warn")
            self._draw_chart()
        except Exception as e:
            self.app._log("重置流量失败: " + str(e), "err")

    def _stats_loop(self):
        if not self.win.winfo_exists():
            return
        try:
            tr = self.app.traffic or {}
            up = (tr.get("upload") or 0) / 1048576.0
            dn = (tr.get("download") or 0) / 1048576.0
            self.stats_lbl.configure(text=T("今日流量: ↓ %.1f MB  ↑ %.1f MB  (合计 %.1f MB)") % (dn, up, up + dn))
            self.stats_speed.configure(text=T("实时速度: ↓ %.2f MB/s  ↑ %.2f MB/s") % (
                (tr.get("down_speed") or 0) / 1048576.0,
                (tr.get("up_speed") or 0) / 1048576.0))
            self._draw_chart()
        except Exception:
            pass
        try:
            self._stats_job = self.win.after(2000, self._stats_loop)
        except Exception:
            pass

    def _draw_chart(self):
        try:
            cv = self.chart
            w = max(400, cv.winfo_width())
            h = max(200, cv.winfo_height())
            hist = list(self.app.latency_history or [])
            cv.delete("all")
            if len(hist) < 1:
                cv.create_text(w / 2, h / 2, text=T("连接后探活会自动记录延迟走势"),
                               fill=DIM, font=("Microsoft YaHei UI", 10))
                return
            from PIL import ImageTk
            img = _latency_chart_image(hist, w, h)
            self._chart_img = ImageTk.PhotoImage(img)
            cv.create_image(0, 0, image=self._chart_img, anchor="nw")
        except Exception:
            pass

    # ------------------------------------------------------------ 备份 / WebDAV
    def _build_backup(self, fr):
        tk.Label(fr, text="配置备份、恢复与 WebDAV 同步", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        tk.Label(fr, text="备份内容：设置、节点、订阅、流量统计；不包含内核和账号数据。",
                 bg=BG, fg=DIM, font=("Microsoft YaHei UI", 9)).pack(anchor="w")
        b1 = tk.Frame(fr, bg=BG)
        b1.pack(fill="x", pady=(10, 4))
        uk.Btn(b1, "立即备份配置", self._backup_now, kind="primary", height=32, pad=16).pack(side="left")
        uk.Btn(b1, "从备份文件恢复", self._backup_restore_file, kind="secondary", height=32, pad=16).pack(side="left", padx=(8, 0))
        uk.Btn(b1, "打开备份目录", self._open_backup_dir, kind="ghost", height=32, pad=12).pack(side="left", padx=(8, 0))
        self.backup_lbl = tk.Label(fr, text="备份目录: " + X.BACKUP_DIR, bg=BG, fg=DIM,
                                   font=("Consolas", 8), anchor="w")
        self.backup_lbl.pack(fill="x", pady=(2, 10))
        tk.Frame(fr, bg=BORDER, height=1).pack(fill="x", pady=(0, 10))
        tk.Label(fr, text="WebDAV 同步", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w")
        s = F.load_settings()
        self.wd_vars = {}
        for key, label, show in (("webdav_url", "地址 (如 https://dav.example.com/cloud)", ""),
                                 ("webdav_username", "用户名", ""),
                                 ("webdav_password", "密码", "*"),
                                 ("webdav_dir", "云端子目录 (可选)", ""),
                                 ("webdav_ua", "User-Agent (可选)", "")):
            row = tk.Frame(fr, bg=BG)
            row.pack(fill="x", pady=(5, 0))
            tk.Label(row, text=label, bg=BG, fg=DIM, width=16, anchor="w").pack(side="left")
            if key == "webdav_password":
                initv = X.get_webdav_password(s)
            else:
                initv = str(s.get(key, "") or "")
            v = tk.StringVar(value=initv)
            self.wd_vars[key] = v
            ent = ttk.Entry(row, textvariable=v, show=show)
            ent.pack(side="left", fill="x", expand=True)
            if key == "webdav_password":
                self._wd_pw_entry = ent
                self._wd_pw_shown = False
                def _toggle_pw():
                    self._wd_pw_shown = not getattr(self, "_wd_pw_shown", False)
                    try:
                        self._wd_pw_entry.configure(show="" if self._wd_pw_shown else "*")
                    except Exception:
                        pass
                uk.Btn(row, "显示", _toggle_pw, kind="ghost", height=24, pad=6,
                       parent_bg=BG).pack(side="left", padx=(6, 0))
        bar = tk.Frame(fr, bg=BG)
        bar.pack(fill="x", pady=(10, 0))
        uk.Btn(bar, "保存 WebDAV 设置", self._webdav_save, kind="secondary", height=32, pad=14).pack(side="left")
        uk.Btn(bar, "上传备份", self._webdav_upload, kind="primary", height=32, pad=14).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "从云端恢复", self._webdav_download, kind="secondary", height=32, pad=14).pack(side="left", padx=(8, 0))
        self.wd_info = tk.Label(fr, text="", bg=BG, fg=DIM, font=("Microsoft YaHei UI", 9), anchor="w")
        self.wd_info.pack(fill="x", pady=(8, 0))

    def _backup_now(self):
        try:
            path, n = X.export_backup()
            self.backup_lbl.configure(text=T("已备份 %d 个节点 -> %s") % (n, path))
            self.app._log("配置已备份: " + path, "ok")
        except Exception as e:
            messagebox.showerror("备份失败", str(e))

    def _backup_restore_file(self):
        path = filedialog.askopenfilename(title="选择备份文件", initialdir=X.BACKUP_DIR,
                                          filetypes=[("Cloudisle 备份", "*.json"), ("所有文件", "*.*")])
        if not path:
            return
        if not messagebox.askyesno("恢复备份", "恢复后当前设置和节点会被替换，继续？"):
            return
        self._restore_path(path)

    def _restore_path(self, path):
        def job():
            try:
                n = X.restore_backup(path)
                msg = T("恢复成功: %d 个节点") % n
            except Exception as e:
                msg = None
                err = str(e)
                self.app.root.after(0, lambda: messagebox.showerror("恢复失败", err))
                return
            self.app.root.after(0, lambda: self._after_restore(msg))
        threading.Thread(target=job, daemon=True).start()

    def _after_restore(self, msg):
        self.app.settings = F.load_settings()
        self.app.nodes = F.load_nodes()
        self.app.delays = {}
        self.app.speeds = {}
        self.app.current_idx = None
        self.app.refresh_tree()
        self.backup_lbl.configure(text=msg)
        self.app._log(msg, "ok")
        messagebox.showinfo(T("恢复完成"), msg + "\n" + T("请重启程序让全部设置生效。"))

    def _open_backup_dir(self):
        try:
            os.makedirs(X.BACKUP_DIR, exist_ok=True)
            os.startfile(X.BACKUP_DIR)
        except Exception:
            pass

    def _webdav_save(self):
        s = F.load_settings()
        for k, v in self.wd_vars.items():
            val = v.get().strip()
            if k == "webdav_password":
                # 空着表示沿用已有密码；不为空时用 Windows DPAPI 加密存储
                if val:
                    s[k] = X.protect_secret(val)
            else:
                s[k] = val
        F.save_settings(s)
        self.app.settings.update(s)
        self.wd_info.configure(text=T("WebDAV 设置已保存（密码已加密）"))

    def _wd_vals(self):
        pw = self.wd_vars["webdav_password"].get().strip()
        if not pw:
            try:
                pw = X.get_webdav_password(F.load_settings())
            except Exception:
                pw = ""
        return (self.wd_vars["webdav_url"].get().strip(),
                self.wd_vars["webdav_username"].get().strip(),
                pw,
                self.wd_vars["webdav_ua"].get().strip() or "Cloudisle",
                self.wd_vars["webdav_dir"].get().strip())

    def _webdav_upload(self):
        url, user, pw, ua, subdir = self._wd_vals()
        if not url:
            messagebox.showinfo("WebDAV", "先填写 WebDAV 地址")
            return
        self.wd_info.configure(text=T("上传中…"))
        def job():
            try:
                code, target = X.webdav_upload(url, user, pw, ua=ua, subdir=subdir)
                msg = T("WebDAV 上传成功 (HTTP %s): %s") % (code, target)
                self.app.root.after(0, lambda: self.wd_info.configure(text=msg))
            except Exception as e:
                err = str(e)
                self.app.root.after(0, lambda: self.wd_info.configure(text=T("上传失败: ") + err))
        threading.Thread(target=job, daemon=True).start()

    def _webdav_download(self):
        url, user, pw, ua, subdir = self._wd_vals()
        if not url:
            messagebox.showinfo("WebDAV", "先填写 WebDAV 地址")
            return
        if not messagebox.askyesno("云端恢复", "从云端下载并恢复备份？当前设置会被替换。"):
            return
        self.wd_info.configure(text=T("下载中…"))
        def job():
            try:
                n, total = X.webdav_download(url, user, pw, ua=ua, subdir=subdir)
                msg = T("云端恢复成功，节点 %d 个") % total
                self.app.root.after(0, lambda: self._after_restore(msg))
            except Exception as e:
                err = str(e)
                self.app.root.after(0, lambda: self.wd_info.configure(text=T("恢复失败: ") + err))
        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------ 局域网共享
    def _build_lan(self, fr):
        tk.Label(fr, text="局域网代理共享 / PAC", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        s = F.load_settings()
        self.var_lan = tk.BooleanVar(value=bool(s.get("lan_share", False)))
        uk.Check(fr, "开启局域网共享（代理监听 0.0.0.0，同网段设备可使用）",
                 self.var_lan, parent_bg=BG).pack(anchor="w", pady=(4, 0))
        row = tk.Frame(fr, bg=BG)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="PAC 服务端口", bg=BG, fg=FG).pack(side="left")
        self.var_pac_port = tk.StringVar(value=str(s.get("pac_port", 7891)))
        ttk.Entry(row, textvariable=self.var_pac_port, width=8).pack(side="left", padx=(8, 12))
        uk.Btn(row, "保存并应用", self._save_lan, kind="primary", height=32, pad=16).pack(side="left")
        uk.Btn(row, "复制 PAC 地址", self._copy_pac, kind="secondary", height=32, pad=14).pack(side="left", padx=(8, 0))
        self.lan_info = tk.Label(fr, text="", bg=BG, fg=DIM, justify="left", anchor="w",
                                 font=("Consolas", 9))
        self.lan_info.pack(fill="x", pady=(14, 0))
        self._update_lan_info()

    def _update_lan_info(self):
        ip = X.get_lan_ip()
        s = F.load_settings()
        port = int(s.get("mixed_port", 7890) or 7890)
        pacport = int(s.get("pac_port", 7891) or 7891)
        txt = (T("本机局域网 IP: ") + ip + "\n" + T("代理地址（其他设备设置 HTTP 代理）: ") + "%s:%d\n" % (ip, port) +
               T("PAC 地址: ") + "http://%s:%d/pac\n" % (ip, pacport) +
               T("当前状态: ") + (T("已开启") if s.get("lan_share") else T("未开启")) + "\n\n" +
               T("提示：其他设备需与电脑在同一局域网；Windows 防火墙可能需放行端口 %d/%d。") % (port, pacport) + "\n" +
               T("代理端口监听 0.0.0.0 需要重新连接后生效。"))
        self.lan_info.configure(text=txt)
        self._pac_url = "http://%s:%d/pac" % (ip, pacport)

    def _save_lan(self):
        try:
            pp = int(self.var_pac_port.get().strip())
            if not (1024 <= pp <= 65535):
                raise ValueError
        except Exception:
            messagebox.showwarning("局域网共享", "PAC 端口需要是 1024-65535 的数字")
            return
        s = F.load_settings()
        s["lan_share"] = bool(self.var_lan.get())
        s["pac_port"] = pp
        F.save_settings(s)
        self.app.settings.update(s)
        self.app._sync_pac_server()
        self._update_lan_info()
        self.app._log("局域网共享设置已保存，PAC 服务已同步", "ok")
        if self.app.connected:
            if messagebox.askyesno("局域网共享", "设置已保存，需要重连使代理监听 0.0.0.0。现在重连？"):
                self.app.on_smart()

    def _copy_pac(self):
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(getattr(self, "_pac_url", ""))
            self.app._set_status("PAC 地址已复制")
        except Exception:
            pass

    # ------------------------------------------------------------ 更新安全
    def _build_update(self, fr):
        tk.Label(fr, text="更新安全与回滚备份", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        try:
            from app import APP_VERSION as _cur_ver
        except Exception:
            _cur_ver = "1.6.0"
        tk.Label(fr, text="当前版本 v" + _cur_ver,
                 bg=BG, fg=FG, font=("Microsoft YaHei UI", 10)).pack(anchor="w")
        s = F.load_settings()
        self.var_verify = tk.BooleanVar(value=bool(s.get("verify_update", True)))
        uk.Check(fr, "下载安装包后校验 SHA256（Release 需提供 sha256.txt / SHA256SUMS）",
                 self.var_verify, parent_bg=BG).pack(anchor="w", pady=(12, 0))
        tk.Label(fr, text="校验不匹配会删除安装包并拒绝运行；每次安装更新前会自动备份配置到 data/backups/。",
                 bg=BG, fg=DIM, font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=(24, 0))
        bar = tk.Frame(fr, bg=BG)
        bar.pack(fill="x", pady=(14, 0))
        uk.Btn(bar, "保存更新安全设置", self._save_update_safe, kind="primary", height=30, pad=14).pack(side="left")
        uk.Btn(bar, "打开备份目录", self._open_backup_dir, kind="secondary", height=30, pad=12).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "检查内核更新", self._check_kernel_update, kind="secondary", height=30, pad=12).pack(side="left", padx=(8, 0))
        uk.Btn(bar, "更新内核", self._update_kernel, kind="secondary", height=30, pad=12).pack(side="left", padx=(8, 0))
        self.kernel_lbl = tk.Label(fr, text="sing-box 内核：当前已安装，可独立升级（旧内核会备份为 .bak）",
                                   bg=BG, fg=DIM, font=("Microsoft YaHei UI", 9), anchor="w")
        self.kernel_lbl.pack(fill="x", pady=(6, 0))
        tk.Label(fr, text="最近的备份：", bg=BG, fg=FG, anchor="w").pack(fill="x", pady=(12, 4))
        self.backup_list = tk.Listbox(fr, bg="#0b0d12", fg="#b8c2d6", relief="flat",
                                      font=("Consolas", 9), height=10)
        self.backup_list.pack(fill="both", expand=True)

    def _check_kernel_update(self):
        self.kernel_lbl.configure(text=T("正在检查 sing-box 最新版本…"))
        def job():
            try:
                info = X.kernel_latest_info()
                msg = T("sing-box 最新版本：%s (%s)") % (info.get("tag"), info.get("asset_name") or T("无 Windows 包"))
            except Exception as e:
                msg = T("检查内核更新失败：") + str(e)
            self.app.root.after(0, lambda: self.kernel_lbl.configure(text=msg))
        threading.Thread(target=job, daemon=True).start()

    def _update_kernel(self):
        if not messagebox.askyesno(T("更新内核"), T("将下载最新 sing-box Windows 内核并替换当前内核，旧内核备份为 .bak，继续？")):
            return
        if self.app.connected:
            messagebox.showinfo(T("更新内核"), T("请先断开连接再更新内核"))
            return
        self.kernel_lbl.configure(text=T("正在下载并更新 sing-box 内核…"))
        def job():
            try:
                def prog(m): self.app.root.after(0, lambda x=m: self.kernel_lbl.configure(text=str(x)))
                tag = X.update_core_binary(prog)
                self.app.root.after(0, lambda: self.kernel_lbl.configure(text=T("内核已更新到 ") + str(tag)))
                self.app.root.after(0, lambda: self.app._log("sing-box 内核已更新: " + str(tag), "ok"))
            except Exception as e:
                err = str(e)
                self.app.root.after(0, lambda: self.kernel_lbl.configure(text=T("内核更新失败：") + err))
                self.app.root.after(0, lambda: self.app._log("内核更新失败: " + err, "err"))
        threading.Thread(target=job, daemon=True).start()

    def _refresh_backups(self):
        try:
            self.backup_list.delete(0, "end")
            if os.path.isdir(X.BACKUP_DIR):
                files = sorted((f for f in os.listdir(X.BACKUP_DIR) if f.endswith(".json")), reverse=True)
                for f in files[:20]:
                    self.backup_list.insert("end", f)
        except Exception:
            pass

    def _save_update_safe(self):
        s = F.load_settings()
        s["verify_update"] = bool(self.var_verify.get())
        F.save_settings(s)
        self.app.settings.update(s)
        self.app._log("更新安全设置已保存：SHA256 校验 " + ("开启" if s["verify_update"] else "关闭"), "ok")
        messagebox.showinfo("更新安全", "设置已保存")


# ---------------------------------------------------------------- 迷你面板
class MiniPanel:
    def __init__(self, app):
        self.app = app
        self.win = None
        self.visible = False
        self._job = None

    def toggle(self):
        if self.win is None or not self.win.winfo_exists():
            self._create()
        if self.visible:
            self.hide()
        else:
            self.show()

    def _create(self):
        w = tk.Toplevel(self.app.root)
        self.win = w
        w.title(T("云屿迷你面板"))
        w.configure(bg=BG)
        pos = ""
        try:
            geom = str(F.load_settings().get("mini_geometry") or "")
            if "+" in geom:
                parts = geom.split("+")
                if len(parts) >= 3:
                    pos = "+%s+%s" % (parts[-2], parts[-1])
        except Exception:
            pos = ""
        if not pos:
            pos = "+%d+%d" % (max(0, self.app.root.winfo_screenwidth() - 460),
                              max(0, self.app.root.winfo_screenheight() - 520))
        try:
            w.geometry("400x360" + pos)
        except Exception:
            w.geometry("400x360+200+200")
        self.var_top = tk.BooleanVar(value=True)
        w.attributes("-topmost", bool(self.var_top.get()))
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.hide)
        try:
            from app import set_window_icon
            set_window_icon(w)
        except Exception:
            pass
        box = tk.Frame(w, bg=BG, padx=14, pady=10)
        box.pack(fill="both", expand=True)
        self.lbl_state = tk.Label(box, text="● 未连接", bg=BG, fg=DIM,
                                  font=("Microsoft YaHei UI", 11, "bold"), anchor="w")
        self.lbl_state.pack(fill="x")
        self.lbl_node = tk.Label(box, text="节点: -", bg=BG, fg=FG,
                                 font=("Microsoft YaHei UI", 9), anchor="w")
        self.lbl_node.pack(fill="x", pady=(4, 0))
        self.lbl_speed = tk.Label(box, text="↓ 0.00 MB/s  ↑ 0.00 MB/s", bg=BG, fg=ACCENT,
                                  font=("Consolas", 10), anchor="w")
        self.lbl_speed.pack(fill="x", pady=(2, 0))
        self.lbl_lat = tk.Label(box, text="延迟: —", bg=BG, fg=DIM,
                                font=("Microsoft YaHei UI", 9), anchor="w")
        self.lbl_lat.pack(fill="x", pady=(2, 0))
        self.curve = tk.Canvas(box, height=110, bg="#0b0d12", highlightthickness=0)
        self.curve.pack(fill="x", pady=(4, 4))
        self.lbl_traffic = tk.Label(box, text="今日: 0 MB", bg=BG, fg=DIM,
                                    font=("Microsoft YaHei UI", 9), anchor="w")
        self.lbl_traffic.pack(fill="x", pady=(0, 6))
        bar = tk.Frame(box, bg=BG)
        bar.pack(fill="x")
        uk.Btn(bar, "主窗口", self._show_main, kind="secondary", height=30, pad=8, parent_bg=BG).pack(side="left")
        uk.Btn(bar, "智能连接", self.app.on_smart, kind="primary", height=30, pad=8, parent_bg=BG).pack(side="left", padx=(5, 0))
        uk.Btn(bar, "断开", self.app.on_disconnect, kind="danger", height=30, pad=8, parent_bg=BG).pack(side="left", padx=(5, 0))
        self.chk_top = uk.Check(bar, "置顶", self.var_top, command=self._apply_topmost, parent_bg=BG)
        self.chk_top.pack(side="left", padx=(8, 0))
        bar2 = tk.Frame(box, bg=BG)
        bar2.pack(fill="x", pady=(8, 0))
        uk.Btn(bar2, "◀ 上一节点", lambda: self._step_node(-1), kind="secondary", height=30, pad=10, parent_bg=BG).pack(side="left")
        uk.Btn(bar2, "下一节点 ▶", lambda: self._step_node(1), kind="secondary", height=30, pad=10, parent_bg=BG).pack(side="left", padx=(6, 0))
        tk.Label(bar2, text="Ctrl+Shift+C/D/H/M/T/N", bg=BG, fg=DIM,
                 font=("Consolas", 8)).pack(side="right")
        for _d in (60, 250):
            w.after(_d, lambda: uk.dark_titlebar(w))
        _localize_static(w)
        self._update()

    def show(self):
        if self.win is None or not self.win.winfo_exists():
            self._create()
        self.win.deiconify()
        self.win.lift()
        self.win.attributes("-topmost", bool(self.var_top.get()))
        self.visible = True

    def _apply_topmost(self):
        try:
            if self.win is not None and self.win.winfo_exists():
                self.win.attributes("-topmost", bool(self.var_top.get()))
                self.win.lift()
        except Exception:
            pass

    def hide(self):
        try:
            if self.win is not None and self.win.winfo_exists():
                geom = self.win.geometry()
                s = F.load_settings(); s["mini_geometry"] = geom; F.save_settings(s)
                self.win.withdraw()
        except Exception:
            pass
        self.visible = False

    def _show_main(self):
        self.app._restore_from_tray()

    def _step_node(self, direction):
        nodes = getattr(self.app, "nodes", []) or []
        if not nodes:
            return
        n = len(nodes)
        cur = self.app.current_idx if isinstance(self.app.current_idx, int) else 0
        for k in range(1, n + 1):
            idx = (cur + direction * k) % n
            try:
                self.app._connect_idx(idx)
                return
            except Exception:
                continue

    def _draw_curve(self):
        try:
            cv = self.curve
            w = max(200, cv.winfo_width())
            h = max(100, cv.winfo_height())
            cv.delete("all")
            hist = list(getattr(self.app, "traffic_history", []) or [])
            if len(hist) < 2:
                cv.create_text(w / 2, h / 2, text=T("实时流量"), fill=DIM,
                               font=("Microsoft YaHei UI", 8))
                return
            from PIL import ImageTk
            img = _traffic_chart_image(hist, w, h)
            self._curve_img = ImageTk.PhotoImage(img)
            cv.create_image(0, 0, image=self._curve_img, anchor="nw")
        except Exception:
            pass

    def _update(self):
        if self.win is None or not self.win.winfo_exists():
            return
        try:
            if self.app.connected:
                self.lbl_state.configure(text="● " + T("已连接"), fg=OKC)
            elif getattr(self.app, "_conn_busy", False) or getattr(self.app, "_conn_text", "") in ("连接中…", "连接中..."):
                self.lbl_state.configure(text="● " + T("连接中") + "…", fg=WARNC)
            else:
                self.lbl_state.configure(text="● " + T("未连接"), fg=DIM)
            if self.app.current_idx is not None and 0 <= self.app.current_idx < len(self.app.nodes):
                n = self.app.nodes[self.app.current_idx]
                self.lbl_node.configure(text=T("节点: %s (%s)") % (n.get("_name", ""), n.get("type", "")))
            else:
                self.lbl_node.configure(text=T("节点: -"))
            tr = self.app.traffic or {}
            self.lbl_speed.configure(text="↓ %.2f MB/s  ↑ %.2f MB/s" % (
                (tr.get("down_speed") or 0) / 1048576.0,
                (tr.get("up_speed") or 0) / 1048576.0))
            d = self.app.delays.get(self.app.current_idx) if self.app.current_idx is not None else None
            if isinstance(d, (tuple, list)):
                d = d[0] if d else None
            self.lbl_lat.configure(text=T("延迟: %s") % (("%d ms" % d) if d else "—"))
            self.lbl_traffic.configure(text=T("今日: ↓ %.1f MB  ↑ %.1f MB") % (
                (tr.get("download") or 0) / 1048576.0,
                (tr.get("upload") or 0) / 1048576.0))
            self._draw_curve()
        except Exception:
            pass
        try:
            self._job = self.win.after(1000, self._update)
        except Exception:
            pass
