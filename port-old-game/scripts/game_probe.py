#!/usr/bin/env python3
"""Inventory local Flash and Android inputs or verify a relative-path hash manifest."""

import argparse
import hashlib
import json
import lzma
import os
import re
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile, is_zipfile

import apk_probe

LIMIT = 128 * apk_probe.MIB
SWF = (b"FWS", b"CWS", b"ZWS")


def unpack_swf(raw):
    """Bound both input and output. The first eight bytes are always uncompressed."""
    if len(raw) > LIMIT:
        raise ValueError("SWF 过大，请使用项目的分段检查工具")
    magic, version, declared = struct.unpack_from("<3sBI", raw)
    if magic not in SWF or not 8 < declared <= LIMIT:
        raise ValueError("SWF 声明长度无效或超过 128 MiB")
    expected = declared - 8
    if magic == b"FWS":
        data = raw[8:]
    elif magic == b"CWS":
        decoder = zlib.decompressobj()
        data = decoder.decompress(raw[8:], expected + 1)
        if not decoder.eof or decoder.unused_data:
            raise ValueError("CWS 压缩流不完整、有尾部数据或长度超出声明")
    else:
        if len(raw) < 17 or struct.unpack_from("<I", raw, 8)[0] not in (
            len(raw) - 12,
            len(raw) - 17,
        ):
            raise ValueError("ZWS 压缩长度不一致")
        # SWF supplies the five LZMA property bytes but omits the .lzma size field.
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE, memlimit=LIMIT)
        stream = raw[12:17] + struct.pack("<Q", expected) + raw[17:]
        data = decoder.decompress(stream, max_length=expected + 1)
        if not decoder.eof or decoder.unused_data:
            raise ValueError("ZWS 流与声明长度不一致")
    if len(data) != expected:
        raise ValueError("SWF 实际长度与声明不符")
    return magic.decode(), version, data


def flash(raw):
    signature, version, body = unpack_swf(raw)
    bits = body[0] >> 3
    size = (5 + 4 * bits + 7) // 8
    if bits == 0 or len(body) < size + 4:
        raise ValueError("SWF 舞台或帧头截断")
    packed = int.from_bytes(body[:size], "big")
    rect = []
    for i in range(1, 5):
        word = (packed >> (8 * size - 5 - i * bits)) & ((1 << bits) - 1)
        rect.append(word - (1 << bits) if word & (1 << (bits - 1)) else word)
    xmin, xmax, ymin, ymax = rect
    rate, frames = struct.unpack_from("<HH", body, size)
    start = size + 4
    tags = Counter()
    notes = []
    while start < len(body):
        header = struct.unpack_from("<H", body, start)[0]
        code, length = header >> 6, header & 63
        start += 2
        if length == 63:
            length = struct.unpack_from("<I", body, start)[0]
            start += 4
        start += length
        if start > len(body):
            raise ValueError(f"SWF 标签 {code} 超出数据边界")
        tags[code] += 1
        if code == 0:
            if start != len(body) or length:
                notes.append("End 标签或其后仍有数据，需单独核实")
            break
    if not tags[0] or tags[1] != frames:
        notes.append("核对 End 标签与主时间轴实际帧数")
    if not rate or xmin >= xmax or ymin >= ymax:
        notes.append("帧率或舞台尺寸异常，检查是否为资源文件")
    actions = []
    if tags[12] or tags[59]:
        actions.append("AVM1")
    if tags[72] or tags[82]:
        actions.append("AVM2")
    return {
        "kind": "swf",
        "compression": signature,
        "version": version,
        "rect_twips": rect,
        "stage": [(xmax - xmin) / 20, (ymax - ymin) / 20],
        "frameRate": rate / 256,
        "frameCount": frames,
        "top_level_tags": dict(sorted(tags.items())),
        "action_hints": actions,
        "review": notes,
    }


