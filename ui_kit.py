# -*- coding: utf-8 -*-
"""轻量 UI 组件：圆角按钮、状态胶囊、卡片容器。

Tk 原生控件在 Windows 上是方角灰底，做不出质感。
这里用 Canvas 自绘，代价小、可控。
"""
import tkinter as tk
import i18n
from i18n import T
import tkinter.font as tkfont

try:
    from PIL import Image, ImageDraw, ImageTk
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False

# ---------------------------------------------------------------- 配色
BG = "#0b0e14"
CARD = "#12161f"
CARD2 = "#1a2029"
CARD3 = "#222a37"
BORDER = "#232b38"
ACCENT = "#4d9fff"
ACCENT_HI = "#6bb2ff"
ACCENT_LO = "#2f7fdc"
FG = "#e9edf5"
DIM = "#8a94a8"
SUBTLE = "#5c6577"
OKC = "#3ddc97"
BADC = "#f06a6a"
WARNC = "#f5b942"


_RR_CACHE = {}


def smooth_bg(w, h, r, fill=None, outline=None, lw=1, scale=4):
    """PIL 超采样圆角矩形，返回 PIL Image（带 alpha）"""
    key = (w, h, r, fill, outline, lw)
    if key in _RR_CACHE:
        return _RR_CACHE[key]
    if not _HAS_PIL:
        return None
    im = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    box = [0, 0, w * scale - 1, h * scale - 1]
    if fill:
        d.rounded_rectangle(box, r * scale, fill=fill,
                            outline=outline, width=(lw * scale if outline else 0))
    elif outline:
        d.rounded_rectangle(box, r * scale, outline=outline, width=lw * scale)
    im = im.resize((w, h), Image.LANCZOS)
    _RR_CACHE[key] = im
    return im


def round_rect(cv, x1, y1, x2, y2, r, **kw):
    """在 Canvas 上画圆角矩形（返回 item id）"""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1,
        x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2,
        x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return cv.create_polygon(pts, smooth=True, splinesteps=20, **kw)


KIND = {
    # kind: (底色, 文字色, 边框色, hover底色, 按下底色)
    "primary":   (ACCENT,      "#08111f", "",        ACCENT_HI,  ACCENT_LO),
    "secondary": (CARD2,       FG,        BORDER,    CARD3,      "#2b3543"),
    "danger":    ("#241a20",   "#f08a8a", "#3a2530", "#2e2029",  "#3a2530"),
    "ghost":     ("",          DIM,       "",        CARD2,      CARD3),
    "ok":        ("#0f2a22",   OKC,       "#1d4a3a", "#143a2f",  "#1d4a3a"),
    # GitHub 星标黄 —— 放主界面顶部当唯一的彩色按钮，一眼能看见
    "star":      ("#f5c542",   "#241a00", "",        "#ffd968",  "#d9a91c"),
}


