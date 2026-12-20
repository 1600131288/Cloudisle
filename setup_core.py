# -*- coding: utf-8 -*-
"""下载 sing-box 内核到 core/sing-box.exe（GitHub 仓库里不带二进制）"""
import io
import json
import os
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")
TARGET = os.path.join(CORE, "sing-box.exe")
VER = "1.14.9"

PROXY = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""
opener = urllib.request.build_opener()
if PROXY:
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": PROXY, "http": PROXY}))
opener.addheaders = [("User-Agent", "Cloudisle-setup")]


def progress(done, total):
    if total <= 0:
        sys.stdout.write(f"\r{done/1048576:.1f} MB")
    else:
        sys.stdout.write(f"\r{done/1048576:.1f} / {total/1048576:.1f} MB  "
                         f"{done*100//total}%")
    sys.stdout.flush()


def main():
    os.makedirs(CORE, exist_ok=True)
    if os.path.exists(TARGET) and os.path.getsize(TARGET) > 10 * 1048576:
        print(f"内核已存在: {TARGET} ({os.path.getsize(TARGET)/1048576:.1f} MB)")
        ans = input("重新下载？[y/N] ").strip().lower()
        if ans != "y":
            return

    url = (f"https://github.com/SagerNet/sing-box/releases/download/"
           f"v{VER}/sing-box-{VER}-windows-amd64.zip")
    tmp = os.path.join(CORE, "sing-box.zip")
    print("下载:", url)
    try:
        resp = opener.open(url, timeout=60)
        total = int(resp.headers.get("Content-Length") or 0)
        with open(tmp, "wb") as f:
            done = 0
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                progress(done, total)
        print()
    except Exception as e:
        print("\n下载失败:", e)
        print("手动下载地址:", url)
        print(f"解压后把 sing-box.exe 放到 {CORE}")
        return

    with zipfile.ZipFile(tmp) as z:
        name = next(n for n in z.namelist()
                    if n.endswith("sing-box.exe") and "/" in n)
        with z.open(name) as src, open(TARGET, "wb") as dst:
            dst.write(src.read())
    os.remove(tmp)
    print(f"完成: {TARGET} ({os.path.getsize(TARGET)/1048576:.1f} MB)")

    # 自检
    import subprocess
    out = subprocess.run([TARGET, "version"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    print(out.stdout.strip() or out.stderr.strip())


if __name__ == "__main__":
    main()
# Cloudisle v1.9.13
