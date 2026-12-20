# -*- coding: utf-8 -*-
"""Windows 系统托盘图标，纯 ctypes，不依赖第三方库。

用法：
    tray = Tray(exe_path, "Cloudisle", on_show, on_exit)
    tray.show()     # 加图标
    tray.hide()     # 去图标
"""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_USER = 0x0400
WM_TRAY = WM_USER + 20
WM_COMMAND = 0x0111
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04

MF_STRING, MF_SEPARATOR, MF_GRAYED = 0x0000, 0x0800, 0x0001
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY = 0x0002, 0x0100, 0x0080

ID_SHOW, ID_EXIT = 1001, 1002


class NOTIFYICONDATAW(ctypes.Structure):
    # 完整 V4 结构（976 字节）。cbSize 必须是系统认识的尺寸，
    # 少字段会让 Shell_NotifyIconW 静默失败。
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)

# 让 ctypes 按 64 位有符号整数解释窗口消息参数，否则大值会 OverflowError
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                  wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t

# 关键：64 位下句柄是指针，不声明 restype 会被截成 32 位整数，
# 传回去就是无效句柄，Shell_NotifyIcon 会“成功”但不显示图标。
user32.LoadImageW.restype = wintypes.HANDLE
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR,
                              wintypes.UINT, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT]
user32.LoadIconW.restype = wintypes.HICON
user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.TrackPopupMenu.restype = ctypes.c_int
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t,
                               wintypes.LPCWSTR]
user32.RegisterClassW.restype = wintypes.ATOM
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]


def _signed(v):
    v = int(v or 0)
    return v - (1 << 64) if v >= (1 << 63) else v


class Tray:
    """一个托盘图标：左键单击/双击显示窗口，右键出菜单。"""

    def __init__(self, exe_path, tip, on_show, on_exit, icon_path=None,
                 menu_provider=None, on_action=None, on_menu_request=None):
        self._exe = exe_path
        self._icon_path = icon_path
        self._tip = (tip or "Cloudisle")[:120]
        self._on_show = on_show
        self._on_exit = on_exit
        self._menu_provider = menu_provider
        self._on_action = on_action
        self._on_menu_request = on_menu_request
        self._hwnd = None
        self._hicon = None
        self._proc = None
        self._nid = None
        self._shown = False
        self._cls = "CloudisleTrayWnd"

    # ---------------------------------------------------------------- 内部
    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                lp = int(lparam or 0)
                if lp in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self._safe(self._on_show)
                    return 0
                if lp == WM_RBUTTONUP:
                    self._popup()
                    return 0
            elif msg == WM_COMMAND:
                cmd = int(wparam or 0) & 0xFFFF
                if cmd == ID_SHOW:
                    self._safe(self._on_show)
                elif cmd == ID_EXIT:
                    self._safe(self._on_exit)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, _signed(wparam), _signed(lparam))

    def _safe(self, fn):
        try:
            fn()
        except Exception:
            pass

    def _popup(self):
        if self._on_menu_request is not None:
            try:
                self._on_menu_request()
                return
            except Exception:
                pass
        try:
            from i18n import T as _T
        except Exception:
            _T = lambda x: x
        hmenu = user32.CreatePopupMenu()
        if not hmenu:
            return
        mapping = {}
        user32.AppendMenuW(hmenu, MF_STRING, ID_SHOW, _T("显示主窗口"))
        items = []
        if self._menu_provider:
            try:
                items = self._menu_provider() or []
            except Exception:
                items = []
        if items:
            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
            for i, it in enumerate(items):
                if it is None:
                    user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                    continue
                key, label = it[0], it[1]
                disabled = bool(it[2]) if len(it) > 2 else False
                cid = 2000 + i
                mapping[cid] = key
                flags = MF_STRING | (MF_GRAYED if disabled else 0)
                user32.AppendMenuW(hmenu, flags, cid, str(label))
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING, ID_EXIT, _T("退出 云屿"))
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self._hwnd)
        cmd = user32.TrackPopupMenu(
            hmenu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
            pt.x, pt.y, 0, self._hwnd, None)
        user32.DestroyMenu(hmenu)
        if cmd == ID_SHOW:
            self._safe(self._on_show)
        elif cmd == ID_EXIT:
            self._safe(self._on_exit)
        elif cmd in mapping and self._on_action:
            self._safe(lambda k=mapping[cmd]: self._on_action(k))

    def _make_window(self):
        hinst = kernel32.GetModuleHandleW(None)
        self._proc = WNDPROC(self._wndproc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = ctypes.cast(self._proc, ctypes.c_void_p)
        wc.hInstance = hinst
        wc.lpszClassName = self._cls
        user32.RegisterClassW(ctypes.byref(wc))
        self._hwnd = user32.CreateWindowExW(
            0, self._cls, "CloudisleTray", 0, 0, 0, 0, 0, None, None, hinst, None)
        return bool(self._hwnd)

    def _load_icon(self):
        """图标来源按优先级：显式指定的 ico > exe 同目录的 assets > exe 内嵌 > 系统默认"""
        import os
        cands = []
        if self._icon_path:
            cands.append(self._icon_path)
        if self._exe:
            base = os.path.dirname(self._exe)
            cands.append(os.path.join(base, "assets", "icon.ico"))
            cands.append(os.path.join(base, "_internal", "assets", "icon.ico"))
        for p in cands:
            try:
                if p and os.path.exists(p):
                    h = user32.LoadImageW(None, p, 1, 0, 0, 0x0010)
                    if h:
                        return h
            except Exception:
                pass
        try:
            big = ctypes.c_void_p()
            small = ctypes.c_void_p()
            n = shell32.ExtractIconExW(self._exe, 0, ctypes.byref(big),
                                       ctypes.byref(small), 1)
            if n > 0 and small.value:
                return small.value
            if n > 0 and big.value:
                return big.value
        except Exception:
            pass
        # IDI_APPLICATION = 32512，走 MAKEINTRESOURCE，必须 cast 成指针
        try:
            return user32.LoadIconW(None, ctypes.cast(32512, wintypes.LPCWSTR))
        except Exception:
            return 0

    # ---------------------------------------------------------------- 对外
    def show(self):
        if self._shown:
            return True
        try:
            if not self._hwnd and not self._make_window():
                return False
            if not self._hicon:
                self._hicon = self._load_icon()
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self._hwnd
            nid.uID = 1
            nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = WM_TRAY
            nid.hIcon = self._hicon
            nid.szTip = self._tip
            ok = shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
            if not ok:
                return False
            self._nid = nid
            self._shown = True
            return True
        except Exception:
            return False

    def set_tip(self, text):
        """更新托盘悬停提示（状态/节点/速度）"""
        self._tip = (text or "Cloudisle")[:120]
        if not self._shown:
            return
        try:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self._hwnd
            nid.uID = 1
            nid.uFlags = NIF_TIP
            nid.szTip = self._tip
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            pass

    def hide(self):
        if not self._shown or not self._nid:
            return
        try:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
        except Exception:
            pass
        self._shown = False
