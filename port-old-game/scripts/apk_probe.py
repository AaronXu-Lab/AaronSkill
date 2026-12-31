#!/usr/bin/env python3
"""Offline APK inventory and single-APK release checks. Python 3.10+ stdlib."""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

MIB = 1 << 20
MACHINES = {
    40: ("ARM", 32),
    183: ("AArch64", 64),
    3: ("x86", 32),
    62: ("x86_64", 64),
    243: ("RISC-V", 64),
}
ABI = {"armeabi": 40, "armeabi-v7a": 40, "arm64-v8a": 183, "x86": 3, "x86_64": 62, "riscv64": 243}
DEX = re.compile(r"classes(?:\d+)?\.dex$")
LIB = re.compile(r"lib/([^/]+)/([^/]+\.so)$")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for data in iter(lambda: src.read(MIB), b""):
            h.update(data)
    return h.hexdigest()


def names_checked(archive):
    seen = set()
    for item in archive.infolist():
        name = item.filename
        if (
            name in seen
            or name.startswith(("/", "\\"))
            or "\\" in name
            or ".." in PurePosixPath(name).parts
            or re.match(r"^[A-Za-z]:", name)
            or any(not c.isprintable() for c in name)
            or item.orig_filename != name
        ):
            raise ValueError(f"条目路径异常或重复，停止分析 {name!r}")
        seen.add(name)
    return sorted(seen)


def elf(archive, name):
    """Check real ELF class, architecture and PT_LOAD. Never load the library."""
    item = archive.getinfo(name)
    result = {"path": name, "bytes": item.file_size, "stored": item.compress_type == 0}
    folder = LIB.fullmatch(name)
    if folder:
        result["abi"] = folder[1]
    with archive.open(item) as stream:
        header = stream.read(64)
        if len(header) < 52 or header[:4] != b"\x7fELF" or header[4] not in (1, 2) or header[5] != 1:
            return dict(result, error="非 Android 小端 ELF 或文件截断")
        bits = 32 if header[4] == 1 else 64
        if bits == 64 and len(header) < 64:
            return dict(result, error="ELF64 头截断")
        machine = struct.unpack_from("<H", header, 18)[0]
        label, expected = MACHINES.get(machine, (str(machine), None))
        result.update(arch=label, bits=bits)
        if bits != expected or (folder and ABI.get(folder[1]) != machine):
            return dict(result, error="ELF 架构、位数或 ABI 目录不匹配，或架构未识别")
        if folder and struct.unpack_from("<H", header, 16)[0] != 3:
            return dict(result, error="原生库不是 ET_DYN 共享对象")
        if bits == 64:
            offset = struct.unpack_from("<Q", header, 32)[0]
            stride, count = struct.unpack_from("<HH", header, 54)
            fmt = "<II6Q"
        else:
            offset = struct.unpack_from("<I", header, 28)[0]
            stride, count = struct.unpack_from("<HH", header, 42)
            fmt = "<8I"
        end = offset + stride * count
        if not count or stride < struct.calcsize(fmt) or end > min(item.file_size, 2 * MIB):
            return dict(result, error="ELF 程序头缺失、异常或过大，需人工核对")
        data = header + stream.read(max(0, end - len(header)))
    if len(data) < end:
        return dict(result, error="程序头截断")
    alignments = []
    for i in range(count):
        fields = struct.unpack_from(fmt, data, offset + i * stride)
        if fields[0] != 1:
            continue
        pos, va, _, size, memsz = fields[2:7] if bits == 64 else fields[1:6]
        alignment = fields[-1]
        if (
            pos + size > item.file_size
            or memsz < size
            or (alignment > 1 and (alignment & (alignment - 1) or (pos - va) % alignment))
        ):
            return dict(result, error="PT_LOAD 范围或对齐异常")
        alignments.append(alignment)
    if not alignments:
        return dict(result, error="缺少 PT_LOAD")
    return dict(result, min_load_align=min(alignments), aligned_16k=min(alignments) >= 16384)