class Btn(tk.Canvas):
    """圆角按钮。用法和 ttk.Button 接近：Btn(parent, "文字", command=fn)"""

    def __init__(self, master, text="", command=None, kind="ghost",
                 width=None, height=32, font=None, radius=8, pad=18,
                 bg=None, parent_bg=None):
        text = T(text)
        parent_bg = parent_bg or (master.cget("bg") if "bg" in master.keys() else BG)
        self._font = font or ("微软雅黑", 9)
        fnt = tkfont.Font(family=self._font[0], size=self._font[1],
                          weight=(self._font[2] if len(self._font) > 2 else "normal"))
        w = width or (fnt.measure(text) + pad * 2)
        super().__init__(master, width=w, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0, takefocus=0)
        self._bw, self._h, self._r = w, height, radius
        self._text = text
        self._cmd = command
        self._kind = kind
        self._state = "normal"
        self._hover = False
        self._font_obj = fnt
        self._parent_bg = parent_bg
        self._draw()
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    # -- 绘制
    def _colors(self):
        fill, fg, border, hover, press = KIND.get(self._kind, KIND["ghost"])
        if self._state == "disabled":
            return (CARD if fill else "", SUBTLE, BORDER if border else "", "", "")
        if self._hover:
            return (hover or fill, fg, border, hover, press)
        return (fill, fg, border, hover, press)

    def _draw(self):
        self.delete("all")
        fill, fg, border, _, _ = self._colors()
        bgimg = None
        if fill or self._hover:
            bgimg = smooth_bg(self._bw, self._h, self._r,
                              fill=fill or CARD2,
                              outline=(border or None),
                              lw=1 if border else 0)
        if bgimg is not None:
            try:
                self._bg_photo = ImageTk.PhotoImage(bgimg)
                self.create_image(0, 0, image=self._bg_photo, anchor="nw")
            except Exception:
                self._bg_photo = None
                if fill:
                    round_rect(self, 1, 1, self._bw - 1, self._h - 1, self._r,
                               fill=fill, outline=(border or fill),
                               width=1 if border else 0)
        self.create_text(self._bw / 2, self._h / 2 + 0.5, text=self._text,
                         fill=fg, font=self._font_obj)

    # -- 交互
    def _on_enter(self, _=None):
        if self._state == "disabled":
            return
        self._hover = True
        self.configure(cursor="hand2")
        self._draw()

    def _on_leave(self, _=None):
        self._hover = False
        self.configure(cursor="")
        self._draw()

    def _on_press(self, _=None):
        if self._state == "disabled":
            return
        self._hover = False
        fill, fg, border, hover, press = self._colors()
        self.delete("all")
        if press:
            bgimg = smooth_bg(self._bw, self._h, self._r, fill=press,
                              outline=(border or None), lw=1 if border else 0)
            if bgimg is not None:
                try:
                    self._bg_photo = ImageTk.PhotoImage(bgimg)
                    self.create_image(0, 0, image=self._bg_photo, anchor="nw")
                except Exception:
                    round_rect(self, 1, 1, self._bw - 1, self._h - 1, self._r,
                               fill=press, outline=(border or press),
                               width=1 if border else 0)
            else:
                round_rect(self, 1, 1, self._bw - 1, self._h - 1, self._r,
                           fill=press, outline=(border or press),
                           width=1 if border else 0)
        self.create_text(self._bw / 2, self._h / 2 + 1, text=self._text,
                         fill=fg, font=self._font_obj)

    def _on_release(self, _=None):
        if self._state == "disabled":
            return
        self._hover = True
        self._draw()
        if self._cmd:
            try:
                self._cmd()
            except Exception:
                pass

    # -- 对外
    def set_text(self, text, width=None):
        self._text = text
        if width:
            self._bw = width
            self.configure(width=width)
        else:
            need = self._font_obj.measure(text) + 36
            if need > self._bw:
                self._bw = need
                self.configure(width=need)
        self._draw()

    def set_state(self, state):
        self._state = "normal" if state not in ("disabled", "normal") else state
        self._draw()

    def config_state(self, state):
        self.set_state(state)

    # 兼容 ttk.Button 的写法：btn.configure(text=..., state=...)
    def configure(self, cnf=None, **kw):
        text = kw.pop("text", None)
        state = kw.pop("state", None)
        try:
            if cnf:
                super().configure(cnf, **kw)
            elif kw:
                super().configure(**kw)
        except Exception:
            pass
        if text is not None:
            self.set_text(text)
        if state is not None:
            self.set_state(state)

    config = configure


