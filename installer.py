# -*- coding: utf-8 -*-
"""
云屿 / Cloudisle 安装程序
- 双击运行：图形安装向导，解压程序 + 建快捷方式 + 注册卸载信息
- 目标目录带 uninstall.exe，删除自身时用 --uninstall 参数
打包：pyinstaller --onefile --windowed --add-data "payload.zip;." --icon icon.ico installer.py
"""
import ctypes
import io
import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile
import tkinter as tk

APP = "Cloudisle"
APP_CN = "云屿加速器"
VER = "1.9.13"

# ---------------------------------------------------------------- 多语言
_LANG = "zh_CN"
_MB, _NN = 0, 0
_LB_SUB = None
_LB_TIP = None
_LB_INFO = None
_INFO = {}
_LANGS = {
    "en": 0,
    "ja": 1,
    "zh_TW": 2,
}
_I18N = {
    "错误: ": ["Error: ", "エラー: ", "錯誤: "],
    "该目录不可写：": ["That folder is not writable: ", "そのフォルダに書き込めません: ", "該目錄無法寫入："],
    "    程序文件   ": ["    Program files   ", "    プログラムファイル   ", "    程式檔案   "],
    "    共 ": ["    ", "    計 ", "    共 "],
    " MB": [" MB", " MB", " MB"],
    "    桌面与开始菜单快捷方式": ["    Desktop & Start Menu shortcuts", "    デスクトップとスタートメニューのショートカット", "    桌面與開始功能表捷徑"],
    "    注册表卸载项": ["    Registry uninstall entry", "    レジストリのアンインストール情報", "    登錄檔解除安裝項目"],
    "云屿加速器 安装程序": ["Cloudisle Setup", "Cloudisle セットアップ", "雲嶼加速器 安裝程式"],
    "云屿加速器 卸载程序": ["Cloudisle Uninstaller", "Cloudisle アンインストーラー", "雲嶼加速器 解除安裝程式"],
    "需要约 {} MB 磁盘空间 · 内置 {} 个免费节点": ("Needs about {} MB · built-in {} free nodes", "約 {} MB 必要 · 内蔵 {} 個の無料ノード", "需要約 {} MB · 內建 {} 個免費節點"),
    "开始安装": ("Install", "インストール", "開始安裝"),
    "取消": ("Cancel", "キャンセル", "取消"),
    " 卸载程序": (" Uninstaller", " アンインストーラー", " 解除安裝程式"),
    "确定要卸载吗？": ("Uninstall this app?", "アンインストールしますか?", "確定要解除安裝嗎？"),
    "准备就绪": ("Ready", "準備完了", "準備就緒"),
    " 安装程序": (" Setup", " セットアップ", " 安裝程式"),
    "安装中…": ("Installing…", "インストール中…", "安裝中…"),
    " 个文件，约 ": (" files, about ", " 個のファイル、約 ", " 個檔案，約 "),
    "卸载完成": ("Uninstall complete", "アンインストール完了", "解除安裝完成"),
    "完成": ("Done", "完了", "完成"),
    "正在卸载…": ("Uninstalling…", "アンインストール中…", "正在解除安裝…"),
    "卸载": ("Uninstall", "アンインストール", "解除安裝"),
    "选择安装目录": ("Choose install folder", "インストール先を選択", "選擇安裝目錄"),
    "浏览": ("Browse", "参照", "瀏覽"),
    "创建桌面快捷方式": ("Create desktop shortcut", "デスクトップにショートカットを作成", "建立桌面捷徑"),
    "安装完成后立即启动": ("Launch after install", "インストール後に起動", "安裝完成後立即啟動"),
    "需要约 ": ("Needs about ", "約 ", "需要約 "),
    " MB 磁盘空间 · 内置 ": (" MB · built-in ", " MB・内蔵 ", " MB 磁碟空間 · 內建 "),
    " 个免费节点": (" free nodes", " 件の無料ノード", " 個免費節點"),
    "卸载向导": ("Uninstall wizard", "アンインストールウィザード", "解除安裝精靈"),
    "关闭": ("Close", "閉じる", "關閉"),
    "请稍候…": ("Please wait…", "お待ちください…", "請稍候…"),
    "安装向导": ("Setup wizard", "セットアップウィザード", "安裝精靈"),
    "选择安装位置": ("Install location", "インストール先", "選擇安裝位置"),
    "打开目录": ("Open folder", "フォルダを開く", "開啟目錄"),
    "磁盘 ": ("Drive ", "ドライブ ", "磁碟 "),
    " 不存在。": (" does not exist.", " は存在しません。", " 不存在。"),
    "卸载程序 · v": ("Uninstaller · v", "アンインストーラー · v", "解除安裝程式 · v"),
    "云屿": ("Cloudisle", "Cloudisle", "雲嶼"),
    "免费节点一键连 · sing-box 内核 · v": ("Free nodes · one click · sing-box · v", "無料ノード・ワンクリック · sing-box · v", "免費節點一鍵連 · sing-box 核心 · v"),
    "安装完成，点右上角关闭或点下面的按钮": ("Install complete. Close it or use the button below", "インストール完了。右上を閉じるか下のボタンで", "安裝完成，點右上角關閉或點下面的按鈕"),
    "关闭正在运行的程序…": ("Closing running app…", "実行中のアプリを終了中…", "關閉正在執行的程式…"),
    "删除快捷方式…": ("Removing shortcuts…", "ショートカットを削除中…", "刪除捷徑…"),
    "清理注册表…": ("Cleaning registry…", "レジストリを整理中…", "清理登錄檔…"),
    "删除程序文件…": ("Removing program files…", "プログラムファイルを削除中…", "刪除程式檔案…"),
    "收尾…": ("Finishing…", "仕上げ中…", "收尾…"),
    "文件被占用: ": ("File in use: ", "ファイル使用中: ", "檔案被占用："),
    "创建快捷方式": ("Creating shortcuts", "ショートカット作成", "建立捷徑"),
    "注册卸载信息": ("Registering uninstaller", "アンインストール情報を登録", "註冊解除安裝資訊"),
    "重试": ("Retry", "再試行", "重試"),
    "出错: ": ("Error: ", "エラー: ", "出錯："),
    "卸载器写入失败: ": ("Failed to write uninstaller: ", "アンインストーラの書き込み失敗: ", "解除安裝程式寫入失敗："),
    "安装失败：": ("Install failed: ", "インストール失敗: ", "安裝失敗："),
    "删除文件  ": ("Removing  ", "削除中  ", "刪除檔案  "),
    "释放文件  ": ("Extracting  ", "展開中  ", "釋放檔案  "),
    "将删除：": ("The following will be removed:", "以下を削除します:", "將刪除："),
    "程序文件": ("Program files", "プログラムファイル", "程式檔案"),
    "共 ": ("", "", "共 "),
    "桌面与开始菜单快捷方式": ("Desktop & Start Menu shortcuts", "デスクトップとスタートメニューのショートカット", "桌面與開始功能表捷徑"),
    "注册表卸载项": ("Registry uninstall entry", "レジストリのアンインストール情報", "登錄檔解除安裝項目"),
    "节点缓存和订阅设置会一起清掉，重新安装需要重新获取节点。": ("Node cache and subscription settings will also be removed. A fresh install will need to fetch nodes again.", "ノードキャッシュと購読設定も削除されます。再インストール時はノードの再取得が必要です。", "節點快取與訂閱設定會一起清掉，重新安裝需要重新取得節點。"),
    "知道了": ("Got it", "了解", "知道了"),
    "简体": ("简体", "简体", "简体"),
    "繁體": ("繁體", "繁體", "繁體"),
    "日本語": ("日本語", "日本語", "日本語"),

    "新版本已安装，是否立即重启？": ["New version installed. Restart now?", "新バージョンをインストールしました。今すぐ再起動しますか？", "新版本已安裝，是否立即重新啟動？"],
    "安装完成": ("Installation complete", "インストール完了", "安裝完成"),
    "暂不重启": ("Don't restart", "再起動しない", "暫不重新啟動"),
    "立即重启": ("Restart now", "今すぐ再起動", "立即重新啟動"),
}