def engine_names(archive, libraries):
    """Look for recognisable strings, bounded even for huge compressed libraries."""
    markers = {
        "Cocos2d-x": (b"Java_org_cocos2dx_", b"_ZN7cocos2d"),
        "Unity": (b"Java_com_unity3d_player_", b"UnityPlayerActivity"),
        "Unreal": (b"Java_com_epicgames_ue4_", b"Java_com_epicgames_unreal_"),
        "Godot": (b"Java_org_godotengine_",),
    }
    budget = 32 * MIB
    for lib in libraries:
        if budget <= 0:
            break
        if lib.get("error"):
            continue
        with archive.open(lib["path"]) as src:
            buf = src.read(min(4 * MIB, budget))
        budget -= len(buf)
        for label, patterns in markers.items():
            if any(p in buf for p in patterns):
                yield label + " (symbol hint in " + lib["path"] + ")"


def tool_paths():
    env = os.environ.copy()
    root = Path(
        env.get("ANDROID_HOME")
        or env.get("ANDROID_SDK_ROOT")
        or (Path.home() / ("Library/Android/sdk" if sys.platform == "darwin" else "Android/Sdk"))
    )
    versions = [p for p in (root / "build-tools").glob("*") if re.fullmatch(r"\d+(\.\d+)*", p.name)]
    versions.sort(key=lambda p: tuple(int(i) for i in p.name.split(".")), reverse=True)
    if env.get("ANDROID_BUILD_TOOLS"):
        versions.insert(0, Path(env["ANDROID_BUILD_TOOLS"]))
    jbr = Path("/Applications/Android Studio.app/Contents/jbr/Contents/Home")
    if not env.get("JAVA_HOME") and (jbr / "bin/java").exists():
        env["JAVA_HOME"] = str(jbr)
    if env.get("JAVA_HOME"):
        env["PATH"] = str(Path(env["JAVA_HOME"]) / "bin") + os.pathsep + env.get("PATH", "")
    executables = {}
    for name in ("aapt2", "apksigner", "zipalign"):
        file = next((p / name for p in versions if (p / name).is_file()), None)
        executables[name] = str(file.resolve()) if file else shutil.which(name)
    return executables, env


