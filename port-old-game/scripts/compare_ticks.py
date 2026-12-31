#!/usr/bin/env python3
"""Compare consecutive game updates from two local JSONL traces. Python 3.10+."""

import argparse
import itertools
import json
import math
import sys
from pathlib import Path


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"重复字段 {key!r}")
        out[key] = value
    return out


def finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"数值无效 {value!r}")
    return number


def records(file, tolerances):
    previous = None
    fields = None
    for lineno, line in enumerate(file, 1):
        try:
            row = json.loads(
                line, object_pairs_hook=unique, parse_constant=finite, parse_float=finite
            )
            if not isinstance(row, dict) or set(row) != {"tick", "state", "events"}:
                raise ValueError("需要 tick、state、events 三个字段")
            n, state = row["tick"], row["state"]
            if type(n) is not int or n < 0 or (previous is not None and n != previous + 1):
                raise ValueError(f"tick 必须为连续非负整数，上一条 {previous}，当前 {n!r}")
            if not isinstance(state, dict) or not state or not isinstance(row["events"], list):
                raise ValueError("state 应为非空对象，events 应为有序数组")
            if fields is None:
                fields = set(state)
            elif set(state) != fields:
                raise ValueError(f"状态字段在本局中变化 {sorted(fields ^ set(state))!r}")
            for name in tolerances:
                if type(state.get(name)) not in (int, float):
                    raise ValueError(f"指定容差字段不存在或不是标量数值 {name!r}")
        except ValueError as exc:
            raise ValueError(f"{file.name} 第 {lineno} 行，{exc}") from exc
        previous = n
        yield row
    if previous is None:
        raise ValueError(f"{file.name} 没有记录")


def difference(a, b, path, tolerances):
    """Find the first mismatch. Only explicitly named, scalar state fields can use epsilon."""
    if type(a) in (int, float) and type(b) in (int, float):
        if a == b:
            return None
        if (
            len(path) == 2
            and path[0] == "state"
            and path[1] in tolerances
            and abs(a - b) <= tolerances[path[1]]
        ):
            return None
    elif type(a) is type(b):
        if isinstance(a, dict):
            for key in sorted(set(a) | set(b)):
                if key not in a or key not in b:
                    return {
                        "path": path + [key],
                        "missing": "reference" if key not in a else "candidate",
                    }
                found = difference(a[key], b[key], path + [key], tolerances)
                if found:
                    return found
            return None
        if isinstance(a, list):
            if len(a) != len(b):
                return {"path": path, "reference_length": len(a), "candidate_length": len(b)}
            for i, (x, y) in enumerate(zip(a, b)):
                found = difference(x, y, path + [i], tolerances)
                if found:
                    return found
            return None
        if a == b:
            return None
    return {"path": path, "reference": repr(a)[:128], "candidate": repr(b)[:128]}


def compare(left, right, tolerances, expected):
    stats = {"matched_ticks": 0, "matched_events": 0, "abs_tol": tolerances}
    pairs = itertools.zip_longest(records(left, tolerances), records(right, tolerances))
    for a, b in pairs:
        if a is None or b is None:
            stats.update(
                first_difference={
                    "tick": (a or b)["tick"],
                    "ended": "reference" if a is None else "candidate",
                }
            )
            return stats
        if not stats["matched_ticks"]:
            stats.update(first_tick=a["tick"], state_fields=len(a["state"]))
        for field in ("tick", "state", "events"):
            mismatch = difference(a[field], b[field], [field], tolerances)
            if mismatch:
                stats.update(first_difference={"tick": a["tick"], **mismatch})
                return stats
        stats["matched_ticks"] += 1
        stats["matched_events"] += len(a["events"])
        stats["last_tick"] = a["tick"]
    if expected is not None and stats["matched_ticks"] != expected:
        stats.update(
            first_difference={"expected_count": expected, "actual_count": stats["matched_ticks"]}
        )
    return stats


def main():
    cli = argparse.ArgumentParser(
        description="逐逻辑步比较两份 JSONL。发现首个差异即停止，不自动对齐。"
    )
    cli.add_argument("reference", type=Path)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("--expect", type=int, help="已知应有的记录数，包含导出的初始记录")
    cli.add_argument(
        "--abs-tol",
        action="append",
        default=[],
        metavar="FIELD=EPS",
        help="只对 state 内指定数值字段允许绝对误差，可重复",
    )
    args = cli.parse_args()
    tolerances = {}
    try:
        if args.expect is not None and args.expect < 1:
            raise ValueError("--expect 需大于 0")
        for spec in args.abs_tol:
            name, sep, amount = spec.partition("=")
            if not sep or not name or name in tolerances:
                raise ValueError(f"容差字段无效或重复 {spec!r}")
            epsilon = finite(amount)
            if epsilon < 0:
                raise ValueError("容差不能为负")
            tolerances[name] = epsilon
        if args.reference.samefile(args.candidate):
            raise ValueError("基线与候选指向同一文件")
        with (
            args.reference.open(encoding="utf-8-sig") as f,
            args.candidate.open(encoding="utf-8-sig") as g,
        ):
            result = compare(f, g, tolerances, args.expect)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        cli.error(str(exc)[:500])
    result["match"] = "first_difference" not in result
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result["match"] else 1


if __name__ == "__main__":
    sys.exit(main())