class Pill(tk.Canvas):
    """状态胶囊：圆点 + 文字，背景淡色圆角"""

    def __init__(self, master, text="未连接", color=DIM, width=None, height=26,
                 parent_bg=None):
        text = T(text)
        parent_bg = parent_bg or (master.cget("bg") if "bg" in master.keys() else BG)
        fnt = tkfont.Font(family="微软雅黑", size=9)
        w = width or (fnt.measure(text) + 42)
        super().__init__(master, width=w, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0)
        self._h = height
        self._fnt = fnt
        self._parent_bg = parent_bg
        self.set(text, color)

    def set(self, text, color):
        self.delete("all")
        fnt = self._fnt
        w = fnt.measure(text) + 42
        self.configure(width=w)
        # 淡色底
        _bg = smooth_bg(w, self._h, (self._h - 2) // 2, fill=_tint(color, 0.14))
        if _bg is not None:
            try:
                self._bg_photo = ImageTk.PhotoImage(_bg)
                self.create_image(0, 0, image=self._bg_photo, anchor="nw")
            except Exception:
                round_rect(self, 1, 1, w - 1, self._h - 1, (self._h - 2) // 2,
                           fill=_tint(color, 0.14), outline="")
        else:
            round_rect(self, 1, 1, w - 1, self._h - 1, (self._h - 2) // 2,
                       fill=_tint(color, 0.14), outline="")
        self.create_oval(12, self._h / 2 - 3, 18, self._h / 2 + 3,
                         fill=color, outline="")
        self.create_text(24, self._h / 2, text=text, anchor="w",
                         fill=color, font=fnt)


def _tint(hex_color, ratio):
    """把颜色按比例混到底色上，得到很淡的同色系"""
    hex_color = hex_color.lstrip("#")
    base = BG.lstrip("#")
    out = []
    for i in (0, 2, 4):
        a = int(hex_color[i:i + 2], 16)
        b = int(base[i:i + 2], 16)
        out.append(int(b + (a - b) * ratio))
    return "#%02x%02x%02x" % tuple(out)


class Card(tk.Frame):
    """带 1px 边框的卡片容器"""

    def __init__(self, master, parent_bg=None, bg=None, border=BORDER, **kw):
        pb = parent_bg or (master.cget("bg") if "bg" in master.keys() else BG)
        super().__init__(master, bg=border, padx=1, pady=1, **kw)
        self.body = tk.Frame(self, bg=bg or CARD, **kw)
        self.body.pack(fill="both", expand=True)


# ---------------------------------------------------------------- 深色对话框
class DarkDialog(tk.Toplevel):
    """无系统边框的深色模态对话框，替代 messagebox"""

    KINDS = {
        "info":  ("#4d9fff", "i"),
        "warn":  ("#f5b942", "!"),
        "error": ("#f06a6a", "×"),
        "ask":   ("#4d9fff", "?"),
    }

    def __init__(self, parent, title, body, kind="info",
                 buttons=(("确定", True),), width=520):
        super().__init__(parent, bg=BORDER)
        self.overrideredirect(True)
        self.configure(bg=BORDER)
        self.result = None
        self._drag = None

        outer = tk.Frame(self, bg=BORDER)
        outer.pack(fill="both", expand=True)
        inner = tk.Frame(outer, bg=CARD)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # 标题栏
        bar = tk.Frame(inner, bg=CARD, height=42)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text=title, bg=CARD, fg=FG, font=("微软雅黑", 10, "bold"),
                 anchor="w").pack(side="left", padx=(16, 0))
        close = tk.Label(bar, text="✕", bg=CARD, fg=SUBTLE, font=("微软雅黑", 11),
                         cursor="hand2", padx=14)
        close.pack(side="right", fill="y")
        close.bind("<Button-1>", lambda e: self._done(None))
        close.bind("<Enter>", lambda e: close.configure(fg=BADC))
        close.bind("<Leave>", lambda e: close.configure(fg=SUBTLE))
        for w in (bar, inner):
            w.bind("<Button-1>", self._start_drag)
            w.bind("<B1-Motion>", self._move_drag)

        tk.Frame(inner, bg=BORDER, height=1).pack(fill="x")

        # 正文
        body_wrap = tk.Frame(inner, bg=CARD)
        body_wrap.pack(fill="both", expand=True, padx=20, pady=(18, 6))
        color, glyph = self.KINDS.get(kind, self.KINDS["info"])
        badge = tk.Canvas(body_wrap, width=26, height=26, bg=CARD,
                          highlightthickness=0, bd=0)
        badge.create_oval(1, 1, 25, 25, fill=_tint(color, 0.18), outline="")
        badge.create_text(13, 13, text=glyph, fill=color,
                          font=("微软雅黑", 10, "bold"))
        badge.pack(side="left", anchor="n", padx=(0, 14))
        tk.Label(body_wrap, text=body, bg=CARD, fg="#c6cfe0", justify="left",
                 anchor="w", font=("微软雅黑", 9), wraplength=width - 130
                 ).pack(side="left", fill="both", expand=True)

        # 按钮
        foot = tk.Frame(inner, bg=CARD)
        foot.pack(fill="x", padx=20, pady=(10, 18))
        for i, (label, val) in enumerate(reversed(buttons)):
            kind_btn = "primary" if i == 0 else "secondary"
            b = Btn(foot, label, lambda v=val: self._done(v), kind=kind_btn,
                    height=32, pad=20, parent_bg=CARD)
            b.pack(side="right", padx=(8 if i else 0, 0))

        self.bind("<Escape>", lambda e: self._done(None))
        self.bind("<Return>", lambda e: self._done(buttons[-1][1]))

        self.update_idletasks()
        w = width
        h = self.winfo_reqheight()
        try:
            px, py = parent.winfo_rootx(), parent.winfo_rooty()
            pw, ph = parent.winfo_width(), parent.winfo_height()
            x = px + (pw - w) // 2
            y = py + (ph - h) // 2
        except Exception:
            x = y = 200
        self.geometry("%dx%d+%d+%d" % (w, h, max(0, x), max(0, y)))
        try:
            self.transient(parent)
            self.grab_set()
            # 从后台线程/延时检测弹出的模态框如果不置顶，会被别的窗口盖住，
            # 主界面又被 grab_set 锁住，看起来就是“整软件卡死”。
            self.lift()
            self.attributes("-topmost", True)
            self.focus_force()
            self.after(60, self.focus_force)
            self.after(450, self._drop_topmost)
        except Exception:
            pass

    def _drop_topmost(self):
        try:
            self.attributes("-topmost", False)
            self.lift()
        except Exception:
            pass

    def _start_drag(self, e):
        self._drag = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())

    def _move_drag(self, e):
        if self._drag:
            self.geometry("+%d+%d" % (e.x_root - self._drag[0], e.y_root - self._drag[1]))

    def _done(self, value):
        self.result = value
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    @classmethod
    def run(cls, parent, title, body, kind="info", buttons=(("确定", True),), width=520):
        dlg = cls(parent, title, body, kind, buttons, width)
        try:
            parent.wait_window(dlg)
        except Exception:
            pass
        return dlg.result


