# -*- coding: utf-8 -*-
"""installer.py: 版本号 1.0.2 + --wait-pid + 覆盖重试"""
import io

P = r"D:\FeiyuAccel\installer.py"
s = io.open(P, encoding="utf-8").read()

if 'VER = "1.0.2"' in s and "--wait-pid" in s:
    print("already patched")
    raise SystemExit(0)


def rep(old, new, label):
    global s
    assert old in s, "MISS: " + label
    s = s.replace(old, new, 1)
    print("ok:", label)


rep('VER = "1.0.1"', 'VER = "1.0.2"', "version")

rep('''def main():
    argv = sys.argv[1:]
    if "--uninstall" in argv:''',
    '''def wait_pid_exit(pid, timeout=30):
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
    if "--uninstall" in argv:''', "wait-pid")

rep('''                for i, it in enumerate(items, 1):
                    z.extract(it, target)''',
    '''                for i, it in enumerate(items, 1):
                    for _try in range(10):
                        try:
                            z.extract(it, target)
                            break
                        except PermissionError:
                            time.sleep(0.7)
                    else:
                        raise PermissionError("文件被占用: " + it.filename)''', "extract retry")

io.open(P, "w", encoding="utf-8", newline="").write(s)
print("WRITTEN", len(s))