def sdk(path, names):
    tools, env = tool_paths()
    meta = {"issues": []}

    def run(tool, *args):
        if not tools.get(tool):
            meta["issues"].append("缺少 " + tool)
            return None
        try:
            result = subprocess.run(
                [tools[tool], *args, str(path)],
                env=env,
                check=False,
                capture_output=True,
                timeout=60,
                text=True,
                errors="replace",
            )
        except (subprocess.TimeoutExpired, OSError) as err:
            meta["issues"].append(tool + " 未完成 " + str(err)[:160])
            return None
        if result.returncode:
            lines = (result.stderr or result.stdout).strip().splitlines()
            reason = " ".join(s for s in lines if not s.startswith("WARNING:"))[:240]
            if tool == "zipalign":
                bad = [s.strip() for s in result.stdout.splitlines() if "(BAD" in s]
                if bad:
                    native = sum(".so (BAD" in s for s in bad)
                    meta["zipalign_errors"] = {
                        "shared_libs": native,
                        "other_entries": len(bad) - native,
                        "examples": bad[:3],
                    }
                    reason = f"{native} 个 .so 和 {len(bad) - native} 个普通 ZIP 条目未对齐，ELF 另查"
            meta["issues"].append(tool + " 检查失败 " + reason)
            return None
        return result.stdout

    badging = run("aapt2", "dump", "badging")
    if badging:

        def get(pattern, s=badging):
            m = re.search(pattern, s, re.MULTILINE)
            return m[1] if m else None

        def number(pattern):
            value = get(pattern)
            return int(value) if value and value.isdigit() else None

        meta["package"] = get(r"^package: name='([^']+)'")
        meta["split"] = get(r"^package: .*?\bsplit='([^']+)'")
        code = number(r"^package: .*?\bversionCode='(\d+)'")
        major = number(r"^package: .*?\bversionCodeMajor='(\d+)'") or 0
        meta["version_code"] = (major << 32) + code if code is not None else None
        meta["version_name"] = get(r"^package: .*?\bversionName='([^']*)'")
        meta["min_sdk"] = get(r"^(?:minSdkVersion|sdkVersion):'([^']+)'")
        meta["target_sdk"] = get(r"^targetSdkVersion:'([^']+)'")
        meta["effective_target_sdk"] = meta["target_sdk"] or meta["min_sdk"] or "1"
        meta["launcher"] = get(r"^launchable-activity: name='([^']+)'")
        meta["application_label"] = get(r"^application-label:'(.*)'")
        meta["launcher_label"] = (
            get(r"^launchable-activity: .*?label='([^']+)'") or meta["application_label"]
        )
        implied = set(re.findall(r"^uses-implied-permission: name='([^']+)'", badging, re.MULTILINE))
        reported = set(re.findall(r"^uses-permission[^:]*: name='([^']+)'", badging, re.MULTILINE))
        meta["permissions"] = sorted(reported - implied)
        meta["implied_permissions"] = sorted(implied)
        meta["debuggable"] = bool(re.search("^application-debuggable", badging, re.MULTILINE))
        icon = get(r"^launchable-activity: .*?\bicon='([^']+)'") or get(
            r"^application: .*?\bicon='([^']+)'"
        )
        meta["icon"] = icon
        if icon and icon in names and icon.endswith(".xml"):
            tree = run("aapt2", "dump", "xmltree", "--file", icon) or ""
            meta["icon_elements"] = sorted(set(re.findall(r"^\s*E: ([\w-]+)", tree, re.MULTILINE)))
    sig = run("apksigner", "verify", "--verbose", "--print-certs")
    if sig:
        meta["certs_sha256"] = sorted(
            {
                v.lower()
                for v in re.findall(
                    r"^.*?certificate SHA-256 digest:\s*([0-9a-fA-F]{64})\s*$", sig, re.MULTILINE
                )
            }
        )
        meta["verified_schemes"] = re.findall(
            r"^Verified using (v[\d.]+) .*?: true", sig, re.MULTILINE
        )
        meta["debug_dn_hint"] = bool(re.search(r"certificate DN:.*Android Debug", sig, re.IGNORECASE))
    meta["zipalign_ok"] = run("zipalign", "-c", "-P", "16", "-v", "4") is not None
    return meta


