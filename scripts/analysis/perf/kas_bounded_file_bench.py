"""Run the pinned KAS file benchmark with bounded live benchmark writes."""

from hashlib import sha256
from pathlib import Path
import sys
import time


CONTROLLER_SHA256 = {
    "da12ba8c3e628f9c8ecd2c97a561297043f01b49ba3e2213361ed616b3664d35",  # b2accdd
    "10f1d04600263e01b073f4ed90adda54809b9fb117db97c80a63be28d6eab91a",  # d3c27b5
}
DRIVER_SHA256 = "823bfc273dea180d5891b39a31d2e494ad58031c0eda4eb39df2b3bb1a37da87"
TRIALS_PER_BATCH = 8


def cleanup_paired_writes(one_shot, binary, endpoints, args, prefix, tables, out, raw, emit, after_trial):
    batch = out / f"write-cleanup-after-{after_trial:02d}"
    batch.mkdir()
    started = time.time_ns()
    completed = []
    # Each paired wave has already verified its writes and joined its clients.
    # Remove writes only, keeping the identical prepared read fixtures in both stores.
    for backend in ("mc", "yr") if after_trial // TRIALS_PER_BATCH % 2 else ("yr", "mc"):
        for endpoint in endpoints[backend][:args.instances]:
            label = endpoint["id"]
            one_shot(binary, endpoint, args, prefix + label + "/writes/", tables[label], batch, raw, "cleanup")
            completed.append(label)
    emit(raw, {"event": "paired_write_cleanup", "after_trials": after_trial, "endpoints": completed,
               "started_unix_ns": started, "ended_unix_ns": time.time_ns()})


def overlay(text):
    config = '            config["payload_sha256"] = args.expected_sha256\n'
    paired = '                                prefix, tables, out, raw, samples, case, concurrency, trial)\n'
    assert text.count(config) == text.count(paired) == 1
    text = text.replace(config, config + '            config["write_cleanup_batch_trials"] = bounded_trials\n')
    return text.replace(paired, paired + '''                        if case == "seekable_store_file" and (trial + 1) % bounded_trials == 0 and trial + 1 < args.trials:
                            cleanup_paired_writes(one_shot, binary, endpoints, args, prefix, tables, out,
                                                  raw, emit_file, trial + 1)
''')


def main():
    controller, driver = (Path(p).resolve(strict=True) for p in sys.argv[1:3])
    source = controller.read_bytes()
    if sha256(source).hexdigest() not in CONTROLLER_SHA256:
        raise ValueError("benchmark controller does not match the pinned revision")
    if driver.name != "main.go" or sha256(driver.read_bytes()).hexdigest() != DRIVER_SHA256:
        raise ValueError("benchmark Go entry point does not match the pinned revision")

    scope = {"__file__": str(controller), "__name__": "bounded_file_bench",
             "bounded_trials": TRIALS_PER_BATCH, "cleanup_paired_writes": cleanup_paired_writes}
    exec(compile(overlay(source.decode()), str(controller), "exec"), scope)
    scope["HERE"] = driver.parent
    sys.argv = [str(controller), *sys.argv[3:]]
    scope["main"]()


if __name__ == "__main__":
    main()
