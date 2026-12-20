# -*- coding: utf-8 -*-
"""轻量 UI 组件：圆角按钮、状态胶囊、卡片容器。

Tk 原生控件在 Windows 上是方角灰底，做不出质感。
这里用 Canvas 自绘，代价小、可控。
"""
import tkinter as tk
import i18n
from i18n import T
import tkinter.font as tkfont
import time
import ctypes
from ctypes import wintypes

try:
    from PIL import Image, ImageDraw, ImageTk
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False



def center_window(win, parent, width=None, height=None):
    """把 Toplevel 居中到主窗口上方，避免每次都从桌面左上角弹出。"""
    try:
        win.update_idletasks()
        parent.update_idletasks()
        if width is None:
            width = win.winfo_reqwidth()
        if height is None:
            height = win.winfo_reqheight()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        if pw <= 1 or ph <= 1:
            sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
            x = max(0, (sw - width) // 2)
            y = max(0, (sh - height) // 2)
        else:
            x = parent.winfo_rootx() + max(0, (pw - width) // 2)
            y = parent.winfo_rooty() + max(0, (ph - height) // 3)
        win.geometry("%dx%d+%d+%d" % (width, height, max(0, x), max(0, y)))
    except Exception:
        pass


def _outer_rect(widget):
    """主窗口的外框矩形（含标题栏），用于判断点击是否在桌面/其他程序上"""
    try:
        u = ctypes.windll.user32
        hwnd = u.GetAncestor(widget.winfo_id(), 2) or widget.winfo_id()
        rc = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(rc))
        return rc.left, rc.top, rc.right, rc.bottom
    except Exception:
        return (widget.winfo_rootx(), widget.winfo_rooty(),
                widget.winfo_rootx() + widget.winfo_width(),
                widget.winfo_rooty() + widget.winfo_height())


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


class InputDialog(tk.Toplevel):
    """无边框深色输入框，支持跟主窗口移动、最小化消失、失焦关闭。"""
    def __init__(self, parent, title, prompt, initialvalue="",
                 numeric=False, minvalue=None, maxvalue=None, width=430):
        super().__init__(parent, bg=BORDER)
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg=BORDER)
        self.result = None
        self._parent = parent
        self._numeric = numeric
        self._min = minvalue
        self._max = maxvalue
        self._closed = False
        self._drag = None
        self._cfg_bind = None
        self._unmap_bind = None
        self._born = time.time()

        wrap = tk.Frame(self, bg=BORDER)
        wrap.pack(fill="both", expand=True)
        inner = tk.Frame(wrap, bg=CARD)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        bar = tk.Frame(inner, bg=CARD, height=40)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text=title, bg=CARD, fg=FG,
                 font=("Microsoft YaHei UI", 10, "bold"), anchor="w").pack(side="left", padx=(14, 0))
        close = tk.Label(bar, text="✕", bg=CARD, fg="#7f8ca3",
                         font=("Microsoft YaHei UI", 10), cursor="hand2", padx=12)
        close.pack(side="right", fill="y")
        close.bind("<Button-1>", lambda e: self._cancel())
        close.bind("<Enter>", lambda e: close.configure(fg=BADC))
        close.bind("<Leave>", lambda e: close.configure(fg="#7f8ca3"))
        bar.bind("<Button-1>", self._start_drag)
        bar.bind("<B1-Motion>", self._move_drag)
        tk.Frame(inner, bg=BORDER, height=1).pack(fill="x")

        body = tk.Frame(inner, bg=CARD)
        body.pack(fill="both", expand=True, padx=18, pady=(14, 8))
        tk.Label(body, text=prompt, bg=CARD, fg="#c8d2e4", justify="left", anchor="w",
                 font=("Microsoft YaHei UI", 9), wraplength=width - 44).pack(fill="x")
        ebox = tk.Frame(body, bg="#2a3548", padx=1, pady=1)
        ebox.pack(fill="x", pady=(10, 0))
        self.entry = tk.Entry(ebox, bg="#151b26", fg=FG, insertbackground=FG,
                              relief="flat", bd=0, font=("Microsoft YaHei UI", 10),
                              selectbackground="#2b4f7a", selectforeground="#ffffff")
        self.entry.pack(fill="x", ipady=6, padx=1)
        self.entry.insert(0, str(initialvalue))
        self.entry.select_range(0, "end")
        self.err = tk.Label(body, text="", bg=CARD, fg=BADC,
                            font=("Microsoft YaHei UI", 8), anchor="w")
        self.err.pack(fill="x", pady=(5, 0))

        foot = tk.Frame(inner, bg=CARD)
        foot.pack(fill="x", padx=18, pady=(2, 14))
        Btn(foot, T("确定"), self._ok, kind="primary", height=32, pad=22,
            parent_bg=CARD).pack(side="right")
        Btn(foot, T("取消"), self._cancel, kind="secondary", height=32, pad=18,
            parent_bg=CARD).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())
        self.bind("<FocusOut>", self._on_focus_out)
        self.update_idletasks()
        self._dw = width
        self._dh = self.winfo_reqheight()
        self._place()

        self.deiconify()
        self.lift()
        try:
            self.attributes("-topmost", True)
            self.after(250, self._drop_topmost)
        except Exception:
            pass
        self.after(50, self._focus_entry)
        self.after(350, self._poll_focus)
        try:
            self._cfg_bind = parent.bind("<Configure>", self._on_parent_cfg, add="+")
            self._unmap_bind = parent.bind("<Unmap>", self._on_parent_unmap, add="+")
        except Exception:
            pass

    def _place(self):
        try:
            self.update_idletasks()
            pw, ph = self._parent.winfo_width(), self._parent.winfo_height()
            px, py = self._parent.winfo_rootx(), self._parent.winfo_rooty()
            x = px + max(0, (pw - self._dw) // 2)
            y = py + max(0, (ph - self._dh) // 3)
            self.geometry("%dx%d+%d+%d" % (self._dw, self._dh, max(0, x), max(0, y)))
        except Exception:
            pass

    def _drop_topmost(self):
        try:
            if self.winfo_exists():
                self.attributes("-topmost", False)
                self.lift()
        except Exception:
            pass

    def _focus_entry(self):
        try:
            if self.winfo_exists():
                self.entry.focus_force()
                self.entry.select_range(0, "end")
                self.entry.icursor("end")
        except Exception:
            pass

    def _start_drag(self, e):
        self._drag = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())

    def _move_drag(self, e):
        if self._drag:
            try:
                self.geometry("+%d+%d" % (e.x_root - self._drag[0], e.y_root - self._drag[1]))
            except Exception:
                pass

    def _on_parent_cfg(self, e=None):
        if e is not None and e.widget is not self._parent:
            return
        if not self._closed:
            self._place()

    def _on_parent_unmap(self, e=None):
        if e is not None and e.widget is not self._parent:
            return
        self._cancel()

    def _is_descendant(self, w):
        while w is not None:
            if w is self:
                return True
            w = getattr(w, "master", None)
        return False

    def _on_focus_out(self, e=None):
        self.after(80, self._check_focus)

    def _poll_focus(self):
        if self._closed or not self.winfo_exists():
            return
        if time.time() - self._born > 0.45:
            self._check_focus()
            if self._closed:
                return
        self.after(150, self._poll_focus)

    def _check_focus(self):
        if self._closed or not self.winfo_exists():
            return
        try:
            fw = self.focus_get()
        except Exception:
            fw = None
        if fw is None:
            if time.time() - self._born > 0.45:
                self._cancel()
            return
        if not self._is_descendant(fw):
            self._cancel()

    def _ok(self):
        raw = self.entry.get().strip()
        if self._numeric:
            try:
                val = float(raw)
            except Exception:
                self.err.configure(text=T("请输入有效数字"))
                return
            if (self._min is not None and val < self._min) or (self._max is not None and val > self._max):
                self.err.configure(text=T("请输入 0.1 到 5 之间的数字"))
                return
            self.result = val
        else:
            self.result = raw
        self._close()

    def _cancel(self):
        self.result = None
        self._close()

    def _close(self):
        if self._closed:
            return
        self._closed = True
        try:
            if self._cfg_bind:
                self._parent.unbind("<Configure>", self._cfg_bind)
            if self._unmap_bind:
                self._parent.unbind("<Unmap>", self._unmap_bind)
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


def ask_input(parent, title, prompt, initialvalue="", numeric=False,
              minvalue=None, maxvalue=None):
    dlg = InputDialog(parent, title, prompt, initialvalue, numeric, minvalue, maxvalue)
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
                           ((T("否"), False), (T("是"), True)))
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


