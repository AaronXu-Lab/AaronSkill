#!/usr/bin/env python3
"""Read-only audit of an original, untrimmed sprite sheet and its packed replacement."""

import argparse
import json
import math
import sys
from pathlib import Path


def unique(pairs):
    out = {}
    for key, value in pairs:
        if not key.strip() or key in out:
            raise ValueError(f"空或重复的键 {key!r}")
        out[key] = value
    return out


def coords(values, n):
    if (
        not isinstance(values, list)
        or len(values) != n
        or not all(type(v) is int and v >= 0 for v in values)
    ):
        raise ValueError(f"需要 {n} 个非负整数")
    return values


def bounds(canvas, values):
    x, y, w, h = coords(values, 4)
    if not w or not h or x + w > canvas.width or y + h > canvas.height:
        raise ValueError(f"矩形超出图集或为空 {values}")
    return x, y, x + w, y + h


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def transparent_border(image, box, gap):
    x, y, r, b = box
    if min(x, y, image.width - r, image.height - b) < gap:
        return False
    strips = [
        (x - gap, y - gap, r + gap, y),
        (x - gap, b, r + gap, b + gap),
        (x - gap, y, x, b),
        (r, y, r + gap, b),
    ]
    return all(image.crop(rect).getchannel("A").getbbox() is None for rect in strips)


def measure(image, k=1, ox=0, oy=0):
    alpha = image.getchannel("A")
    area = alpha.getbbox()
    if area is None:
        raise ValueError("图块完全透明")
    buf = alpha.tobytes()
    w, h = image.size
    total = sum(buf)
    mx = sum(x * sum(buf[x::w]) for x in range(w))
    my = sum(y * sum(buf[y * w : (y + 1) * w]) for y in range(h))
    return (total / (k * k), (mx / total + 0.5) / k + ox, (my / total + 0.5) / k + oy, area)


def same_ink(a, b):
    # Ignore hidden colors where both images are fully transparent.
    if a.size != b.size:
        return False
    original, candidate = a.tobytes(), b.tobytes()
    if original == candidate:
        return True
    return all(
        original[i : i + 4] == candidate[i : i + 4]
        for i in range(0, len(original), 4)
        if original[i + 3] or candidate[i + 3]
    )


def unused_ink(image, entries):
    """Count visible pixels outside all valid candidate rectangles on a complete page."""
    width = image.width
    mask = bytearray(image.getchannel("A").tobytes())
    valid = 0
    for entry in entries:
        try:
            x, y, right, bottom = bounds(
                image, entry.get("rect") if isinstance(entry, dict) else None
            )
        except ValueError:
            continue
        valid += 1
        empty = bytes(right - x)
        for row in range(y, bottom):
            start = row * width + x
            mask[start : start + len(empty)] = empty
    count = len(mask) - mask.count(0)
    bbox = None
    if count:
        left, top, right, bottom = width, image.height, 0, 0
        for row in range(image.height):
            line = mask[row * width : (row + 1) * width]
            if line.count(0) == width:
                continue
            left = min(left, width - len(line.lstrip(b"\0")))
            right = max(right, len(line.rstrip(b"\0")))
            top = min(top, row)
            bottom = row + 1
        bbox = [left, top, right - left, bottom - top]
    return {"pixels": count, "bbox_xywh": bbox, "valid_rects": valid}


def inspect(before, after, original, replacement, args, placed):
    if not isinstance(replacement, dict) or set(replacement) - {"rect", "scale", "offset", "exact"}:
        raise ValueError("候选需使用 rect、scale、可选的 offset 与 exact")
    a_box = bounds(before, original)
    b_box = bounds(after, replacement.get("rect"))
    k, exact = replacement.get("scale"), replacement.get("exact", False)
    dx, dy = coords(replacement.get("offset", [0, 0]), 2)
    if type(k) is not int or k < 1 or type(exact) is not bool or (exact and k != 1):
        raise ValueError("scale 需为正整数，exact 为布尔值且仅用于 1 倍")
    _, _, w, h = original
    _, _, pw, ph = replacement["rect"]
    if pw % k or ph % k or dx + pw // k > w or dy + ph // k > h:
        raise ValueError("还原后越过原尺寸或采样倍率不整除")
    source, result = before.crop(a_box), after.crop(b_box)
    total, x0, y0, original_bbox = measure(source)
    left, top, right, bottom = original_bbox
    ink, x1, y1, candidate_bbox = measure(result, k, dx, dy)
    drift = 100 * math.hypot(x1 - x0, y1 - y0) / math.hypot(right - left, bottom - top)
    ratio = ink / total
    problems = []
    if left < dx or top < dy or right > dx + pw // k or bottom > dy + ph // k:
        problems.append("新矩形无法容纳原图全部可见内容")
    if exact:
        shift_x = candidate_bbox[0] + dx - left
        shift_y = candidate_bbox[1] + dy - top
        if not same_ink(source.crop(original_bbox), result.crop(candidate_bbox)):
            problems.append("原样保留的可见像素发生变化")
        elif shift_x or shift_y:
            problems.append(f"可见像素内容一致但位置偏移 dx={shift_x}, dy={shift_y}")
    elif k < args.min_scale:
        problems.append("倍率不足")
    if args.gutter and not transparent_border(after, b_box, args.gutter):
        problems.append("透明隔离带不足或有邻图渗入")
    for key, box in placed.items():
        if overlap(box, b_box):
            problems.append(f"新矩形与 {key} 重叠")
            break
    if args.max_drift is not None and drift > args.max_drift:
        problems.append("重心偏移超过约定")
    if args.ink_range and not args.ink_range[0] <= ratio <= args.ink_range[1]:
        problems.append("透明度加权面积超出约定")
    return b_box, {
        "scale": k,
        "exact": exact,
        "drift_pct": round(drift, 5),
        "ink_ratio": round(ratio, 6),
        "issues": problems,
    }