def inventory(path, selected):
    with path.open("rb") as f:
        signature = f.read(3)
    if signature in SWF and not selected:
        with path.open("rb") as f:
            raw = f.read(LIMIT + 1)
        return {**flash(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    if is_zipfile(path):
        with ZipFile(path) as archive:
            names = apk_probe.names_checked(archive)
            movies = [n for n in names if n.lower().endswith(".swf")]
            nested = {}
            for entry in selected:
                if entry not in names or entry in nested:
                    raise ValueError(f"包内路径不存在或重复 {entry!r}")
                info = archive.getinfo(entry)
                if info.flag_bits & 1 or info.file_size > LIMIT or info.is_dir():
                    raise ValueError("只支持未加密、大小不超过 128 MiB 的内层 SWF 文件")
                with archive.open(info) as src:
                    raw = src.read(LIMIT + 1)
                nested[entry] = {
                    **flash(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "bytes": len(raw),
                }
                del raw
        resources = {"swf_entries": movies}
        if nested:
            resources["inspected_swfs"] = nested
        if "AndroidManifest.xml" in names:
            data = apk_probe.inspect(path, basic=True, release=False)
            return {
                "kind": "apk",
                "sha256": data["sha256"],
                "abi": data["abi"],
                "native": data["native"],
                "packages": data["packages"],
                **resources,
                "review": [data["route"], *data["review"]],
            }
        result = {
            "kind": "archive",
            "packages": [
                n for n in names if n.lower().endswith((".apk", ".apks", ".xapk", ".obb"))
            ],
            **resources,
        }
    else:
        if selected:
            raise ValueError("--swf-entry 需要一个 APK 或 ZIP 容器")
        result = {"kind": "unidentified"}
    return {**result, "sha256": apk_probe.digest(path)}


def local_path(root, value):
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or ":" in value
        or not value.isprintable()
    ):
        raise ValueError("清单路径必须是相对路径")
    name = PurePosixPath(value)
    if name.is_absolute() or not name.parts or ".." in name.parts or value != name.as_posix():
        raise ValueError("清单路径必须是规范的相对路径")
    path = root
    for part in name.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("清单不得沿符号链接读取其他文件")
    return path


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"清单中有重复的键 {key!r}")
        result[key] = value
    return result


def verify(manifest):
    spec = json.loads(manifest.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    files = spec.get("files") if isinstance(spec, dict) else None
    if not isinstance(files, list) or not files:
        raise ValueError("清单需要非空 files 数组")
    checked = {}
    for row in files:
        if not isinstance(row, dict):
            raise TypeError("files 每项需包含 path 和 sha256")
        rel, digest = row.get("path"), row.get("sha256")
        path = local_path(manifest.parent, rel)
        if (
            rel in checked
            or not isinstance(digest, str)
            or not re.fullmatch("[a-fA-F0-9]{64}", digest)
        ):
            raise ValueError("重复路径或缺少有效的 SHA-256")
        checked[rel] = (path, digest.lower())
    missing, changed = [], []
    for rel, (path, digest) in checked.items():
        if not path.is_file():
            missing.append(rel)
        elif apk_probe.digest(path) != digest:
            changed.append(rel)
    return {
        "ok": not (missing or changed),
        "listed": len(files),
        "missing": missing,
        "changed": changed,
    }


def main():
    cli = argparse.ArgumentParser(
        description="只读盘点 SWF / APK 或验证清单。无需 SDK，不执行游戏。"
    )
    cli.add_argument("inputs", type=Path, nargs="*", help="指定原件，输出相对于共同父目录的路径")
    cli.add_argument("--verify", type=Path, help="仅复核清单所在目录下列明的原件")
    cli.add_argument(
        "--swf-entry",
        action="append",
        default=[],
        metavar="PATH",
        help="只读核对容器中的指定 SWF 路径，可重复",
    )
    args = cli.parse_args()
    if args.swf_entry and len(args.inputs) != 1:
        cli.error("--swf-entry 只能搭配一个原件使用")
    if bool(args.inputs) == bool(args.verify):
        cli.error("传入原件，或单独使用 --verify MANIFEST")
    try:
        if args.verify:
            report = verify(args.verify.resolve(strict=True))
        else:
            paths = [p.resolve(strict=True) for p in args.inputs]
            if len(set(paths)) != len(paths) or any(not p.is_file() for p in paths):
                raise ValueError("需提供互不重复的普通文件")
            root = Path(os.path.commonpath([p.parent for p in paths]))
            rows = []
            for p in paths:
                rel = p.relative_to(root).as_posix()
                local_path(root, rel)
                rows.append(
                    {"path": rel, "bytes": p.stat().st_size, **inventory(p, args.swf_entry)}
                )
            report = {"files": rows}
    except (
        OSError,
        TypeError,
        ValueError,
        EOFError,
        OverflowError,
        RecursionError,
        RuntimeError,
        BadZipFile,
        struct.error,
        zlib.error,
        lzma.LZMAError,
    ) as exc:
        cli.error(str(exc)[:400])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