def T(s):
    """中文原文 -> 当前语言；没翻的原样返回。"""
    if _LANG not in _LANGS:
        return s
    hit = _I18N.get(s)
    return hit[_LANGS[_LANG]] if hit else s


def set_lang(code):
    global _LANG
    _LANG = code if code in ("zh_CN", "en", "ja", "zh_TW") else "zh_CN"


def detect_lang():
    """优先跟主程序的设置走，没有就看系统。"""
    try:
        import json as _j
        p = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Cloudisle", "settings.json")
        cand = [p, os.path.join(os.path.dirname(sys.executable), "data", "settings.json")]
        for f in cand:
            if os.path.exists(f):
                d = _j.load(io.open(f, encoding="utf-8"))
                lg = d.get("lang")
                if lg in ("zh_CN", "en", "ja", "zh_TW"):
                    return lg
    except Exception:
        pass
    try:
        import locale
        loc = (locale.getdefaultlocale()[0] or "").lower()
        if loc.startswith("ja"):
            return "ja"
        if loc.startswith("zh_tw") or loc.startswith("zh_hk"):
            return "zh_TW"
        if loc.startswith("zh"):
            return "zh_CN"
        if loc.startswith("en"):
            return "en"
    except Exception:
        pass
    return "zh_CN"

PUB = "Cloudisle"
UNKEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Cloudisle"
LEGACY_APP = "FeiyuAccel"
LEGACY_APP_CN = "FeiyuAccel 免费节点加速器"
LEGACY_UNKEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\FeiyuAccel"
_RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

BG = "#10161f"
BG2 = "#16202e"
FG = "#e8f2ff"
MUTED = "#8fa6bf"
ACC = "#3b9dff"
ACC2 = "#7dd3fc"
LINE = "#243247"


def log(msg):
    try:
        with open(os.path.join(os.environ.get("TEMP", "."), "cloudisle_setup.log"),
                  "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


def res(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, name)
    if os.path.exists(p):
        return p
    pa = os.path.join(base, "assets", name)
    if os.path.exists(pa):
        return pa
    return p


def default_dir():
    for d in (r"D:\Cloudisle", os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", APP)):
        try:
            drive = os.path.splitdrive(d)[0]
            if drive and not os.path.exists(drive + "\\"):
                continue
            return d
        except Exception:
            continue
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), APP)


def _reg_uninstall_location(unkey):
    import winreg
    try:
        sub = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + unkey
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as k:
            v, _ = winreg.QueryValueEx(k, "InstallLocation")
            return str(v).strip().strip('"')
    except Exception:
        return ""


def _reg_delete_key(subkey):
    import winreg

    def rec(path):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS) as k:
                while True:
                    try:
                        child = winreg.EnumKey(k, 0)
                    except OSError:
                        break
                    rec(path + "\\" + child)
        except Exception:
            pass
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
        except Exception:
            pass

    rec(subkey)


def is_legacy_install(target):
    """目录里还有旧版 FeiyuAccel.exe，或旧版卸载注册项的 InstallLocation 指向它"""
    if not target:
        return False
    try:
        if os.path.isfile(os.path.join(target, LEGACY_APP + ".exe")):
            return True
        loc = _reg_uninstall_location(LEGACY_APP)
        if loc and os.path.normcase(os.path.abspath(loc)) == os.path.normcase(os.path.abspath(target)):
            return True
    except Exception:
        pass
    return False


def migrate_legacy_target(target):
    """旧版自动更新会传 --dir 旧目录；识别后把安装目标切到新版目录，并记住旧目录用于收尾清理。
    返回 (实际安装目录, 旧版目录或 None)。"""
    if not target or not is_legacy_install(target):
        return target, None
    dest = default_dir()
    try:
        if os.path.normcase(os.path.abspath(dest)) == os.path.normcase(os.path.abspath(target)):
            return target, target
        return dest, target
    except Exception:
        return target, target


def _schedule_old_cleanup(path):
    try:
        bat = os.path.join(os.environ.get("TEMP", "."), "_cloudisle_legacy_clean.bat")
        q = str(path).replace('"', '')
        with open(bat, "w", encoding="gbk", errors="ignore") as f:
            f.write("@echo off\r\n")
            f.write("ping 127.0.0.1 -n 3 >nul\r\n")
            f.write('rd /s /q "%s" >nul 2>&1\r\n' % q)
            f.write('del /f /q "%~f0"\r\n')
        subprocess.Popen(["cmd", "/c", bat], creationflags=0x08000000)
    except Exception:
        pass