def inspect(path, basic, release):
    data = {"file": path.name, "sha256": digest(path), "bytes": path.stat().st_size}
    with ZipFile(path) as archive:
        names = names_checked(archive)
        data["manifest"] = "AndroidManifest.xml" in names
        data["dex"] = [n for n in names if DEX.fullmatch(n)]
        data["packages"] = [
            n for n in names if n.lower().endswith((".apk", ".obb", ".apks", ".xapk"))
        ]
        data["native"] = [elf(archive, n) for n in names if n.lower().endswith(".so")]
        data["abi"] = sorted({m[1] for n in names if (m := LIB.fullmatch(n))})
        data["assets"] = sum(n.startswith("assets/") and not n.endswith("/") for n in names)
        data["engine_hints"] = [
            n
            for n in names
            if n.endswith(
                (
                    "libunity.so",
                    "libil2cpp.so",
                    "libcocos2dcpp.so",
                    "libUE4.so",
                    "libUnreal.so",
                    "libgodot_android.so",
                    "global-metadata.dat",
                    "Assembly-CSharp.dll",
                )
            )
        ][:25]
        data["engine_hints"].extend(engine_names(archive, data["native"]))
        data["other_code_hints"] = [
            n for n in names if n.lower().endswith((".dex", ".jar", ".exe")) and not DEX.fullmatch(n)
        ][:40]
        if release:
            if sum(x.file_size for x in archive.infolist()) > 2 * 1024 * MIB:
                raise ValueError("条目解压合计超过 2 GiB，请用项目专门的校验流程")
            corrupt = archive.testzip()
            if corrupt:
                raise ValueError("ZIP 校验失败 " + repr(corrupt))
    meta = data["android"] = sdk(path, names) if data["manifest"] and not basic else {}
    if not data["manifest"]:
        route = "无根清单。检查拆分包、外层容器和额外数据文件"
    elif meta.get("split"):
        route = "拆分包。找同一版本的 base 及所需 ABI 和资源 split 一起判断"
    elif not data["abi"]:
        route = "无标准 lib 目录。检查是否为外壳、缺失 split、动态解包或纯 Java"
    elif "arm64-v8a" not in data["abi"]:
        route = "缺少标准 ARM64 库。区分必需引擎与可移除的旧附属组件"
    else:
        route = "有 ARM64 目录。核对实际 ELF、依赖闭包、入口和运行结果"
    data["route"] = route
    notes = data["review"] = []
    if data["packages"]:
        notes.append("逐项辨认游戏主体、数据、支付或分发组件，勿安装未确认的内嵌包")
    if data["other_code_hints"] or any("abi" not in lib for lib in data["native"]):
        notes.append("标准路径之外还有代码或工具，检查加载与解包路径")
    if meta.get("debug_dn_hint"):
        notes.append("证书名含 Android Debug，来源需另核")
    if meta and not meta.get("target_sdk"):
        notes.append("未读到显式 targetSdk，核对清单和目标系统安装限制")
    target = meta.get("effective_target_sdk", "")
    if target.isdecimal() and int(target) < 24:
        notes.append("targetSdk 低于 24，Android 15 全新安装会受限，另查具体设备")
    if meta.get("launcher"):
        elements = set(meta.get("icon_elements", []))
        if not {"adaptive-icon", "foreground", "background"}.issubset(elements):
            notes.append("当前选中图标未确认自适应前背景，检查别名及 API 26 资源")
        if "monochrome" not in elements:
            notes.append("当前选中图标未见单色层，检查 API 33 图标及主题预览")
    if any(
        re.search(r"SMS|CONTACTS|PHONE_STATE|INSTALL_PACKAGES|LOCATION", p)
        for p in meta.get("permissions", [])
    ):
        notes.append("存在敏感权限线索，核对调用点、触发条件和附属 SDK")
    if "arm64-v8a" in data["abi"]:
        available = {
            Path(lib["path"]).name for lib in data["native"] if lib.get("abi") == "arm64-v8a"
        }
        only32 = {
            Path(lib["path"]).name
            for lib in data["native"]
            if lib.get("abi") in ("armeabi", "armeabi-v7a")
        } - available
        if only32:
            notes.append("仅见同名 32 位 ARM 库，核对用途 " + ", ".join(sorted(only32)))
    return data


def selected(path, entry, basic):
    with ZipFile(path) as archive, tempfile.TemporaryDirectory(prefix="game-probe-") as tmp:
        if entry not in names_checked(archive) or not entry.lower().endswith(".apk"):
            raise ValueError("--entry 需要上一步列出的完整 APK 条目名")
        info = archive.getinfo(entry)
        if info.file_size > 512 * MIB or info.flag_bits & 1:
            raise ValueError("内包超过 512 MiB 或已加密，停止自动提取")
        dest = Path(tmp) / "selected.apk"
        with archive.open(info) as src, dest.open("xb") as target:
            shutil.copyfileobj(src, target, MIB)
        result = inspect(dest, basic, False)
        result.update(file=entry, container=path.name, container_sha256=digest(path))
        return result


