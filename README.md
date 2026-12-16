# Tracefold

Tracefold finds spans with the most wall time outside their immediate child calls. Run it on a normalized JSON Lines export from a distributed tracing pipeline. Python 3.10+ is sufficient.

    python tracefold.py checkout.jsonl
    python tracefold.py checkout.jsonl --max-self-us 50000
    python -m unittest -v

In the example, two calls take 55 ms and 50 ms inside a 100 ms checkout. They overlap for 25 ms, covering 80 ms together. That leaves 20 ms in the gateway outside the recorded children. Inventory has the highest self time at 55 ms, so the second command exits with code 1.

## Input and output

Supply a file path or a dash for stdin. Each line contains a JSON object with nonempty strings trace, id, service and name, plus nonnegative integer start_us and end_us on a common microsecond clock. Use an omitted or null parent for the single root of each trace. Otherwise set parent to the parent span ID. Rows can arrive out of order. IDs must be unique within a trace. See checkout.jsonl for the exact format.

The JSON report ranks spans by descending self_us within each trace. Self time includes uninstrumented waits and is not a CPU measurement. Child intervals are clipped to their parent and merged. child_overlap_us counts redundant duration, so three simultaneous calls contribute twice their shared duration. Parallel branches can overlap, which makes summing self times across a trace misleading.

The program holds the export in memory. Use complete traces because missing parents, cycles and duplicate IDs reject the batch. The exit code is 0 on success, 1 when any span exceeds the optional budget, and 2 for invalid input. The budget check still emits the full report for CI artifacts.