def audit(args, image_module):
    table = json.loads(args.manifest.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(table, dict) or set(table) != {"original", "candidate"}:
        raise ValueError("清单必须包含 original 与 candidate 两张索引表")
    old, new = table["original"], table["candidate"]
    if not isinstance(old, dict) or not old or not isinstance(new, dict):
        raise ValueError("索引必须为以 ID 为键的对象，原图索引不能为空")

    def decode(path):
        with image_module.open(path, formats=("PNG", "WEBP")) as image:
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("请使用单帧 PNG 或 WebP 图集")
            return image.convert("RGBA")

    before, after = decode(args.before), decode(args.after)
    results, flags, placed = {}, {}, {}
    for name in old:
        if name not in new:
            continue
        try:
            box, row = inspect(before, after, old[name], new[name], args, placed)
            placed[name] = box
            results[name] = row
            if row["issues"]:
                flags[name] = row["issues"]
        except ValueError as exc:
            flags[name] = [str(exc)]
    missing, extra = sorted(old.keys() - new.keys()), sorted(new.keys() - old.keys())
    report = {
        "ok": not (flags or missing or extra),
        "original": len(old),
        "candidate": len(new),
        "measured": len(results),
        "exact": sum(r["exact"] for r in results.values()),
        "missing": missing,
        "extra": extra,
        "issues": flags,
    }
    if results:
        worst = max(results, key=lambda key: results[key]["drift_pct"])
        ratios = [r["ink_ratio"] for r in results.values()]
        report.update(
            max_drift_id=worst,
            max_drift_pct=results[worst]["drift_pct"],
            ink_range=[min(ratios), max(ratios)],
        )
    if args.full_page:
        unused = unused_ink(after, new.values())
        report["unmapped"] = unused
        if unused["pixels"] or unused["valid_rects"] != len(new):
            report["ok"] = False
    if args.details:
        report["tiles"] = results
    return report


def main():
    cli = argparse.ArgumentParser(description="只读核对两张精灵图集。需 Pillow，尺寸用整数像素。")
    cli.add_argument("before", type=Path, help="原图集，旧矩形含逻辑留白")
    cli.add_argument("after", type=Path, help="最终导出的图集")
    cli.add_argument("manifest", type=Path, help="含 original 和 candidate 的 JSON 文件")
    cli.add_argument("--min-scale", type=int, default=1, help="非 exact 图块的最低倍率")
    cli.add_argument("--gutter", type=int, default=0, help="新版四边需完全透明的物理像素数")
    cli.add_argument("--max-drift", type=float, help="重心偏移上限，原可见包围框对角线的百分比")
    cli.add_argument(
        "--ink-range", type=float, nargs=2, metavar=("LOW", "HIGH"), help="允许的加权面积比区间"
    )
    cli.add_argument(
        "--full-page",
        action="store_true",
        help="仅在提供新页完整索引时，检查所有矩形外的非透明像素",
    )
    cli.add_argument("--details", action="store_true", help="输出每个有效图块的测量值")
    args = cli.parse_args()
    if args.min_scale < 1 or args.gutter < 0:
        cli.error("倍率需为正数，隔离带不能为负")
    if args.max_drift is not None and not 0 <= args.max_drift < math.inf:
        cli.error("重心阈值需为有限非负数")
    if args.ink_range is not None and not 0 <= args.ink_range[0] <= args.ink_range[1] < math.inf:
        cli.error("面积比需提供两个递增的有限非负数")
    try:
        from PIL import Image
    except ImportError:
        cli.error("当前 Python 环境缺少 Pillow。请使用已安装 Pillow 的隔离环境")
    try:
        report = audit(args, Image)
    except (
        OSError,
        ValueError,
        OverflowError,
        RecursionError,
        Image.DecompressionBombError,
    ) as exc:
        cli.error(str(exc)[:500])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(not report["ok"])


if __name__ == "__main__":
    sys.exit(main())