def cleanup_legacy_install(old_dir, new_dir):
    """旧版升级收尾：保留用户设置，删旧 exe/旧快捷方式/旧卸载项/旧自启动项，删旧目录。"""
    log("legacy cleanup: old=%s new=%s" % (old_dir, new_dir))
    try:
        same = bool(old_dir) and os.path.normcase(os.path.abspath(old_dir)) == os.path.normcase(os.path.abspath(new_dir))
    except Exception:
        same = False

    try:
        subprocess.run(["taskkill", "/f", "/im", LEGACY_APP + ".exe"],
                       capture_output=True, creationflags=0x08000000)
    except Exception:
        pass

    # 1) 迁移设置文件（新版安装包不再带 settings.json，保留旧版的）
    if old_dir and not same:
        try:
            osrc = os.path.join(old_dir, "data", "settings.json")
            ndst = os.path.join(new_dir, "data", "settings.json")
            if os.path.isfile(osrc) and not os.path.exists(ndst):
                os.makedirs(os.path.dirname(ndst), exist_ok=True)
                shutil.copy2(osrc, ndst)
                log("legacy settings migrated: " + osrc)
        except Exception as e:
            log("legacy settings migrate failed: %s" % e)

    # 2) 旧快捷方式：桌面 / 开始菜单 / 任务栏固定
    home = os.environ.get("USERPROFILE", "")
    appdata = os.environ.get("APPDATA", "")
    names = (LEGACY_APP + ".lnk", LEGACY_APP_CN + ".lnk")
    dirs = (
        os.path.join(home, "Desktop"),
        os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs"),
        os.path.join(appdata, "Microsoft", "Internet Explorer", "Quick Launch", "User Pinned", "TaskBar"),
    )
    for d in dirs:
        for n in names:
            fp = os.path.join(d, n)
            try:
                if os.path.isfile(fp):
                    os.remove(fp)
                    log("legacy shortcut removed: " + fp)
            except Exception as e:
                log("legacy shortcut remove failed: %s" % e)

    # 3) 自启动：旧 Run\FeiyuAccel 改为新 Run\Cloudisle
    try:
        import winreg
        old_val = None
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_SUBKEY) as k:
                old_val, _ = winreg.QueryValueEx(k, LEGACY_APP)
        except FileNotFoundError:
            old_val = None
        except OSError:
            old_val = None
        if old_val is not None:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_SUBKEY) as k:
                if str(old_val).strip():
                    new_cmd = '"' + os.path.join(new_dir, APP + ".exe") + '" --min'
                    winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, new_cmd)
                    log("legacy autostart migrated")
                try:
                    winreg.DeleteValue(k, LEGACY_APP)
                except FileNotFoundError:
                    pass
    except Exception as e:
        log("legacy autostart migrate failed: %s" % e)

    # 4) 旧卸载注册项
    _reg_delete_key(LEGACY_UNKEY)

    # 5) 旧文件 / 旧目录
    if old_dir:
        if same:
            try:
                old_exe = os.path.join(new_dir, LEGACY_APP + ".exe")
                if os.path.isfile(old_exe):
                    os.remove(old_exe)
            except Exception as e:
                log("legacy exe remove failed: %s" % e)
        else:
            try:
                shutil.rmtree(old_dir, ignore_errors=True)
            except Exception:
                pass
            if os.path.exists(old_dir):
                _schedule_old_cleanup(old_dir)
                log("legacy old dir scheduled cleanup: " + old_dir)


def payload_stats():
    """从 payload.zip 算出真实占用和节点数，别再写死 180MB/374 了"""
    try:
        import json
        with zipfile.ZipFile(res("payload.zip")) as z:
            mb = sum(i.file_size for i in z.infolist()) / 1048576.0
            n = 0
            if "data/nodes.json" in z.namelist():
                n = len(json.loads(z.read("data/nodes.json").decode("utf-8")))
            return mb, n
    except Exception:
        return 0.0, 0


def ps(cmd):
    """静默跑 PowerShell，返回 (code, out)"""
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                           capture_output=True, text=True, timeout=45,
                           creationflags=0x08000000)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, str(e)


def make_shortcut(lnk, target, args="", workdir="", icon=""):
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    cmd = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut({q(lnk)}); "
        f"$s.TargetPath = {q(target)}; "
        f"$s.Arguments = {q(args)}; "
        f"$s.WorkingDirectory = {q(workdir)}; "
        f"$s.IconLocation = {q(icon)}; "
        f"$s.Description = {q(APP_CN)}; "
        "$s.Save()"
    )
    return ps(cmd)


def dark_titlebar(win):
    """把系统标题栏切成深色，和窗口主体统一"""
    try:
        from ctypes import wintypes
        win.update_idletasks()
        u = ctypes.windll.user32
        u.GetAncestor.restype = wintypes.HWND
        u.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
        u.GetParent.restype = wintypes.HWND
        u.GetParent.argtypes = [wintypes.HWND]
        base = wintypes.HWND(win.winfo_id())
        # 只设置真正的顶层窗口（GA_ROOT）。不能把 DwmSetWindowAttribute /
        # SetWindowTheme 套到 Tk 的内层子窗：那样标题栏背景和文字分开重绘，
        # 白底上会出现一条黑底文字框（激活/失焦都可能有）。
        t_root = u.GetAncestor(base, 2)
        targets = [t_root or base]
        v = ctypes.c_int(1)
        for t in targets:
            for attr in (20, 19):
                try:
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        t, attr, ctypes.byref(v), ctypes.sizeof(v))
                except Exception:
                    pass
            # 配深色滚动条/边框主题
            try:
                ctypes.windll.uxtheme.SetWindowTheme(t, "DarkMode_Explorer", None)
            except Exception:
                pass
        # 让 DWM 立刻重画
        try:
            for t in targets:
                u.SetWindowPos(t, 0, 0, 0, 0, 0, 0x0002 | 0x0004 | 0x0010 | 0x0020)
        except Exception:
            pass
    except Exception:
        pass


# ------------------------------------------------------------------ 自绘组件
def _round_img(w, h, r, color, bg=(0, 0, 0, 0), border=None, bw=1):
    """超采样画圆角矩形，避免 Canvas 圆角锯齿"""
    from PIL import Image, ImageDraw
    S = 4
    img = Image.new("RGBA", (w * S, h * S), bg)
    d = ImageDraw.Draw(img)
    if border:
        d.rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=r * S,
                            fill=color, outline=border, width=bw * S)
    else:
        d.rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=r * S, fill=color)
    return img.resize((w, h), Image.LANCZOS)


