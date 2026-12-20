# -*- coding: utf-8 -*-
"""把 dist/Cloudisle 打成 payload.zip 供安装器内嵌"""
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "dist", "Cloudisle")
OUT = os.path.join(HERE, "payload.zip")
SKIP_DIRS = {"__pycache__"}
SKIP_FILES = {"settings.json", "cache.db"}
# 额外带进安装包的运行期目录（内核等）
EXTRA = [("core", os.path.join(HERE, "core")),
         ("data/rule_set", os.path.join(HERE, "data", "rule_set"))]
# 额外单文件（节点快照，装完即有节点可用）
EXTRA_FILES = [("data/nodes.json", os.path.join(HERE, "data", "nodes.json"))]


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
        for prefix, folder in EXTRA:
            if not os.path.isdir(folder):
                continue
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for f in files:
                    if f in SKIP_FILES:
                        continue
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, folder).replace("\\", "/")
                    z.write(full, prefix + "/" + rel)
                    n += 1
                    total += os.path.getsize(full)
        for arc, src in EXTRA_FILES:
            if not os.path.isfile(src):
                print("skip missing", src)
                continue
            z.write(src, arc)
            n += 1
            total += os.path.getsize(src)
    print(f"files={n} raw={total/1048576:.1f}MB zip={os.path.getsize(OUT)/1048576:.1f}MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
# Cloudisle v1.9.13