class Dropdown(tk.Frame):
    """现代深色下拉框：自绘圆角按钮 + 圆角浮层，替代原生 Combobox 的白底菜单"""

    def __init__(self, master, values, variable, on_select=None, parent_bg=BG,
                 width=None, height=30, font=None):
        super().__init__(master, bg=parent_bg)
        self.values = list(values)
        self.variable = variable
        self.on_select = on_select
        self._parent_bg = parent_bg
        self._font = font or ("Microsoft YaHei UI", 9)
        self._f = tkfont.Font(family=self._font[0], size=self._font[1])
        base_w = max([self._f.measure(v) for v in self.values + [variable.get()]] or [60])
        self._width = width or max(118, base_w + 62)
        self._height = height
        self._btn = Btn(self, "", self.toggle, kind="secondary", width=self._width,
                        height=height, pad=10, parent_bg=parent_bg)
        self._btn.pack()
        self._refresh_btn()
        self._top = None
        self._cfg_bind = None
        self._last_focus_out = 0.0
        self._monitor_after = None
        try:
            self._toplevel = self.winfo_toplevel()
            self._toplevel.bind("<Button-1>", self._root_click, add="+")
            self._toplevel.bind("<Unmap>", self._on_parent_unmap, add="+")
        except Exception:
            self._toplevel = None

    def _refresh_btn(self):
        self._btn.set_text(self.variable.get() + "  ▾", width=self._width)

    def toggle(self):
        # 若刚才因为菜单失焦被关掉（点击同一个按钮时），这一次点击应是收起而不是重新打开
        if time.time() - getattr(self, "_last_focus_out", 0) < 0.32:
            self._last_focus_out = 0
            return
        if self._top is not None and self._top.winfo_exists():
            self.close()
        else:
            self.open()

    def _place_popup(self):
        """把下拉浮层贴在按钮下方（主窗口移动/缩放时也重新算坐标）"""
        if self._top is None:
            return
        try:
            if not self._top.winfo_exists():
                return
            self._btn.update_idletasks()
            w, h = self._dw, self._h
            x = self._btn.winfo_rootx()
            y = self._btn.winfo_rooty() + self._btn.winfo_height() + 4
            sw = self._top.winfo_screenwidth()
            sh = self._top.winfo_screenheight()
            if x + w > sw - 8:
                x = sw - w - 8
            if y + h > sh - 8:
                y = self.winfo_rooty() - h - 4
            self._top.geometry("%dx%d+%d+%d" % (w, h, x, y))
        except Exception:
            pass

    def _on_parent_configure(self, _e=None):
        if self._top is None:
            return
        try:
            if self._toplevel is not None and (self._toplevel.state() == "iconic" or not self._toplevel.winfo_viewable()):
                self.close()
                return
        except Exception:
            pass
        self._place_popup()

    def _on_parent_unmap(self, _e=None):
        self.close()

    def close(self):
        if self._monitor_after is not None and self._toplevel is not None:
            try:
                self._toplevel.after_cancel(self._monitor_after)
            except Exception:
                pass
            self._monitor_after = None
        if self._cfg_bind is not None and self._toplevel is not None:
            try:
                self._toplevel.unbind("<Configure>", self._cfg_bind)
            except Exception:
                pass
            self._cfg_bind = None
        try:
            if self._top is not None and self._top.winfo_exists():
                self._top.destroy()
        except Exception:
            pass
        self._top = None

    def open(self):
        self.close()
        w = max(self._width, max([self._f.measure(v) for v in self.values] or [60]) + 78, 150)
        ih = 34
        pad = 6
        h = len(self.values) * ih + pad * 2
        top = tk.Toplevel(self.winfo_toplevel())
        self._top = top
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        try:
            top.wm_attributes("-transparentcolor", "#010203")
            cv_bg = "#010203"
        except Exception:
            cv_bg = BG
        cv = tk.Canvas(top, width=w, height=h, bg=cv_bg, highlightthickness=0, bd=0, cursor="hand2")
        cv.pack()
        self._cv = cv
        self._dw = w
        self._h = h
        self._pad = pad
        self._ih = ih
        self._hover = -1
        self._draw()
        # 用按钮自身的屏幕坐标定位；Frame 有时还没完成尺寸计算会返回 (0,0)
        self._place_popup()
        cv.bind("<Motion>", self._on_motion)
        cv.bind("<Leave>", lambda e: self._on_motion(None))
        cv.bind("<Button-1>", self._on_click)
        top.bind("<Escape>", lambda e: self.close())
        if self._close_on_focus:
            top.bind("<FocusOut>", self._on_focus_out)
        try:
            top.after(10, top.focus_force)
        except Exception:
            pass
        if self._toplevel is not None:
            self._cfg_bind = self._toplevel.bind("<Configure>", self._on_parent_configure, add="+")
            self._monitor_after = self._toplevel.after(30, self._watch_outside)

    def _watch_outside(self):
        self._monitor_after = None
        if self._top is None or not self._top.winfo_exists():
            return
        try:
            u = ctypes.windll.user32
            if u.GetAsyncKeyState(0x01) & 0x8000:
                px, py = self.winfo_pointerxy()
                tw, th = self._top.winfo_width(), self._top.winfo_height()
                tx, ty = self._top.winfo_rootx(), self._top.winfo_rooty()
                in_popup = tx <= px < tx + tw and ty <= py < ty + th
                ml, mt, mr, mb = _outer_rect(self._toplevel)
                in_main = ml <= px <= mr and mt <= py <= mb
                if not in_popup and not in_main:
                    self._last_focus_out = time.time()
                    self.close()
                    return
            if self._top is not None and self._top.winfo_exists():
                self._monitor_after = self._toplevel.after(30, self._watch_outside)
        except Exception:
            pass

    def _on_focus_out(self, _e=None):
        self._last_focus_out = time.time()
        self.close()

    def _root_click(self, e):
        if self._top is None:
            return
        if e.widget is self._btn:
            return
        self.close()

    def _draw(self):
        cv = self._cv
        w, h, pad, ih = self._dw, self._h, self._pad, self._ih
        cv.delete("all")
        bg = smooth_bg(w, h, 12, fill="#151b26", outline="#2f3b4d", lw=1)
        if bg is not None:
            self._bg_img = ImageTk.PhotoImage(bg)
            cv.create_image(0, 0, image=self._bg_img, anchor="nw")
        else:
            round_rect(cv, 1, 1, w - 1, h - 1, 12, fill="#151b26", outline="#2f3b4d", width=1)
        for i, label in enumerate(self.values):
            y0 = pad + i * ih
            selected = (label == self.variable.get())
            if selected or i == self._hover:
                fill = "#1d2f47" if selected else "#223246"
                row = smooth_bg(w - 12, ih - 4, 7, fill=fill)
                if row is not None:
                    img = ImageTk.PhotoImage(row)
                    cv.create_image(6, y0 + 2, image=img, anchor="nw")
                    # keep reference
                    if not hasattr(self, "_row_imgs"):
                        self._row_imgs = []
                    self._row_imgs.append(img)
                else:
                    round_rect(cv, 6, y0 + 2, w - 6, y0 + ih - 2, 7, fill=fill, outline="")
            cv.create_text(14, y0 + ih / 2, text=label, anchor="w",
                           fill=(ACCENT_HI if selected else FG), font=self._f)
            if selected:
                cv.create_text(w - 16, y0 + ih / 2, text="✓", anchor="e",
                               fill=ACCENT_HI, font=("Segoe UI Symbol", 10, "bold"))

    def _on_motion(self, e):
        if e is None or e.y < self._pad:
            idx = -1
        else:
            idx = int((e.y - self._pad) // self._ih)
        if idx < 0 or idx >= len(self.values):
            idx = -1
        if idx != self._hover:
            self._hover = idx
            self._row_imgs = []
            self._draw()

    def _on_click(self, e):
        idx = int((e.y - self._pad) // self._ih)
        if 0 <= idx < len(self.values):
            label = self.values[idx]
            self.variable.set(label)
            self._refresh_btn()
            self.close()
            if self.on_select:
                try:
                    self.on_select(label)
                except Exception:
                    pass


class ContextMenu:
    """深色右键菜单（和 Dropdown 同款圆角浮层，替代原生 tk.Menu 的白色菜单）"""

    def __init__(self, root, items, close_on_focus=True):
        self.root = root
        self.items = list(items)   # [(label, callback), None, ...]
        self._close_on_focus = close_on_focus
        self._top = None
        self._cv = None
        self._bind = None
        self._unmap_bind = None
        self._cfg_bind = None
        self._anchor = None
        self._last_dismiss = 0.0
        self._monitor_after = None
        self._w = 200
        self._ih = 34
        self._sep = 9
        self._rows = []
        self._hover = -1
        self._font = tkfont.Font(family="Microsoft YaHei UI", size=9)
        self._row_bg = None

    def popup(self, x, y):
        self.close()
        # 计算尺寸
        w = 190
        for it in self.items:
            if it:
                lbl = it[0]
                pad = 55
                if lbl.startswith("✓ ") or lbl.startswith("√ "):
                    lbl = lbl[2:]; pad = 72
                elif lbl.startswith("    "):
                    lbl = lbl[4:]; pad = 72
                w = max(w, self._font.measure(lbl) + pad)
        h = 0
        rows = []
        for idx, it in enumerate(self.items):
            if it is None:
                rows.append((idx, None, h, self._sep))
                h += self._sep
            else:
                rows.append((idx, it, h, self._ih))
                h += self._ih
        h += 12
        top = tk.Toplevel(self.root)
        self._top = top
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        try:
            top.wm_attributes("-transparentcolor", "#010203")
            bg = "#010203"
        except Exception:
            bg = BG
        cv = tk.Canvas(top, width=w, height=h, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        cv.pack()
        self._cv = cv
        self._w = w
        self._h = h
        self._rows = rows
        self._hover = -1
        self._draw()
        # 记录相对主窗口的锚点，主窗口移动/缩放时菜单跟着走
        self._anchor = (x - self.root.winfo_rootx(), y - self.root.winfo_rooty())
        self._place()
        cv.bind("<Motion>", self._on_motion)
        cv.bind("<Leave>", lambda e: self._on_motion(None))
        cv.bind("<Button-1>", self._on_click)
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<FocusOut>", self._on_focus_out)
        try:
            self._bind = self.root.bind("<Button-1>", self._on_root_click, add="+")
            self._unmap_bind = self.root.bind("<Unmap>", lambda e: self.close(), add="+")
            self._cfg_bind = self.root.bind("<Configure>", self._on_parent_configure, add="+")
        except Exception:
            self._bind = self._unmap_bind = self._cfg_bind = None
        try:
            top.after(10, top.focus_force)
        except Exception:
            pass
        try:
            self._monitor_after = self.root.after(30, self._watch_outside)
        except Exception:
            self._monitor_after = None

    def _watch_outside(self):
        self._monitor_after = None
        if self._top is None or not self._top.winfo_exists():
            return
        try:
            u = ctypes.windll.user32
            if u.GetAsyncKeyState(0x01) & 0x8000:
                px, py = self.root.winfo_pointerxy()
                tw, th = self._top.winfo_width(), self._top.winfo_height()
                tx, ty = self._top.winfo_rootx(), self._top.winfo_rooty()
                in_popup = tx <= px < tx + tw and ty <= py < ty + th
                ml, mt, mr, mb = _outer_rect(self.root)
                in_main = ml <= px <= mr and mt <= py <= mb
                if not in_popup and not in_main:
                    self._last_dismiss = time.time()
                    self.close()
                    return
            if self._top is not None and self._top.winfo_exists():
                self._monitor_after = self.root.after(30, self._watch_outside)
        except Exception:
            pass

    def _place(self):
        if self._top is None or self._anchor is None:
            return
        try:
            if not self._top.winfo_exists():
                return
            w, h = self._w, self._h
            x = self.root.winfo_rootx() + self._anchor[0]
            y = self.root.winfo_rooty() + self._anchor[1]
            sw = self._top.winfo_screenwidth(); sh = self._top.winfo_screenheight()
            if x + w > sw - 8: x = sw - w - 8
            if y + h > sh - 8: y = sh - h - 8
            if x < 8: x = 8
            if y < 8: y = 8
            self._top.geometry("%dx%d+%d+%d" % (w, h, x, y))
        except Exception:
            pass

    def _on_parent_configure(self, _e=None):
        self._place()

    def _on_focus_out(self, _e=None):
        self._last_dismiss = time.time()
        self.close()

    def close(self):
        if self._monitor_after is not None:
            try:
                self.root.after_cancel(self._monitor_after)
            except Exception:
                pass
            self._monitor_after = None
        if self._bind is not None:
            try:
                self.root.unbind("<Button-1>", self._bind)
            except Exception:
                pass
            self._bind = None
        if self._unmap_bind is not None:
            try:
                self.root.unbind("<Unmap>", self._unmap_bind)
            except Exception:
                pass
            self._unmap_bind = None
        if self._cfg_bind is not None:
            try:
                self.root.unbind("<Configure>", self._cfg_bind)
            except Exception:
                pass
            self._cfg_bind = None
        try:
            if self._top is not None and self._top.winfo_exists():
                self._top.destroy()
        except Exception:
            pass
        self._top = None
        self._anchor = None

    def _on_root_click(self, _e=None):
        # 点击是发给主窗口的，不是菜单浮层；直接关闭并记住时间，供“再点一次按钮=收起”
        self._last_dismiss = time.time()
        self.close()

    def _draw(self):
        cv = self._cv
        if cv is None: return
        w, h = self._w, self._h
        cv.delete("all")
        bg = smooth_bg(w, h, 11, fill="#151b26", outline="#2f3b4d", lw=1)
        if bg is not None:
            self._bg_img = ImageTk.PhotoImage(bg)
            cv.create_image(0, 0, image=self._bg_img, anchor="nw")
        else:
            round_rect(cv, 1, 1, w - 1, h - 1, 11, fill="#151b26", outline="#2f3b4d", width=1)
        self._row_imgs = []
        for idx, it, y0, rh in self._rows:
            if it is None:
                cv.create_line(10, y0 + rh // 2, w - 10, y0 + rh // 2, fill="#2b3646")
                continue
            y = y0 + 6
            iy = y - 6 + self._ih
            hot = (idx == self._hover)
            if hot:
                row = smooth_bg(w - 12, self._ih - 4, 7, fill="#223246")
                if row is not None:
                    img = ImageTk.PhotoImage(row)
                    self._row_imgs.append(img)
                    cv.create_image(6, y, image=img, anchor="nw")
                else:
                    round_rect(cv, 6, y, w - 6, y + self._ih - 4, 7, fill="#223246", outline="")
            raw = it[0]
            checked = raw.startswith("✓ ") or raw.startswith("√ ")
            checkable = checked or raw.startswith("    ")
            if checked:
                text = raw[2:]
            elif checkable:
                text = raw[4:]
            else:
                text = raw
            tx = 18
            if checkable:
                cy = y0 + self._ih // 2
                tx = 38
                placed = False
                if _HAS_PIL:
                    try:
                        box = _pil_box("check", bool(checked), 16)
                        img = ImageTk.PhotoImage(box)
                        self._row_imgs.append(img)
                        cv.create_image(12, cy - 8, image=img, anchor="nw")
                        placed = True
                    except Exception:
                        placed = False
                if not placed:
                    if checked:
                        round_rect(cv, 11, cy - 7, 27, cy + 7, 4,
                                   fill=ACCENT, outline=ACCENT, width=1)
                        cv.create_line(15, cy, 18.5, cy + 3.5, 24, cy - 4,
                                       fill="#08111f", width=2,
                                       capstyle="round", joinstyle="round")
                    else:
                        round_rect(cv, 11, cy - 7, 27, cy + 7, 4,
                                   fill="", outline="#3b4658", width=1)
            cv.create_text(tx, y0 + self._ih // 2, text=text, anchor="w",
                           fill=(ACCENT_HI if hot else FG), font=self._font)

    def _hit(self, y):
        for idx, it, y0, rh in self._rows:
            if y0 <= y < y0 + rh:
                return idx if it is not None else -1
        return -1

    def _on_motion(self, e):
        if e is None:
            idx = -1
        else:
            idx = self._hit(e.y)
        if idx != self._hover:
            self._hover = idx
            self._draw()

    def _on_click(self, e):
        idx = self._hit(e.y)
        if idx < 0:
            return
        it = self.items[idx]
        self.close()
        if it and it[1]:
            try:
                it[1]()
            except Exception:
                pass