def _check_img(size, on):
    """整张 16px 复选框（圆角方块 + 勾）一次画好再缩 —— Canvas 的 create_line
    画出来的勾是硬边像素，放大看全是锯齿，这就是"粗糙"的来源"""
    from PIL import Image, ImageDraw
    S = 8
    n = size * S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = int(n * 0.26)
    if on:
        d.rounded_rectangle([0, 0, n - 1, n - 1], radius=r, fill=ACC)
        wmax = max(S * 2, int(n * 0.115))
        pts = [(int(0.27 * n), int(0.52 * n)),
               (int(0.44 * n), int(0.70 * n)),
               (int(0.74 * n), int(0.32 * n))]
        d.line(pts, fill="#061726", width=wmax, joint="curve")
        for p in (pts[0], pts[2]):      # 两端补圆头，不然是方的
            d.ellipse([p[0] - wmax // 2, p[1] - wmax // 2,
                       p[0] + wmax // 2, p[1] + wmax // 2], fill="#061726")
    else:
        d.rounded_rectangle([0, 0, n - 1, n - 1], radius=r,
                            fill="#1b2637", outline="#3a4a63", width=S)
    return img.resize((size, size), Image.LANCZOS)


class RBtn(tk.Canvas):
    """圆角按钮：kind = primary / ghost / danger"""

    def __init__(self, master, text, command=None, kind="ghost", width=None,
                 height=36, bg=BG, font=("Microsoft YaHei UI", 10)):
        self._txt, self._kind, self._cmd = text, kind, command
        self._parent_bg = bg
        self._font = font
        import tkinter.font as tkfont
        f = tkfont.Font(family=font[0], size=font[1],
                        weight=(font[2] if len(font) > 2 else "normal"))
        w = width or (f.measure(text) + 40)
        super().__init__(master, width=w, height=height, bg=bg,
                         highlightthickness=0, bd=0, takefocus=0)
        self._cw, self._ch, self._f = w, height, f
        self._img = None
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda e: self._draw(hover=True))
        self.bind("<Leave>", lambda e: self._draw(hover=False))
        self._draw()

    def _colors(self, hover):
        if self._kind == "primary":
            return (ACC2 if hover else ACC, "#03101f", None)
        if self._kind == "danger":
            return (("#7a2530" if hover else "#5c1b24"), "#ffbec4", "#8c2b36")
        return (("#26344a" if hover else BG2), FG if hover else MUTED, LINE)

    def _draw(self, hover=False):
        from PIL import ImageTk
        self.delete("all")
        fill, fg, br = self._colors(hover)
        img = _round_img(self._cw, self._ch, 9, fill, border=br, bw=1)
        self._img = ImageTk.PhotoImage(img)
        self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(self._cw // 2, self._ch // 2, text=self._txt,
                         fill=fg, font=self._f)

    def _click(self, e):
        if self._cmd:
            self._cmd()

    def set_text(self, text):
        self._txt = text
        self._draw()

    def set_kind(self, kind):
        self._kind = kind
        self._draw()

    def set_enabled(self, on):
        self._cmd = self._cmd if on else None
        self.configure(cursor="hand2" if on else "arrow")


# ---------------- 原地换字：控件登记 ----------------
_REG = []        # [(widget, key)]


def _L(parent, key, **kw):
    """建 Label 并登记 key"""
    lb = tk.Label(parent, text=T(key), **kw)
    _REG.append((lb, key))
    return lb


def _RBtn(parent, key, *a, **kw):
    b = RBtn(parent, T(key), *a, **kw)
    _REG.append((b, key))
    return b


def _RCheck(parent, key, *a, **kw):
    c = RCheck(parent, T(key), *a, **kw)
    _REG.append((c, key))
    return c


class RBar(tk.Canvas):
    """圆角进度条，带渐变高光"""

    def __init__(self, master, width=520, height=10, bg=BG):
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0)
        self._cw, self._ch = width, height
        self._v = 0.0
        self.bind("<Configure>", self._on_resize)
        self._render()

    def _on_resize(self, e):
        self._cw = e.width
        self._render()

    def set(self, pct):
        self._v = max(0.0, min(100.0, pct))
        self._render()

    def _render(self):
        from PIL import ImageTk
        self.delete("all")
        w, h = self._cw, self._ch
        self._bg_img = ImageTk.PhotoImage(_round_img(w, h, h // 2, "#1b2637"))
        self.create_image(0, 0, image=self._bg_img, anchor="nw")
        fw = int(w * self._v / 100.0)
        if fw >= h:
            self._fg_img = ImageTk.PhotoImage(_round_img(fw, h, h // 2, ACC))
            self.create_image(0, 0, image=self._fg_img, anchor="nw")
            # 顶部高光
            self.create_line(h // 2, 2, fw - h // 2, 2, fill="#7cc4ff", width=1)


class RCheck(tk.Canvas):
    """自绘复选框：圆角方块 + 勾"""

    def __init__(self, master, text, variable, bg=BG, width=None):
        import tkinter.font as tkfont
        self.var = variable
        self._bg = bg
        self._txt = text
        f = tkfont.Font(family="Microsoft YaHei UI", size=9)
        self._f = f
        w = width or (f.measure(text) + 30)
        super().__init__(master, width=w, height=24, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._cw = w
        self.bind("<Button-1>", self._toggle)
        self._render()

    def _toggle(self, e=None):
        self.var.set(not self.var.get())
        self._render()

    def _render(self):
        from PIL import ImageTk
        self.delete("all")
        on = bool(self.var.get())
        self._box_img = ImageTk.PhotoImage(_check_img(18, on))
        self.create_image(1, 3, image=self._box_img, anchor="nw")
        self.create_text(26, 12, text=self._txt, anchor="w",
                         fill=FG if on else MUTED, font=self._f)


# ------------------------------------------------------------------ 卸载
# ---------------- 原地切换语言 ----------------
_SNAP = []          # [(widget, 原文, 原文所属语言)]


def _all_widgets(root):
    out = []

    def walk(w):
        out.append(w)
        for c in w.winfo_children():
            walk(c)

    walk(root)
    return out


def _key_of(text, lang):
    """反查：这串文字是哪个 key 在当前语言的译文。
    简体是原文本身（_I18N 的 key 就是简体），不走索引表。"""
    if lang == "zh_CN" or lang not in _LANGS:
        return text if text in _I18N else None
    idx = _LANGS[lang]
    for k, v in _I18N.items():
        if v[idx] == text:
            return k
    return None


def _snapshot(root, lang):
    """建界面时把每个控件当时显示的文字记下来"""
    _SNAP.clear()

    def walk(w):
        txt = None
        try:
            txt = w.cget("text")
        except Exception:
            txt = getattr(w, "_txt", None)      # RBtn / RCheck 是自绘的
        if txt:
            _SNAP.append((w, txt, lang))
        for c in w.winfo_children():
            walk(c)

    walk(root)


def _retranslate(root, new_lang):
    """原地换字：直接按登记的 key 重设，不查表、不重建，所以又快又不闪"""
    _dbg(f"  _retranslate reg={len(_REG)} lang={new_lang}")
    from_i18n, _ = None, None
    for w, key in _REG:
        try:
            val = T(key)
        except Exception:
            continue
        if hasattr(w, "_txt"):
            w._txt = val
            for meth in ("_draw", "_render"):
                if hasattr(w, meth):
                    try:
                        getattr(w, meth)()
                    except Exception:
                        pass
                    break
        else:
            try:
                w.configure(text=val)
            except Exception:
                pass

    # 两处动态拼接的标签（带变量，不能进 _REG）
    try:
        _LB_SUB.configure(text=T("免费节点一键连 · sing-box 内核 · v") + VER)
    except Exception:
        pass
    try:
        _LB_TIP.configure(text=T("需要约 {} MB 磁盘空间 · 内置 {} 个免费节点").format(f"{_MB:.0f}", _NN))
    except Exception:
        pass
    try:
        _LB_INFO.configure(text=_info_text())
    except Exception:
        pass

    # 语言条高亮
    for w in _all_widgets(root):
        c = getattr(w, "_langcode", None)
        if c:
            on = (c == new_lang)
            try:
                w.configure(fg=BG if on else MUTED, bg=ACC if on else BG2)
            except Exception:
                pass

    # 窗口标题
    try:
        old_t = root.title()
        for lang in ("zh_CN", "en", "ja", "zh_TW"):
            k = _key_of(old_t, lang)
            if k:
                root.title(T(k))
                break
    except Exception:
        pass


def _info_text():
    """卸载确认页那段"将删除…" —— 带路径和文件数，必须拼，不能进 _REG"""
    return (T("将删除：") + "\n"
            + T("    程序文件   ") + _INFO.get("here", "") + "\n"
            + T("    共 ") + str(_INFO.get("n", 0)) + T(" 个文件，约 ")
            + "{:.0f}".format(_INFO.get("size", 0)) + T(" MB") + "\n"
            + T("    桌面与开始菜单快捷方式") + "\n"
            + T("    注册表卸载项"))


def _dbg(msg):
    try:
        import tempfile, time
        with open(os.path.join(tempfile.gettempdir(), "cloudisle_i18n.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + str(msg) + "\n")
    except Exception:
        pass


def _switch_lang_install(code):
    """安装向导换语言：原地换字，不重建、不闪"""
    global _LANG
    _dbg(f"click install lang={code} cur={_LANG} reg={len(_REG)}")
    if code == _LANG:
        return
    set_lang(code)
    try:
        _retranslate(tk._default_root, code)
        _dbg(f"retranslate ok, root={tk._default_root}")
    except Exception as e:
        _dbg(f"retranslate FAIL {type(e).__name__}: {e}")


def _switch_lang_uninstall(code):
    global _LANG
    _dbg(f"click uninstall lang={code} cur={_LANG} reg={len(_REG)}")
    if code == _LANG:
        return
    set_lang(code)
    try:
        _retranslate(tk._default_root, code)
        _dbg("retranslate ok")
    except Exception as e:
        _dbg(f"retranslate FAIL {type(e).__name__}: {e}")


def do_uninstall():
    _REG.clear()
    """卸载界面：确认页 → 进度页，和安装向导同一套视觉"""
    import tkinter as tk

    # 打包后 sys.executable 是 exe 本身；源码跑时是 python.exe，不能拿它当程序目录（会误删解释器）
    if getattr(sys, "frozen", False):
        here = os.path.dirname(os.path.abspath(sys.executable))
    else:
        here = os.path.dirname(os.path.abspath(__file__))
    desk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop", APP_CN + ".lnk")
    menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                        "Start Menu", "Programs", APP_CN + ".lnk")

    def _lnk_points_here(lnk):
        """快捷方式指向本目录才删 —— 否则可能删到另一个安装的"""
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}').TargetPath"],
                capture_output=True, text=True, timeout=8,
                creationflags=0x08000000)
            tgt = (out.stdout or "").strip().lower()
            return bool(tgt) and os.path.abspath(tgt).startswith(os.path.abspath(here).lower())
        except Exception:
            return False

    def _registry_is_mine():
        """注册表里的 InstallLocation 指向本目录才清"""
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"(Get-ItemProperty 'Registry::HKEY_CURRENT_USER\\{UNKEY}' -EA SilentlyContinue).InstallLocation"],
                capture_output=True, text=True, timeout=8,
                creationflags=0x08000000)
            loc = (out.stdout or "").strip().lower()
            return bool(loc) and os.path.abspath(loc).startswith(os.path.abspath(here).lower())
        except Exception:
            return False

    # 统计要删的东西
    n_files, total = 0, 0
    for r, _, fs in os.walk(here):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(r, f))
                n_files += 1
            except Exception:
                pass

    root = tk.Tk()
    root.title(T("云屿加速器 卸载程序"))
    root.configure(bg=BG)
    W, H = 660, 500
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 2 - 30}")
    root.resizable(False, False)
    try:
        root.iconbitmap(default=res("icon.ico"))
    except Exception:
        pass
    root.after(300, lambda: dark_titlebar(root))
    root.bind("<Map>", lambda e: dark_titlebar(root))

    # ---- 顶部
    head = tk.Frame(root, bg=BG2, height=92)
    head.pack(fill="x")
    head.pack_propagate(False)
    try:
        from PIL import Image, ImageTk
        im = Image.open(res("icon.png")).resize((52, 52), Image.LANCZOS)
        ph = ImageTk.PhotoImage(im)
        lb = tk.Label(head, image=ph, bg=BG2)
        lb.image = ph
        lb.pack(side="left", padx=(24, 14), pady=20)
    except Exception:
        pass
    hb = tk.Frame(head, bg=BG2)
    hb.pack(side="left", pady=20)
    _L(hb, "云屿", font=("Microsoft YaHei UI", 17, "bold"),
       fg=FG, bg=BG2).pack(anchor="w")
    _L(hb, T("卸载程序 · v") + VER, font=("Microsoft YaHei UI", 9),
             fg=MUTED, bg=BG2).pack(anchor="w", pady=(3, 0))
    _L(head, "卸载向导", font=("Microsoft YaHei UI", 9),
             fg="#ff9aa5", bg=BG2).pack(side="right", padx=(0, 14))
    _lb = tk.Frame(head, bg=BG2)
    _lb.pack(side="right", pady=20)
    for _c, _lbl in (("zh_CN", "简体"), ("zh_TW", "繁體"), ("en", "EN"), ("ja", "日本語")):
        _on = (_c == _LANG)
        _b = tk.Label(_lb, text=_lbl, font=("Microsoft YaHei UI", 9),
                      fg=BG if _on else MUTED, bg=ACC if _on else BG2,
                      padx=7, pady=1, cursor="hand2")
        _b._langcode = _c
        _b.pack(side="left", padx=2)
        _b.bind("<Button-1>", lambda e, c=_c: _switch_lang_uninstall(c))

    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=28, pady=(16, 10))

    title = _L(body, "确定要卸载吗？", font=("Microsoft YaHei UI", 13, "bold"),
                     fg=FG, bg=BG, anchor="w")
    title.pack(fill="x")

    global _LB_INFO
    _INFO["here"] = here
    _INFO["n"] = n_files
    _INFO["size"] = total / 1048576.0
    info = tk.Label(
        body, justify="left", anchor="w",
        font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BG,
        text=_info_text())
    _LB_INFO = info
    info.pack(anchor="w", pady=(0, 6))
    bar = RBar(body, width=580, height=10, bg=BG)
    bar.pack(fill="x", pady=(18, 8))

    status = _L(body, "准备就绪", font=("Microsoft YaHei UI", 9),
                      fg=MUTED, bg=BG, anchor="w")
    status.pack(fill="x")

    foot = tk.Frame(root, bg=BG2, height=62)
    foot.pack(fill="x", side="bottom")
    foot.pack_propagate(False)

    state = {"running": False, "done": False}

    def ui(fn):
        root.after(0, fn)

    def on_done():
        state["done"] = True
        title.configure(text=T("卸载完成"), fg=ACC2)
        info.configure(text="程序文件已删除，注册表和快捷方式已清理。\n\n"
                            "剩下的空目录会在本窗口关闭后自动移除。")
        bar.set(100)
        status.configure(text=T("完成"))
        for w in foot.winfo_children():
            w.destroy()
        _RBtn(foot, "关闭", command=root.destroy, kind="primary",
             width=104, bg=BG2).pack(side="right", padx=20, pady=12)

    def work():
        try:
            # 1) 关掉正在跑的主程序
            ui(lambda: (bar.set(6), status.configure(text=T("关闭正在运行的程序…"))))
            subprocess.run(["taskkill", "/f", "/im", APP + ".exe"],
                           capture_output=True, creationflags=0x08000000)
            time.sleep(0.6)

            # 2) 快捷方式
            ui(lambda: (bar.set(14), status.configure(text=T("删除快捷方式…"))))
            for f in (desk, menu):
                try:
                    if os.path.exists(f) and _lnk_points_here(f):
                        os.remove(f)
                except Exception:
                    pass

            # 3) 注册表
            ui(lambda: (bar.set(22), status.configure(text=T("清理注册表…"))))
            if _registry_is_mine():
                ps(f"Remove-Item -Path 'Registry::HKEY_CURRENT_USER\\{UNKEY}' -Recurse -Force -EA SilentlyContinue")

            # 4) 删文件（带进度）
            ui(lambda: (bar.set(28), status.configure(text=T("删除程序文件…"))))
            done = 0
            keep = {"uninstall.exe"}   # 自己还在跑，最后交给 bat
            for r, dirs, fs in os.walk(here, topdown=False):
                for f in fs:
                    fp = os.path.join(r, f)
                    if f.lower() in keep:
                        continue
                    try:
                        os.remove(fp)
                    except Exception:
                        pass
                    done += 1
                    if done % 25 == 0 and n_files:
                        pct = 28 + done / max(n_files, 1) * 62
                        nm = f[:26]
                        ui(lambda p=pct, n=nm: (bar.set(p),
                                                status.configure(text=T("删除文件  ") + str(n))))
                for dn in dirs:
                    try:
                        os.rmdir(os.path.join(r, dn))
                    except Exception:
                        pass

            ui(lambda: (bar.set(94), status.configure(text=T("收尾…"))))

            # 5) 自删除：只处理自己 + 空目录
            bat = os.path.join(os.environ.get("TEMP", "."), "_cloudisle_uninst.bat")
            with open(bat, "w", encoding="gbk", errors="ignore") as f:
                f.write("@echo off\r\n")
                f.write("ping 127.0.0.1 -n 3 >nul\r\n")
                f.write("set /a n=0\r\n")
                f.write(":retry\r\n")
                f.write(f'rd /s /q "{here}" >nul 2>&1\r\n')
                f.write(f'if exist "{here}" (\r\n')
                f.write("  set /a n+=1\r\n")
                f.write("  if %n% lss 12 (\r\n")
                f.write("    ping 127.0.0.1 -n 2 >nul\r\n")
                f.write("    goto retry\r\n")
                f.write("  )\r\n")
                f.write(")\r\n")
                f.write('del /f /q "%~f0"\r\n')
            subprocess.Popen(["cmd", "/c", bat], creationflags=0x08000000)
            ui(on_done)
        except Exception as e:
            ui(lambda: status.configure(text=T("出错: ") + str(e)))

    def start():
        if state["running"]:
            return
        state["running"] = True
        for w in foot.winfo_children():
            w.destroy()
        title.configure(text=T("正在卸载…"))
        info.configure(text="")
        _RBtn(foot, "请稍候…", kind="ghost", width=104,
             bg=BG2).pack(side="right", padx=20, pady=12)
        threading.Thread(target=work, daemon=True).start()

    _RBtn(foot, "卸载", command=start, kind="danger",
         width=112, bg=BG2).pack(side="right", padx=20, pady=12)
    _RBtn(foot, "取消", command=root.destroy, kind="ghost",
         width=88, bg=BG2).pack(side="right", pady=12)

    _snapshot(root, _LANG)
    root.mainloop()
    sys.exit(0)


