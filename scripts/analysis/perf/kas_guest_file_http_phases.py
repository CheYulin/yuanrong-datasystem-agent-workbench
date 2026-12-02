"""Time a normal E2B file read through its installed HTTP transport."""

import json
import re
from time import monotonic, perf_counter_ns, sleep
from uuid import UUID

from e2b.sandbox_sync.filesystem.filesystem import ENVD_API_FILES_ROUTE


LAB_PHASES = {f"kas_{role}_{phase}" for role in ("client", "sandbox") for phase in ("acquire", "write", "upstream_headers")}
LAB_PHASES.update(("kas_envd_before_open", "kas_envd_open"))
LAB_METRIC = re.compile(r"(kas_[a-z_]+);dur=(\d+)\.(\d{3})")
PROXY_COMPLETION_MESSAGE = "KAS file response forwarded"


def proxy_completion_records(lines, role):
    """Read completion fields from the proxy's JSON or Zap console log."""
    for line in lines:
        if PROXY_COMPLETION_MESSAGE not in line:
            continue
        if line.lstrip().startswith("{"):
            record = json.loads(line)
            if record.get("message", record.get("msg")) != PROXY_COMPLETION_MESSAGE:
                continue
        else:
            _, marker, fields = line.partition(f"  {PROXY_COMPLETION_MESSAGE}  ")
            if not marker:
                continue
            record = json.loads(fields)
        if record.get("proxy_role") != role:
            raise ValueError(f"unexpected file timing role in {role} log")
        yield {key: record[key] for key in ("file_timing_id", "proxy_role", "response_forward_ns")}


def correlate_file_read(measurements, records):
    """Join the Guest and proxy completion logs for one verified SDK read."""
    request_id = measurements.get("file_timing_id")
    if not request_id or str(UUID(request_id)) != request_id:
        raise ValueError("correlation requires a canonical SDK file timing ID")
    durations = {}
    for record in records:
        if record.get("file_timing_id") != request_id:
            continue
        if "serve_after_open_ns" in record:
            name = "envd_serve_after_open_ns"
            duration = record["serve_after_open_ns"]
        elif "response_forward_ns" in record:
            role = record.get("proxy_role")
            if role not in ("client", "sandbox"):
                raise ValueError(f"unexpected file proxy role: {role!r}")
            name = f"{role}_response_forward_ns"
            duration = record["response_forward_ns"]
        else:
            continue
        if name in durations or type(duration) is not int or duration < 0:
            raise ValueError(f"invalid or duplicate completion timing for {name}")
        durations[name] = duration
    expected = {"envd_serve_after_open_ns", "sandbox_response_forward_ns", "client_response_forward_ns"}
    if durations.keys() != expected:
        raise ValueError(f"missing completion timings: {', '.join(sorted(expected - durations.keys()))}")
    return {**measurements, "response_completion_ns": durations}


def wait_for_file_read_completion(measurements, sandbox_id, guest_log, client_log, sandbox_log, *, timeout=8):
    """Collect one read's completion receipts before stopping its Guest."""
    request_id = measurements["file_timing_id"]
    deadline = monotonic() + timeout
    while True:
        records = []
        with guest_log.open() as lines:
            for line in lines:
                if request_id in line and line.endswith("\n"):
                    record = json.loads(line)
                    if record["file_timing_id"] == request_id:
                        if record["instance_id"] != sandbox_id:
                            raise ValueError("file timing event belongs to another Guest")
                        records.append(record)
        for role, path in (("client", client_log), ("sandbox", sandbox_log)):
            with path.open() as lines:
                records.extend(proxy_completion_records(
                    (line for line in lines if request_id in line and line.endswith("\n")), role))
        if len(records) >= 3 or monotonic() >= deadline:
            return correlate_file_read(measurements, records)
        sleep(0.1)


def lab_server_timing(header_values):
    timings = {}
    for entry in ",".join(header_values).split(","):
        metric = LAB_METRIC.fullmatch(entry.strip())
        if metric and metric[1] in LAB_PHASES:
            name, ms, us = metric.groups()
            if name in timings:
                raise ValueError(f"duplicate Server-Timing metric for {name}")
            timings[name] = int(ms) * 1_000_000 + int(us) * 1_000
    if timings.keys() != LAB_PHASES:
        raise ValueError(f"incomplete Server-Timing metrics: {', '.join(sorted(LAB_PHASES - timings.keys()))}")
    return timings


def measure_file_read(filesystem, path, *, include_proxy_timing=False):
    """Return the SDK's file contents and timing measurements without changing its transport."""
    client = filesystem._envd_api
    requests = []
    responses = []

    def started(request):
        if request.method == "GET" and request.url.path == ENVD_API_FILES_ROUTE:
            requests.append((request, perf_counter_ns()))

    def headers(response):
        if requests and response.request is requests[-1][0]:
            received = perf_counter_ns()
            timings = response.headers.get_list("server-timing") if include_proxy_timing else ()
            ids = response.headers.get_list("x-kas-file-timing-id") if include_proxy_timing else ()
            responses.append((response.request, received, timings, ids))

    client.event_hooks["request"].append(started)
    client.event_hooks["response"].append(headers)
    try:
        begin = perf_counter_ns()
        data = filesystem.read(path, format="bytes")
        end = perf_counter_ns()
    finally:
        client.event_hooks["request"].remove(started)
        client.event_hooks["response"].remove(headers)

    (request, sent), = requests
    (answered, received, timing_headers, timing_ids), = responses
    assert request is answered and begin <= sent <= received <= end
    measurements = {
        "file_read_ns": end - begin,
        "request_setup_ns": sent - begin,
        "response_header_wait_ns": received - sent,
        "response_body_and_sdk_return_ns": end - received,
    }
    if include_proxy_timing:
        measurements["proxy_timing_ns"] = lab_server_timing(timing_headers)
        if timing_ids:
            if len(timing_ids) != 1 or str(UUID(timing_ids[0])) != timing_ids[0]:
                raise ValueError("invalid file timing ID")
            measurements["file_timing_id"] = timing_ids[0]
    return data, measurements