class _MsgBox:
    """假 messagebox，签名和 tkinter.messagebox 一致，内部走深色对话框"""
    root = None

    def _r(self):
        return self.root

    def showinfo(self, title, message, **kw):
        DarkDialog.run(self._r(), T(title or "提示"), T(message), "info")
        return "ok"

    def showwarning(self, title, message, **kw):
        DarkDialog.run(self._r(), T(title or "提示"), T(message), "warn")
        return "ok"

    def showerror(self, title, message, **kw):
        DarkDialog.run(self._r(), T(title or "错误"), T(message), "error")
        return "ok"

    def askyesno(self, title, message, **kw):
        r = DarkDialog.run(self._r(), T(title or "确认"), T(message), "ask",
                           ((T("取消"), False), (T("确定"), True)))
        return bool(r)

    def askokcancel(self, title, message, **kw):
        r = DarkDialog.run(self._r(), T(title or "确认"), T(message), "ask",
                           ((T("取消"), False), (T("确定"), True)))
        return bool(r)

    def askquestion(self, title, message, **kw):
        r = DarkDialog.run(self._r(), T(title or "确认"), T(message), "ask",
                           ((T("否"), False), (T("是"), True)))
        return "yes" if r else "no"


MB = _MsgBox()


# ---------------------------------------------------------------- 预渲染图标
_ICON_IMGS = {}