# ------------------------------------------------------------------ 安装向导
def run_installer(initial=None, auto=False):
    _REG.clear()
    legacy_src = None
    if initial:
        initial, legacy_src = migrate_legacy_target(initial)
        if legacy_src:
            log("legacy install detected: %s -> %s" % (legacy_src, initial))
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    root = tk.Tk()
    root.title(T("云屿加速器 安装程序"))
    root.configure(bg=BG)
    W, H = 660, 478
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 2 - 30}")
    root.resizable(False, False)
    try:
        root.iconbitmap(default=res("icon.ico"))
    except Exception:
        pass
    root.after(120, lambda: dark_titlebar(root))

    # 顶部
    head = tk.Frame(root, bg=BG2, height=92)
    head.pack(fill="x")
    head.pack_propagate(False)
    try:
        from PIL import Image, ImageTk
        im = Image.open(res("icon.png")).resize((52, 52), Image.LANCZOS)
        ph = ImageTk.PhotoImage(im)
        lb = tk.Label(head, image=ph, bg=BG2)
        lb.image = ph
        lb.pack(side="left", padx=(24, 14), pady=20)
    except Exception:
        pass
    box = tk.Frame(head, bg=BG2)
    box.pack(side="left", pady=20)
    _L(box, "云屿", font=("Microsoft YaHei UI", 17, "bold"),
       fg=FG, bg=BG2).pack(anchor="w")
    global _LB_SUB
    lb_sub = tk.Label(box, text=T("免费节点一键连 · sing-box 内核 · v") + VER,
             font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BG2).pack(anchor="w", pady=(3, 0))
    _L(head, "安装向导", font=("Microsoft YaHei UI", 9),
             fg=ACC2, bg=BG2).pack(side="right", padx=(0, 14))
    _lb = tk.Frame(head, bg=BG2)
    _lb.pack(side="right", pady=20)
    for _c, _lbl in (("zh_CN", "简体"), ("zh_TW", "繁體"), ("en", "EN"), ("ja", "日本語")):
        _on = (_c == _LANG)
        _b = tk.Label(_lb, text=_lbl, font=("Microsoft YaHei UI", 9),
                      fg=BG if _on else MUTED, bg=ACC if _on else BG2,
                      padx=7, pady=1, cursor="hand2")
        _b._langcode = _c
        _b.pack(side="left", padx=2)
        _b.bind("<Button-1>", lambda e, c=_c: _switch_lang_install(c))

    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=28, pady=18)

    _L(body, "选择安装位置", font=("Microsoft YaHei UI", 10, "bold"),
             fg=FG, bg=BG).pack(anchor="w")
    row = tk.Frame(body, bg=BG)
    row.pack(fill="x", pady=(7, 0))
    pathv = tk.StringVar(value=(initial or default_dir()))
    ent = tk.Entry(row, textvariable=pathv, font=("Consolas", 10), bg=BG2, fg=FG,
                   insertbackground=FG, relief="flat", bd=0, highlightthickness=1,
                   highlightbackground=LINE, highlightcolor=ACC)
    ent.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

    def browse():
        d = filedialog.askdirectory(title=T("选择安装目录"), initialdir=os.path.dirname(pathv.get()) or "C:\\")
        if d:
            pathv.set(os.path.join(d.replace("/", "\\"), APP))
    _RBtn(row, "浏览", command=browse, kind="ghost", width=74, height=32,
         bg=BG).pack(side="left")

    o1 = tk.BooleanVar(value=True)
    o2 = tk.BooleanVar(value=True)
    opt = tk.Frame(body, bg=BG)
    opt.pack(fill="x", pady=(12, 0))
    _RCheck(opt, "创建桌面快捷方式", o1, bg=BG).pack(anchor="w", pady=1)
    _RCheck(opt, "安装完成后立即启动", o2, bg=BG).pack(anchor="w", pady=1)

    global _MB, _NN
    _mb, _nn = payload_stats()
    _MB, _NN = _mb, _nn
    global _LB_TIP
    lb_tip = tk.Label(body, text=T("需要约 {} MB 磁盘空间 · 内置 {} 个免费节点").format(f"{_mb:.0f}", _nn),
                   font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BG)
    _LB_TIP = lb_tip
    lb_tip.pack(anchor="w", pady=(12, 0))

    bar = RBar(body, width=580, height=10, bg=BG)
    bar.pack(fill="x", pady=(16, 8))

    status = _L(body, "准备就绪", font=("Microsoft YaHei UI", 9),
                      fg=MUTED, bg=BG, anchor="w")
    status.pack(fill="x")

    foot = tk.Frame(root, bg=BG2, height=62)
    foot.pack(fill="x", side="bottom")
    foot.pack_propagate(False)

    btn = _RBtn(foot, "开始安装", kind="primary", width=124, bg=BG2,
               font=("Microsoft YaHei UI", 10, "bold"))
    btn.pack(side="right", padx=20, pady=12)
    cancel = _RBtn(foot, "取消", command=root.destroy, kind="ghost", width=88, bg=BG2)
    cancel.pack(side="right", pady=12)

    state = {"running": False, "done": False}

    def ui(fn):
        root.after(0, fn)

    def work(target):
        try:
            zpath = res("payload.zip")
            with zipfile.ZipFile(zpath) as z:
                items = z.infolist()
                total = len(items)
                if os.path.isdir(target) and os.listdir(target):
                    # 已有目录：只覆盖不删除
                    pass
                os.makedirs(target, exist_ok=True)
                for i, it in enumerate(items, 1):
                    tpath = os.path.join(target, it.filename.replace("/", os.sep))
                    if (it.filename.startswith("core/") and os.path.isfile(tpath)
                            and os.path.getsize(tpath) == it.file_size):
                        continue  # 内核没变，跳过，省时间
                    for _try in range(10):
                        try:
                            z.extract(it, target)
                            break
                        except PermissionError:
                            time.sleep(0.7)
                    else:
                        raise PermissionError(T("文件被占用: ") + it.filename)
                    if i % 12 == 0 or i == total:
                        pct = i / total * 80
                        nm = it.filename.split("/")[-1][:28]
                        ui(lambda p=pct, n=nm: (bar.set(p),
                                                status.configure(text=T("释放文件  ") + str(n))))

            ui(lambda: (bar.set(84), status.configure(text=T("创建快捷方式"))))
            exe = os.path.join(target, APP + ".exe")
            ic = os.path.join(target, APP + ".exe")

            if o1.get():
                desk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop", APP_CN + ".lnk")
                make_shortcut(desk, exe, "", target, ic)
            menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                                "Start Menu", "Programs", APP_CN + ".lnk")
            make_shortcut(menu, exe, "", target, ic)

            ui(lambda: (bar.set(90), status.configure(text=T("注册卸载信息"))))
            # 卸载器：优先用随包的轻量版（29MB，秒开）；
            # 没有就退回复制自身（85MB，冷启动要等十几秒解包）
            try:
                lite = res("assets/Cloudisle-Uninstaller.exe")
                shutil.copy2(lite if os.path.exists(lite) else sys.executable,
                             os.path.join(target, "uninstall.exe"))
            except Exception as e:
                ui(lambda: status.configure(text=T("卸载器写入失败: ") + str(e)))

            size_kb = 0
            for r, _, fs in os.walk(target):
                for f in fs:
                    try:
                        size_kb += os.path.getsize(os.path.join(r, f))
                    except Exception:
                        pass
            size_kb = int(size_kb / 1024)
            # 卸载器是安装器自身的副本，靠 --uninstall 区分行为。
            # 不带参数就等于"再装一遍"，从「应用和功能」卸载会直接弹安装向导。
            un_cmd = '"' + os.path.join(target, "uninstall.exe") + '" --uninstall'
            q = lambda s: "'" + str(s).replace("'", "''") + "'"
            ps(
                f"$k='Registry::HKEY_CURRENT_USER\\{UNKEY}'; "
                f"New-Item -Path $k -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name DisplayName -Value {q(APP_CN)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name DisplayVersion -Value {q(VER)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name Publisher -Value {q(PUB)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name InstallLocation -Value {q(target)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name DisplayIcon -Value {q(ic)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name UninstallString -Value {q(un_cmd)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name QuietUninstallString -Value {q(un_cmd)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name EstimatedSize -Value {size_kb} -PropertyType DWord -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name NoModify -Value 1 -PropertyType DWord -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name NoRepair -Value 1 -PropertyType DWord -Force | Out-Null"
            )

            def fin():
                bar.set(100)
                status.configure(text=T("安装完成，点右上角关闭或点下面的按钮"), fg="#7bd88f")
                btn.set_text(T("完成"))
                btn.set_kind("primary")
                btn._cmd = finish
                btn._draw()
                cancel.set_text(T("打开目录"))
                cancel._cmd = lambda: os.startfile(target)
                cancel._draw()
                state["done"] = True
                log("install done: " + target)
                if legacy_src:
                    ui(lambda: (bar.set(96), status.configure(text=T("清理旧版残留…"))))
                    cleanup_legacy_install(legacy_src, target)
                    log("legacy cleanup done")
                if "--auto-finish" in sys.argv:
                    # 装完先问一句要不要重启新版本，不直接退
                    def _ask_restart():
                        from ui_kit import DarkDialog
                        r = DarkDialog.run(
                            root, T("安装完成"), T("新版本已安装，是否立即重启？"),
                            kind="ask",
                            buttons=((T("暂不重启"), False), (T("立即重启"), True)),
                            width=420)
                        if r:
                            finish()
                    root.after(600, _ask_restart)
            ui(fin)
        except Exception as e:
            msg = str(e)
            ui(lambda: (status.configure(text=T("安装失败：") + str(msg), fg="#ff7b7b"),
                        btn.set_text(T("重试")), btn.set_enabled(True),
            messagebox.showerror(APP, T("安装失败：") + "\n" + str(msg))))
            state["running"] = False

    def finish():
        log("finish clicked")
        try:
            target = pathv.get().strip()
        except Exception:
            target = ""
        try:
            run_now = bool(o2.get())
        except Exception:
            run_now = False
        try:
            root.quit()
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass
        exe = os.path.join(target, APP + ".exe")
        log("finish destroy ok, run_now=%s exe=%s" % (run_now, exe))
        if run_now and os.path.exists(exe):
            try:
                subprocess.Popen([exe], cwd=target, close_fds=True,
                                 creationflags=0x00000008 | 0x08000000)
                log("launched")
            except Exception as e:
                log("launch failed: %s" % e)
        log("finish exit")

    def start():
        nonlocal legacy_src
        if state["running"]:
            return
        target = pathv.get().strip().rstrip("\\")
        if not target:
            return
        target2, legacy = migrate_legacy_target(target)
        if legacy:
            legacy_src = legacy
            if target2 != target:
                target = target2
                pathv.set(target)
        drive = os.path.splitdrive(target)[0]
        if drive and not os.path.exists(drive + "\\"):
            messagebox.showerror(APP, T("磁盘 ") + str(drive) + T(" 不存在。"))
            return
        try:
            os.makedirs(target, exist_ok=True)
            probe = os.path.join(target, ".w")
            open(probe, "w").close()
            os.remove(probe)
        except Exception as e:
            messagebox.showerror(APP, T("该目录不可写：") + "\n" + str(e))
            return
        state["running"] = True
        btn.set_enabled(False)
        btn.set_text(T("安装中…"))
        ent.configure(state="disabled")
        threading.Thread(target=work, args=(target,), daemon=True).start()

    btn._cmd = start
    btn._draw()
    root.update_idletasks()
    dark_titlebar(root)
    if auto:
        root.after(500, start)
    _snapshot(root, _LANG)
    root.mainloop()


def wait_pid_exit(pid, timeout=30):
    """等旧版进程退出，避免覆盖正在运行的 exe"""
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if h:
            k32.WaitForSingleObject(h, int(timeout * 1000))
            k32.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def main():
    argv = sys.argv[1:]
    set_lang(detect_lang())      # 跟主程序设置走，没设置就看系统语言
    if "--wait-pid" in argv:
        i = argv.index("--wait-pid")
        try:
            old_pid = int(argv[i + 1])
        except Exception:
            old_pid = 0
        if old_pid:
            wait_pid_exit(old_pid, 30)
    exe_name = os.path.basename(sys.argv[0]).lower()
    if ("--uninstall" in argv) or ("uninstaller" in exe_name) or exe_name == "uninstall.exe":
        do_uninstall()
        return
    if "--dir" in argv:
        i = argv.index("--dir")
        target = argv[i + 1] if i + 1 < len(argv) else default_dir()
        run_installer(initial=target, auto=True)
        return
    run_installer()


if __name__ == "__main__":
    main()
