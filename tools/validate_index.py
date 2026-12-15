# -*- coding: utf-8 -*-
"""索引与脚本校验器（风兮）。

用途：PR 时由 CI 自动跑，也可本地手动跑。
    python tools/validate_index.py        只检查
    python tools/validate_index.py --fix  自动回填 sha256

校验内容：
    1. index.json 结构、必填字段、id 唯一
    2. 脚本路径必须是 scripts/<id>/main.py
    3. 脚本存在且以 UTF-8 读取，元信息头齐全（@name/@version/@author/@api/@desc/@entry）
    4. sha256 与文件实际内容一致
    5. 危险调用黑名单（subprocess/socket/ctypes/os.system 等）
"""

import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.json")

ID_RE = re.compile(r"^[a-z0-9_]{2,40}$")
REQUIRED = ("id", "name", "author", "version", "desc", "tags", "file", "sha256")
META_REQUIRED = ("@name", "@version", "@author", "@api", "@desc", "@entry")

# 风兮：市场脚本只能通过宿主 ctx 操作，直接碰系统/网络的调用一律拦下。
DANGEROUS = (
    "subprocess", "socket", "ctypes", "os.system", "os.popen",
    "shutil.rmtree", "os.remove", "__import__", "importlib",
)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_meta(text, sid):
    errs = []
    head = text[:1200]
    for key in META_REQUIRED:
        if key not in head:
            errs.append("%s: 缺少元信息 %s" % (sid, key))
    return errs


def main():
    fix = "--fix" in sys.argv
    if not os.path.isfile(INDEX):
        print("找不到 index.json：%s" % INDEX)
        return 2
    with open(INDEX, "r", encoding="utf-8") as f:
        data = json.load(f)

    items = data.get("scripts")
    if not isinstance(items, list):
        print("index.json 缺少 scripts 数组")
        return 2

    errs = []
    seen = set()
    for it in items:
        if not isinstance(it, dict):
            errs.append("存在非对象条目")
            continue
        sid = str(it.get("id") or "")
        for key in REQUIRED:
            if key == "sha256" and fix:
                continue  # 允许留空交给 --fix 回填
            if key not in it or it[key] in ("", None):
                errs.append("%s: 缺少字段 %s" % (sid or "?", key))
        if not ID_RE.match(sid):
            errs.append("%s: id 只能是小写字母/数字/下划线，长度 2~40" % sid)
            continue
        if sid in seen:
            errs.append("%s: id 重复" % sid)
        seen.add(sid)
        if not isinstance(it.get("tags"), list) or not it.get("tags"):
            errs.append("%s: tags 必须是非空数组" % sid)

        want = "scripts/%s/main.py" % sid
        if str(it.get("file") or "").replace("\\", "/") != want:
            errs.append("%s: file 必须是 %s" % (sid, want))
            continue
        path = os.path.join(ROOT, *want.split("/"))
        if not os.path.isfile(path):
            errs.append("%s: 文件不存在 %s" % (sid, want))
            continue

        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except Exception as e:
            errs.append("%s: 读取失败 %s" % (sid, e))
            continue

        errs.extend(check_meta(text, sid))
        for bad in DANGEROUS:
            if bad in text:
                errs.append("%s: 含被禁止的调用 %s" % (sid, bad))

        real = sha256_of(path)
        if str(it.get("sha256") or "").lower() != real:
            if fix:
                it["sha256"] = real
                print("[fix] %s -> %s" % (sid, real))
            else:
                errs.append("%s: sha256 不匹配（实际 %s）" % (sid, real))

    if fix:
        with open(INDEX, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("[fix] 已写回 index.json")

    if errs:
        print("校验失败（%d 项）：" % len(errs))
        for e in errs:
            print("  - " + e)
        return 1
    print("校验通过：%d 个脚本" % len(items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
