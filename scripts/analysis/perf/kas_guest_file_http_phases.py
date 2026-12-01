"""Time a normal E2B file read through its installed HTTP transport."""

from time import perf_counter_ns

from e2b.sandbox_sync.filesystem.filesystem import ENVD_API_FILES_ROUTE


def measure_file_read(filesystem, path):
    """Return the SDK's file contents and timing measurements without changing its transport."""
    client = filesystem._envd_api
    requests = []
    responses = []

    def started(request):
        if request.method == "GET" and request.url.path == ENVD_API_FILES_ROUTE:
            requests.append((request, perf_counter_ns()))

    def headers(response):
        if requests and response.request is requests[-1][0]:
            responses.append((response.request, perf_counter_ns()))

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
    (answered, received), = responses
    assert request is answered and begin <= sent <= received <= end
    return data, {
        "file_read_ns": end - begin,
        "request_setup_ns": sent - begin,
        "response_header_wait_ns": received - sent,
        "response_body_and_sdk_return_ns": end - received,
    }
