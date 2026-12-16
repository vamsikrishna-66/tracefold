"""Find where traced requests spend time, including parallel child spans."""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


def covered(intervals):
    """Measure a union of half-open intervals."""
    end = total = 0
    for left, right in sorted(intervals):
        total += max(0, right - max(left, end))
        end = max(end, right)
    return total


def read_traces(lines):
    traces = defaultdict(dict)
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            span = json.loads(line)
            if not isinstance(span, dict):
                raise ValueError("expected an object")
            for field in ("trace", "id", "service", "name"):
                if not isinstance(span.get(field), str) or not span[field].strip():
                    raise ValueError(f"invalid {field}")
            parent = span.get("parent")
            if parent is not None and (not isinstance(parent, str) or not parent.strip()):
                raise ValueError("invalid parent")
            for key in ("start_us", "end_us"):
                if type(span.get(key)) is not int or span[key] < 0:
                    raise ValueError(f"invalid {key}")
            if span["end_us"] < span["start_us"]:
                raise ValueError("negative duration")
            trace = traces[span["trace"]]
            if span["id"] in trace:
                raise ValueError("duplicate span ID")
            trace[span["id"]] = span
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    if not traces:
        raise ValueError("no spans")
    return traces


def measure(trace):
    children = defaultdict(list)
    roots = []
    for key, span in trace.items():
        parent = span.get("parent")
        if parent is None:
            roots.append(key)
        elif parent not in trace:
            raise ValueError(f"missing parent {parent}")
        else:
            children[parent].append(key)
    if len(roots) != 1:
        raise ValueError("expected one root")
    stack = roots.copy()
    output = []
    while stack:
        key = stack.pop()
        span = trace[key]
        start, end = span["start_us"], span["end_us"]
        intervals = []
        for child_id in children[key]:
            child = trace[child_id]
            left = max(start, child["start_us"])
            right = min(end, child["end_us"])
            if left < right:
                intervals.append((left, right))
            stack.append(child_id)
        busy = covered(intervals)
        output.append(dict(id=key, service=span["service"], name=span["name"],
                           duration_us=end-start, self_us=end-start-busy,
                           child_overlap_us=sum(b-a for a, b in intervals)-busy))
    if len(output) != len(trace):
        raise ValueError("cycle in parent links")
    return sorted(output, key=lambda item: (-item["self_us"], item["id"]))


def analyze(lines):
    traces = read_traces(lines)
    results = {}
    for name, trace in sorted(traces.items()):
        try:
            results[name] = measure(trace)
        except ValueError as exc:
            raise ValueError(f"trace {name}: {exc}") from exc
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="JSON Lines path or - for stdin")
    parser.add_argument("--max-self-us", type=int, help="fail above this per-span budget")
    args = parser.parse_args()
    if args.max_self_us is not None and args.max_self_us < 0:
        parser.error("negative budget")
    try:
        if args.source == "-":
            report = analyze(sys.stdin)
        else:
            with Path(args.source).open(encoding="utf-8") as lines:
                report = analyze(lines)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return int(args.max_self_us is not None and any(
        span["self_us"] > args.max_self_us for spans in report.values() for span in spans
    ))


if __name__ == "__main__":
    sys.exit(main())
