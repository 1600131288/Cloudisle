# -*- coding: utf-8 -*-
"""把 dist/FeiyuAccel 打成 payload.zip 供安装器内嵌"""
import os
import sys
import zipfile

SRC = r"D:\FeiyuAccel\dist\FeiyuAccel"
OUT = r"D:\FeiyuAccel\payload.zip"
SKIP_DIRS = {"__pycache__"}
SKIP_FILES = {"settings.json", "cache.db"}


def main():
    if not os.path.isdir(SRC):
        print("missing", SRC)
        return 1
    if os.path.exists(OUT):
        os.remove(OUT)
    n = 0
    total = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for root, dirs, files in os.walk(SRC):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                if f in SKIP_FILES or f.endswith((".log", ".pyc")):
                    continue
                full = os.path.join(root, f)
                rel = os.path.relpath(full, SRC).replace("\\", "/")
                z.write(full, rel)
                n += 1
                total += os.path.getsize(full)
    print(f"files={n} raw={total/1048576:.1f}MB zip={os.path.getsize(OUT)/1048576:.1f}MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
