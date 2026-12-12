# -*- coding: utf-8 -*-
"""
FeiyuAccel 安装程序
- 双击运行：图形安装向导，解压程序 + 建快捷方式 + 注册卸载信息
- 目标目录带 uninstall.exe，删除自身时用 --uninstall 参数
打包：pyinstaller --onefile --windowed --add-data "payload.zip;." --icon icon.ico installer.py
"""
import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile

APP = "FeiyuAccel"
APP_CN = "FeiyuAccel 免费节点加速器"
VER = "1.2.6"
PUB = "FeiyuAccel"
UNKEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\FeiyuAccel"

BG = "#10161f"
BG2 = "#16202e"
FG = "#e8f2ff"
MUTED = "#8fa6bf"
ACC = "#3b9dff"
ACC2 = "#7dd3fc"
LINE = "#243247"


def log(msg):
    try:
        with open(os.path.join(os.environ.get("TEMP", "."), "feiyu_setup.log"),
                  "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


def res(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def default_dir():
    for d in (r"D:\FeiyuAccel", os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", APP)):
        try:
            drive = os.path.splitdrive(d)[0]
            if drive and not os.path.exists(drive + "\\"):
                continue
            return d
        except Exception:
            continue
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), APP)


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


# ------------------------------------------------------------------ 卸载
def do_uninstall():
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    if not messagebox.askyesno(APP, "确定卸载 FeiyuAccel？\n\n将删除程序文件与快捷方式。"):
        return
    here = os.path.dirname(os.path.abspath(sys.executable))
    desk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop", APP + ".lnk")
    menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                        "Start Menu", "Programs", APP + ".lnk")
    for f in (desk, menu):
        try:
            if os.path.exists(f):
                os.remove(f)
        except Exception:
            pass
    ps(f"Remove-Item -Path 'Registry::HKEY_CURRENT_USER\\{UNKEY}' -Recurse -Force -EA SilentlyContinue")
    try:
        if os.path.exists(os.path.join(here, "data", "settings.json")):
            os.remove(os.path.join(here, "data", "settings.json"))
    except Exception:
        pass

    # 自删除：批处理等本进程退出后清理目录
    bat = os.path.join(os.environ.get("TEMP", "."), "_feiyu_uninst.bat")
    with open(bat, "w", encoding="gbk", errors="ignore") as f:
        f.write("@echo off\r\n")
        f.write("ping 127.0.0.1 -n 3 >nul\r\n")
        f.write(f'rd /s /q "{here}"\r\n')
        f.write('del /f /q "%~f0"\r\n')
    subprocess.Popen(["cmd", "/c", bat], creationflags=0x08000000)
    root.destroy()
    sys.exit(0)


