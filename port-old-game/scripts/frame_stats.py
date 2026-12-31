#!/usr/bin/env python3
"""Read SurfaceFlinger presentation timestamps without clearing or changing device state."""

import argparse
import csv
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path


def stamps(rows):
    # The second field is actualPresentTime. Discard incomplete fences, not long frames.
    return sorted(
        {int(r[1]) for r in rows if len(r) == 3 and str(r[1]).isdigit() and 0 < int(r[1]) < 1 << 62}
    )


def parse_latency(text):
    return stamps(line.split() for line in text.splitlines())


def summary(runs):
    intervals = []
    for times in runs:
        times = sorted({t for t in times if 0 < t < 1 << 62})
        if len(times) < 3:
            raise ValueError("没有足够的有效呈现记录，请核对图层、设备支持及采样范围")
        intervals.extend(b - a for a, b in itertools.pairwise(times))
    if not intervals:
        raise ValueError("采样为空")
    intervals.sort()
    n = len(intervals)
    seconds = sum(intervals) / 1e9

    def p(f):
        return round(intervals[int((n - 1) * f)] / 1e6, 2)

    result = {
        "runs": len(runs),
        "intervals": n,
        "seconds": round(seconds, 3),
        "fps": round(n / seconds, 2),
        "p50_ms": p(0.5),
        "p95_ms": p(0.95),
        "p99_ms": p(0.99),
        "max_ms": p(1),
        "over25ms_pct": round(100 * sum(i > 25_000_000 for i in intervals) / n, 2),
    }
    if n < 30 or seconds < 1:
        result["note"] = "短样本，只用于排查"
    return result


def replay(path, lo, hi):
    def window(values):
        return [v for v in values if lo <= v <= hi]

    if path.suffix.lower() == ".csv":
        groups = defaultdict(lambda: defaultdict(list))
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if "present_ns" not in (reader.fieldnames or []):
                raise ValueError("CSV 必须有 present_ns 列")
            for row in reader:
                key = tuple(row.get(k, "") for k in ("apk", "system", "scene"))
                groups[key][row.get("run", "1")].append(int(row["present_ns"]))
        if not groups:
            raise ValueError("CSV 为空")
        return [
            {
                "apk": key[0],
                "system": key[1],
                "scene": key[2],
                "summary": summary([window(times) for times in runs.values()]),
            }
            for key, runs in groups.items()
        ]
    if path.suffix.lower() == ".json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            raise ValueError("需要包含 present_ns 或 present 的 JSON 对象")
        values = (
            [int(t) for t in obj["present_ns"]]
            if "present_ns" in obj
            else stamps(obj.get("present", []))
        )
    else:
        values = parse_latency(path.read_text(encoding="utf-8"))
    return {"summary": summary([window(values)])}


def layers_in(text):
    # Newer versions print RequestedLayerState{<actual name>#N parentId=...}.
    # --latency needs only the enclosed layer name including its numeric suffix.
    for line in text.splitlines():
        name = line.strip()
        m = re.fullmatch(r"RequestedLayerState\{(.+?#\d+)(?:\s+[^}]*)?\}", name)
        yield m[1] if m else name


def sample(args):
    adb = shutil.which("adb")
    if not adb:
        sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
        root = (
            Path(sdk)
            if sdk
            else Path.home() / ("Library/Android/sdk" if sys.platform == "darwin" else "Android/Sdk")
        )
        adb = str(root / "platform-tools/adb")

    def sf(*options):
        # Quote the full layer name once for the remote Android shell.
        cmd = shlex.join(["dumpsys", "SurfaceFlinger", *options])
        r = subprocess.run(
            [adb, "-s", args.serial, "shell", cmd],
            check=False,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=12,
        )
        if r.returncode or "Permission Denial" in r.stdout:
            raise ValueError("无法读取 SurfaceFlinger " + (r.stderr or r.stdout).strip()[:180])
        return r.stdout

    pattern = re.compile(r"(?<![\w.])" + re.escape(args.package) + r"(?![\w.])")
    layers = [s for s in layers_in(sf("--list")) if pattern.search(s)]
    if args.list:
        return {"layers": layers}
    if args.layer:
        if args.layer not in layers:
            raise ValueError("所选图层不属于当前列表，请重新 --list")
        name = args.layer
    else:
        choices = [s for s in layers if "SurfaceView" in s and "(BLAST)" in s]
        if not choices:
            choices = [s for s in layers if "SurfaceView" in s]
        if len(choices) != 1:
            raise ValueError(
                "没有唯一游戏 SurfaceView。用 --list 选择后传入 --layer，或改用 Perfetto"
            )
        name = choices[0]

    def poll():
        return parse_latency(sf("--latency", name))

    cutoff = max(poll(), default=0)
    start = time.monotonic()
    data = set()
    while True:
        remaining = args.seconds - (time.monotonic() - start)
        if remaining <= 0:
            break
        time.sleep(min(0.35, remaining))
        data.update(v for v in poll() if v > cutoff)
    elapsed = time.monotonic() - start
    if name not in layers_in(sf("--list")):
        raise ValueError("采样中图层发生切换，请每个场景重新选层并分别采集")
    values = sorted(data)
    stats = summary([values])
    if stats["seconds"] < 0.75 * elapsed:
        stats["note"] = "有效呈现时间不足采集窗口的 75%，可能静止、挂起或漏采，请检查后复测"
    record = {
        "package": args.package,
        "layer": name,
        "scene": args.scene,
        "wall_seconds": round(elapsed, 3),
        "summary": stats,
    }
    if args.save:
        with args.save.open("x", encoding="utf-8") as f:
            json.dump(dict(record, present_ns=values), f, ensure_ascii=False, indent=2)
            f.write("\n")
    return record


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    inputs = ap.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--file", type=Path, help="单次 --latency 文本、JSON，或含 present_ns 的 CSV")
    inputs.add_argument("--serial", help="指定 adb 设备，绝不自动选取")
    ap.add_argument("--package", help="游戏 applicationId")
    ap.add_argument("--list", action="store_true", help="仅列出匹配的图层")
    ap.add_argument("--layer", help="精确图层名，默认要求唯一的 SurfaceView")
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--scene", default="gameplay")
    ap.add_argument("--save", type=Path, help="采集结果及原始时间戳，仅写新文件")
    ap.add_argument("--start-ns", type=int, default=0, help="离线读取窗口起点")
    ap.add_argument("--end-ns", type=int, default=1 << 62, help="离线读取窗口终点")
    args = ap.parse_args()
    if args.file and (args.list or args.package or args.layer or args.save):
        ap.error("离线模式只需 --file，可指定 --start-ns 和 --end-ns")
    if not args.file and (not args.serial or not args.package or not 0 < args.seconds <= 600):
        ap.error("实时采样需 --serial、--package 和 0 到 600 秒的时长")
    if not args.file and (args.start_ns or args.end_ns != 1 << 62):
        ap.error("时间范围仅适用于 --file")
    if args.save and args.save.exists():
        ap.error("输出已存在，请为每次采样指定不同文件")
    try:
        result = replay(args.file, args.start_ns, args.end_ns) if args.file else sample(args)
    except (ValueError, OSError, subprocess.TimeoutExpired, TypeError, IndexError, KeyError) as err:
        ap.error(str(err))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