def _pil_box(kind, on, size=17, scale=4):
    """4 倍超采样画勾选框/单选框，缩下来边缘是抗锯齿的"""
    key = (kind, on, size)
    if key in _ICON_IMGS:
        return _ICON_IMGS[key]
    S = size * scale
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if kind == "check":
        r = int(S * 0.26)
        if on:
            d.rounded_rectangle([0, 0, S - 1, S - 1], r, fill=(77, 159, 255, 255))
            lw = max(2, int(S * 0.145))
            d.line([(S * 0.25, S * 0.51), (S * 0.43, S * 0.70), (S * 0.755, S * 0.315)],
                   fill=(9, 20, 36, 255), width=lw, joint="curve")
        else:
            d.rounded_rectangle([1, 1, S - 2, S - 2], r,
                                outline=(62, 73, 92, 255), width=max(2, int(S * 0.075)))
    else:  # radio
        w = max(2, int(S * 0.085))
        if on:
            d.ellipse([w // 2, w // 2, S - 1 - w // 2, S - 1 - w // 2],
                      outline=(77, 159, 255, 255), width=w)
            pad = int(S * 0.315)
            d.ellipse([pad, pad, S - 1 - pad, S - 1 - pad], fill=(77, 159, 255, 255))
        else:
            d.ellipse([w // 2, w // 2, S - 1 - w // 2, S - 1 - w // 2],
                      outline=(62, 73, 92, 255), width=w)
    im = im.resize((size, size), Image.LANCZOS)
    _ICON_IMGS[key] = im
    return im


# ---------------------------------------------------------------- 自绘勾选控件
class Check(tk.Frame):
    """深色复选框：方框 + 勾，点整行都能切换"""

    def __init__(self, master, text, variable, command=None, parent_bg=CARD,
                 width=None):
        text = T(text)
        super().__init__(master, bg=parent_bg)
        self.v = variable
        self._cmd = command
        self._bg = parent_bg
        self.cv = tk.Canvas(self, width=17, height=17, bg=parent_bg,
                            highlightthickness=0, bd=0)
        self.cv.pack(side="left", pady=1)
        self.lbl = tk.Label(self, text=text, bg=parent_bg, fg="#c6cfe0",
                            font=("微软雅黑", 9), anchor="w")
        self.lbl.pack(side="left", padx=(9, 0))
        for w in (self.cv, self.lbl, self):
            w.bind("<Button-1>", self._toggle)
            w.configure(cursor="hand2")
        self._paint()

    def _paint(self):
        self.cv.delete("all")
        on = bool(self.v.get())
        if not _HAS_PIL:
            if on:
                round_rect(self.cv, 1, 1, 16, 16, 4, fill=ACCENT, outline=ACCENT)
                self.cv.create_line(4.5, 8.5, 7.5, 11.5, 12.5, 5.5,
                                    fill="#08111f", width=2, capstyle="round")
            else:
                round_rect(self.cv, 1, 1, 16, 16, 4, fill="", outline="#3b4658", width=1)
            return
        try:
            self._img = ImageTk.PhotoImage(_pil_box("check", on))
            self.cv.create_image(0, 0, image=self._img, anchor="nw")
        except Exception:
            pass

    def _toggle(self, _=None):
        self.v.set(not self.v.get())
        self._paint()
        if self._cmd:
            try:
                self._cmd()
            except Exception:
                pass


class Radio(tk.Frame):
    """深色单选：圆环 + 内点"""

    def __init__(self, master, text, variable, value, command=None, parent_bg=CARD):
        text = T(text)
        super().__init__(master, bg=parent_bg)
        self.v = variable
        self.value = value
        self._cmd = command
        self._bg = parent_bg
        self.cv = tk.Canvas(self, width=17, height=17, bg=parent_bg,
                            highlightthickness=0, bd=0)
        self.cv.pack(side="left", pady=1)
        self.lbl = tk.Label(self, text=text, bg=parent_bg, fg="#c6cfe0",
                            font=("微软雅黑", 9), anchor="w")
        self.lbl.pack(side="left", padx=(9, 0))
        for w in (self.cv, self.lbl, self):
            w.bind("<Button-1>", self._pick)
            w.configure(cursor="hand2")
        self._paint()
        self.v.trace_add("write", lambda *a: self._paint())

    def _paint(self):
        self.cv.delete("all")
        on = str(self.v.get()) == str(self.value)
        if not _HAS_PIL:
            if on:
                self.cv.create_oval(1, 1, 16, 16, outline=ACCENT, width=2)
                self.cv.create_oval(5, 5, 12, 12, fill=ACCENT, outline="")
            else:
                self.cv.create_oval(1, 1, 16, 16, outline="#3b4658", width=1)
            return
        try:
            self._img = ImageTk.PhotoImage(_pil_box("radio", on))
            self.cv.create_image(0, 0, image=self._img, anchor="nw")
        except Exception:
            pass

    def _pick(self, _=None):
        self.v.set(self.value)
        self._paint()
        if self._cmd:
            try:
                self._cmd()
            except Exception:
                pass


def dark_titlebar(win):
    """把 Windows 系统标题栏切成深色（Win10 1809+）"""
    try:
        import ctypes
        from ctypes import wintypes
        win.update_idletasks()
        u = ctypes.windll.user32
        u.GetAncestor.restype = wintypes.HWND
        u.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
        u.GetParent.restype = wintypes.HWND
        u.GetParent.argtypes = [wintypes.HWND]

        base = wintypes.HWND(win.winfo_id())
        # 只改真正的顶层窗口（GA_ROOT）。把暗色属性/主题也套到 Tk 内层子窗，
        # 会让标题栏背景和文字背景不同步重绘——白底上出现一条黑底文字框。
        t_root = u.GetAncestor(base, 2)
        targets = [t_root or base]

        v = ctypes.c_int(1)
        ok = False
        dbg = []
        for t in targets:
            for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE（新 / 旧编号）
                try:
                    r = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        t, attr, ctypes.byref(v), ctypes.sizeof(v))
                    dbg.append("t=%s a=%s r=%s" % (t, attr, r))
                    if r == 0:
                        ok = True
                except Exception as e:
                    dbg.append("ERR %s" % e)
        if not ok:  # 只在失败时留痕，正常不写日志
            try:
                import os, time as _t
                _d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
                os.makedirs(_d, exist_ok=True)
                with open(os.path.join(_d, "titlebar.log"), "a", encoding="utf-8") as f:
                    f.write("%s fail %s\n" % (_t.strftime("%H:%M:%S"), " | ".join(dbg)))
            except Exception:
                pass
        return ok
    except Exception:
        return False