# ------------------------------------------------------------------ 安装向导
def run_installer(initial=None, auto=False):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    root = tk.Tk()
    root.title(f"{APP_CN} 安装程序")
    root.configure(bg=BG)
    W, H = 640, 430
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 2 - 30}")
    root.resizable(False, False)
    try:
        root.iconbitmap(default=res("icon.ico"))
    except Exception:
        pass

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
    tk.Label(box, text=APP, font=("Microsoft YaHei UI", 17, "bold"),
             fg=FG, bg=BG2).pack(anchor="w")
    tk.Label(box, text=f"免费节点一键连 · sing-box 内核 · v{VER}",
             font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BG2).pack(anchor="w", pady=(3, 0))
    tk.Label(head, text="安装向导", font=("Microsoft YaHei UI", 9),
             fg=ACC2, bg=BG2).pack(side="right", padx=24)

    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=28, pady=18)

    tk.Label(body, text="选择安装位置", font=("Microsoft YaHei UI", 10, "bold"),
             fg=FG, bg=BG).pack(anchor="w")
    row = tk.Frame(body, bg=BG)
    row.pack(fill="x", pady=(7, 0))
    pathv = tk.StringVar(value=(initial or default_dir()))
    ent = tk.Entry(row, textvariable=pathv, font=("Consolas", 10), bg=BG2, fg=FG,
                   insertbackground=FG, relief="flat", bd=0, highlightthickness=1,
                   highlightbackground=LINE, highlightcolor=ACC)
    ent.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

    def browse():
        d = filedialog.askdirectory(title="选择安装目录", initialdir=os.path.dirname(pathv.get()) or "C:\\")
        if d:
            pathv.set(os.path.join(d.replace("/", "\\"), APP))
    tk.Button(row, text="浏览", command=browse, bg=BG2, fg=FG, relief="flat", bd=0,
              activebackground=LINE, activeforeground=FG, font=("Microsoft YaHei UI", 9),
              padx=16, pady=4, cursor="hand2").pack(side="left")

    o1 = tk.BooleanVar(value=True)
    o2 = tk.BooleanVar(value=True)
    opt = tk.Frame(body, bg=BG)
    opt.pack(fill="x", pady=(12, 0))
    for text, var in (("创建桌面快捷方式", o1), ("安装完成后立即启动", o2)):
        tk.Checkbutton(opt, text=text, variable=var, bg=BG, fg=FG, selectcolor=BG2,
                       activebackground=BG, activeforeground=FG, font=("Microsoft YaHei UI", 9),
                       bd=0, highlightthickness=0).pack(anchor="w", pady=1)

    tip = tk.Label(body, text="需要约 180 MB 磁盘空间 · 内置 374 个免费节点",
                   font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BG)
    tip.pack(anchor="w", pady=(12, 0))

    bar = ttk.Progressbar(body, mode="determinate", maximum=100)
    s = ttk.Style()
    try:
        s.theme_use("clam")
    except Exception:
        pass
    s.configure("H.Horizontal.TProgressbar", troughcolor=BG2, background=ACC,
                bordercolor=BG2, lightcolor=ACC, darkcolor=ACC, thickness=8)
    bar.configure(style="H.Horizontal.TProgressbar")
    bar.pack(fill="x", pady=(14, 6))

    status = tk.Label(body, text="准备就绪", font=("Microsoft YaHei UI", 9),
                      fg=MUTED, bg=BG, anchor="w")
    status.pack(fill="x")

    foot = tk.Frame(root, bg=BG2, height=58)
    foot.pack(fill="x", side="bottom")
    foot.pack_propagate(False)

    btn = tk.Button(foot, text="开始安装", bg=ACC, fg="#03101f", relief="flat", bd=0,
                    activebackground=ACC2, activeforeground="#03101f",
                    font=("Microsoft YaHei UI", 10, "bold"), padx=26, pady=6,
                    cursor="hand2")
    btn.pack(side="right", padx=20, pady=12)
    cancel = tk.Button(foot, text="取消", bg=BG2, fg=MUTED, relief="flat", bd=0,
                       activebackground=LINE, activeforeground=FG,
                       font=("Microsoft YaHei UI", 10), padx=18, pady=6, cursor="hand2",
                       command=root.destroy)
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
                        raise PermissionError("文件被占用: " + it.filename)
                    if i % 12 == 0 or i == total:
                        pct = i / total * 80
                        nm = it.filename.split("/")[-1][:28]
                        ui(lambda p=pct, n=nm: (bar.configure(value=p),
                                                status.configure(text=f"释放文件  {n}")))

            ui(lambda: (bar.configure(value=84), status.configure(text="创建快捷方式")))
            exe = os.path.join(target, APP + ".exe")
            ic = os.path.join(target, APP + ".exe")

            if o1.get():
                desk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop", APP + ".lnk")
                make_shortcut(desk, exe, "", target, ic)
            menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                                "Start Menu", "Programs", APP + ".lnk")
            make_shortcut(menu, exe, "", target, ic)

            ui(lambda: (bar.configure(value=90), status.configure(text="注册卸载信息")))
            # 卸载器：复制自身
            try:
                shutil.copy2(sys.executable, os.path.join(target, "uninstall.exe"))
            except Exception as e:
                ui(lambda: status.configure(text=f"卸载器写入失败: {e}"))

            size_kb = 0
            for r, _, fs in os.walk(target):
                for f in fs:
                    try:
                        size_kb += os.path.getsize(os.path.join(r, f))
                    except Exception:
                        pass
            size_kb = int(size_kb / 1024)
            q = lambda s: "'" + str(s).replace("'", "''") + "'"
            ps(
                f"$k='Registry::HKEY_CURRENT_USER\\{UNKEY}'; "
                f"New-Item -Path $k -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name DisplayName -Value {q(APP_CN)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name DisplayVersion -Value {q(VER)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name Publisher -Value {q(PUB)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name InstallLocation -Value {q(target)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name DisplayIcon -Value {q(ic)} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name UninstallString -Value {q(os.path.join(target, 'uninstall.exe'))} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name QuietUninstallString -Value {q(os.path.join(target, 'uninstall.exe'))} -PropertyType String -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name EstimatedSize -Value {size_kb} -PropertyType DWord -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name NoModify -Value 1 -PropertyType DWord -Force | Out-Null; "
                f"New-ItemProperty -Path $k -Name NoRepair -Value 1 -PropertyType DWord -Force | Out-Null"
            )

            def fin():
                bar.configure(value=100)
                status.configure(text="安装完成，点右上角关闭或点下面的按钮", fg="#7bd88f")
                btn.configure(state="normal", text="完成", command=finish, bg="#7bd88f")
                cancel.configure(text="打开目录", command=lambda: os.startfile(target))
                state["done"] = True
                log("install done: " + target)
                if "--auto-finish" in sys.argv:
                    root.after(600, finish)
            ui(fin)
        except Exception as e:
            msg = str(e)
            ui(lambda: (status.configure(text=f"安装失败：{msg}", fg="#ff7b7b"),
                        btn.configure(text="重试"), messagebox.showerror(APP, f"安装失败：\n{msg}")))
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
        if state["running"]:
            return
        target = pathv.get().strip().rstrip("\\")
        if not target:
            return
        drive = os.path.splitdrive(target)[0]
        if drive and not os.path.exists(drive + "\\"):
            messagebox.showerror(APP, f"磁盘 {drive} 不存在。")
            return
        try:
            os.makedirs(target, exist_ok=True)
            probe = os.path.join(target, ".w")
            open(probe, "w").close()
            os.remove(probe)
        except Exception as e:
            messagebox.showerror(APP, f"该目录不可写：\n{e}")
            return
        state["running"] = True
        btn.configure(state="disabled", text="安装中…")
        ent.configure(state="disabled")
        threading.Thread(target=work, args=(target,), daemon=True).start()

    btn.configure(command=start)
    if auto:
        root.after(500, start)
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
    if "--wait-pid" in argv:
        i = argv.index("--wait-pid")
        try:
            old_pid = int(argv[i + 1])
        except Exception:
            old_pid = 0
        if old_pid:
            wait_pid_exit(old_pid, 30)
    if "--uninstall" in argv:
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