def gate(data, previous):
    meta = data["android"]
    errors = data["blockers"] = list(meta.get("issues", []))
    if not meta.get("package") or meta.get("version_code") is None or not meta.get("launcher"):
        errors.append("未确认可启动的独立游戏 APK、包名或版本号")
    if meta.get("split"):
        errors.append("当前文件是拆分组件，不能按独立 APK 验收")
    if not meta.get("certs_sha256") or not meta.get("zipalign_ok"):
        errors.append("签名指纹或 ZIP 对齐未核实")
    if meta.get("debuggable"):
        errors.append("发布包保留了 debuggable")
    for lib in data["native"]:
        if "abi" in lib and lib.get("error"):
            errors.append(lib["path"] + " " + lib["error"])
        elif lib.get("abi") == "arm64-v8a" and not lib.get("aligned_16k"):
            errors.append(lib["path"] + " 不满足 16 KB PT_LOAD 对齐")
    if data["abi"] and "arm64-v8a" not in data["abi"]:
        errors.append("有原生库但无 arm64-v8a，无法确认满足纯 ARM64 目标")
    if previous is not None:
        old = previous["android"]
        data["previous"] = {
            k: old.get(k) for k in ("package", "version_code", "launcher_label", "certs_sha256")
        }
        if not old.get("package") or old["package"] != meta.get("package"):
            errors.append("升级基线包名不同或缺失")
        if not old.get("certs_sha256") or old["certs_sha256"] != meta.get("certs_sha256"):
            errors.append("签名指纹不同或未验证，密钥轮换需单独核对签名谱系")
        code, prev = meta.get("version_code"), old.get("version_code")
        if code is None or prev is None or code <= prev:
            errors.append("待交付版本号未递增或无法确认")
        if old.get("launcher_label") != meta.get("launcher_label"):
            data["review"].append("默认桌面名称变化，核实原名、别名和不同语言的值")
        added = set(meta.get("permissions", [])) - set(old.get("permissions", []))
        if added:
            data["review"].append("权限增加 " + ", ".join(sorted(added)))


def show(data):
    print("文件", data["file"], " SHA-256", data["sha256"])
    if "container_sha256" in data:
        print("外包", data["container"], data["container_sha256"])
    print("分流", data["route"])
    print(
        "DEX", len(data["dex"]), " assets", data["assets"], " ABI", ", ".join(data["abi"]) or "未发现"
    )
    for field in ("packages", "engine_hints", "other_code_hints"):
        if data[field]:
            print(field, json.dumps(data[field], ensure_ascii=False))
    for lib in data["native"]:
        print(
            lib["path"],
            lib.get("arch", "?"),
            lib.get("error")
            or f"{lib['bits']} bit, min PT_LOAD={lib['min_load_align']}, stored={lib['stored']}",
        )
    if data["android"]:
        for key, value in data["android"].items():
            if value is not None and value != []:
                print(key, json.dumps(value, ensure_ascii=False))
    for line in data["review"]:
        print("待核对", line)
    if "previous" in data:
        print("升级基线", json.dumps(data["previous"], ensure_ascii=False))
    if "blockers" in data:
        print("静态检查", "未通过" if data["blockers"] else "指定检查项通过，仍需实测")
        for issue in data["blockers"]:
            print("  -", issue)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--entry", help="只读核对指定的内嵌 APK")
    parser.add_argument("--basic", action="store_true", help="仅 ZIP 与 ELF，不调用 SDK")
    parser.add_argument("--release", action="store_true", help="检查独立发布包，有阻断项时返回 1")
    parser.add_argument("--previous", type=Path, help="比对同一更新链的前版，隐含 --release")
    parser.add_argument("--json", action="store_true", help="输出结构化结果")
    args = parser.parse_args()
    release = args.release or args.previous is not None
    if release and (args.basic or args.entry):
        parser.error("发布检查需要独立 APK 与 SDK，不能搭配 --entry 或 --basic")
    try:
        path = args.apk.resolve(strict=True)
        result = (
            selected(path, args.entry, args.basic)
            if args.entry
            else inspect(path, args.basic, release)
        )
        if release:
            prior = (
                inspect(args.previous.resolve(strict=True), False, False) if args.previous else None
            )
            gate(result, prior)
    except (BadZipFile, OSError, ValueError, RuntimeError, EOFError, struct.error, zlib.error) as exc:
        print("检查中止", repr(str(exc))[:300], file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        show(result)
    return int(bool(result.get("blockers")))


if __name__ == "__main__":
    sys.exit(main())
