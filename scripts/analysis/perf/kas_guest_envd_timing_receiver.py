"""Collect only envd file timing events in an isolated Guest diagnostic run."""

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from uuid import UUID


class TimingHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/kas-file-read":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1 << 20:
                raise ValueError("invalid length")
            record = json.loads(self.rfile.read(length))
            if not isinstance(record, dict):
                raise ValueError("invalid log entry")
            if record.get("message") == "KAS file response served":
                request_id = record["file_timing_id"]
                duration = record["serve_after_open_ns"]
                sandbox_id = record["instanceID"]
                if (not isinstance(request_id, str) or str(UUID(request_id)) != request_id
                    or type(duration) is not int or duration < 0
                    or not isinstance(sandbox_id, str) or not sandbox_id):
                    raise ValueError("invalid file timing event")
                self.server.receipts.write(json.dumps(dict(file_timing_id=request_id,
                    serve_after_open_ns=duration, instance_id=sandbox_id)) + "\n")
        except (KeyError, ValueError):
            self.send_error(400)
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    with HTTPServer(("127.0.0.1", args.port), TimingHandler) as server:
        with args.output.open("x", buffering=1) as receipts:
            server.receipts = receipts
            print(f"http://127.0.0.1:{server.server_port}/kas-file-read", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    main()
