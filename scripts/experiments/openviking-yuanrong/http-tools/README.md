# Real OpenViking HTTP E2E verification

The HTTP server, parser, semantic task scheduler, embedding/index storage, search service, RAGFS and Yuanrong plugin are real. Only the external model HTTP API is a deterministic local fixture. It proves model API wiring and that indexed records can be retrieved; it does not establish model quality, RAG answer quality or production model latency. Model token-usage fields are fixture-declared placeholders and must not be used for production token-cost estimates.

Use an already started latest-main DataSystem Coordinator/Worker deployment; do not start a second Worker on occupied ports. The scripts default to task root `/home/worktrees/ov-yuanrong-20261106`, Worker `127.0.0.1:32731`, HTTP `32841`, model fixture `32842`. Both ports are loopback-only. Keep control-plane components on SQLite QueueFS and filesystem PathLock. The experimental plugin namespace is unique per HTTP run.

## Runtime installation

```bash
TASK_ROOT=/home/worktrees/ov-yuanrong-20261106
PYTHON=/home/cache/kvc-fair-20261020/python/cpython-3.12.12-linux-x86_64-gnu/bin/python3.12
"$PYTHON" -m venv --copies "$TASK_ROOT/ov-runtime-venv"
"$TASK_ROOT/ov-runtime-venv/bin/python" -m pip install "$TASK_ROOT"/openviking-main/dist/*.whl
mkdir -p "$TASK_ROOT/http-e2e"
"$TASK_ROOT/ov-runtime-venv/bin/python" -m pip freeze > "$TASK_ROOT/http-e2e/requirements.lock.txt"
"$TASK_ROOT/ov-runtime-venv/bin/python" -m pip check > "$TASK_ROOT/http-e2e/pip-check.txt"
```

Stage this source directory as "$TASK_ROOT/http-tools" before starting the launcher; it resolves its model fixture there. For the recorded run the full lock is retained. Reproduction can use it to pin runtime dependencies, replacing the wheel's local filesystem reference with the same verified rebuilt artifact path. Record Python, wheel SHA and `pip check`; the verified run additionally compared 850 installed Python/native files against their wheel members.

## Server and model fixture

```bash
python3 "$TASK_ROOT/http-tools/start_http.py" start --task-root "$TASK_ROOT" --run-id http-manual-001
```

This generates a fresh root API key, writes `http-e2e/<run-id>/credentials/root.key` with mode 0600, writes the private server config with mode 0600 and starts two owned systemd units. The OV service has an 8-CPU quota and 8-GiB limit; the fixture has a 2-CPU quota and 1-GiB limit. It waits for the fixture HTTP endpoint and the actual OpenViking `/ready` response. The namespace is protected by the plugin's single-host ownership protocol. Existing run directories and occupied ports are rejected.

Generated user/root keys and raw `ov.conf` are private run artifacts. Do not publish or package their directory wholesale.

## Tenant identity, filesystem routes and real ingestion

A ROOT API key administers the server but cannot call tenant data routes in api_key mode. Provision a real tenant/admin identity:

```bash
RUN_ROOT="$TASK_ROOT/http-e2e/http-manual-001"
"$TASK_ROOT/ov-runtime-venv/bin/python" "$TASK_ROOT/http-tools/bootstrap_account.py" \
  --base-url http://127.0.0.1:32841 --account ovyr_http_lab \
  --root-key-file "$RUN_ROOT/credentials/root.key" --output "$RUN_ROOT/credentials"
```

The returned generated user key is stored in `credentials/user.key` mode 0600, not printed. The account-provisioning JSON removes `user_key` and records only its presence.

Run the route driver through the key-file wrapper. It reads the generated key into the child environment only and gets the exact source SHA/base URL from the deployment receipt:

```bash
"$TASK_ROOT/ov-runtime-venv/bin/python" "$TASK_ROOT/http-tools/run_filesystem.py" \
  --run-root "$RUN_ROOT" --output "$RUN_ROOT/filesystem-routes-002"
```

Do not print the environment or put the key in command-line arguments.

`http_e2e.py` checks 19 real HTTP requests: readiness, tenant-scoped not-found, mkdir, create/read, repeated tree/glob/grep, overwrite and invalidation, rename, old-path absence, renamed read, deletion and absence. Its logs exclude request headers. A successful backend fallback alone is insufficient evidence of cache use; retain the provider audit and real SDK access/Trace logs.

```bash
"$TASK_ROOT/ov-runtime-venv/bin/python" "$TASK_ROOT/http-tools/semantic_e2e.py" \
  --base-url http://127.0.0.1:32841 --key-file "$RUN_ROOT/credentials/user.key" \
  --output "$RUN_ROOT/semantic-ingest-001"
```

This sends an actual multipart Markdown upload, adds it through `/api/v1/resources` with `semantic_and_vectors` and `wait=true`, then calls `/api/v1/search/find` with `read_content=true`. It requires at least one returned resource within the new upload target. Inspect the ingestion result's semantic/embedding processed/error counts as well as HTTP status.

## Stop and evidence

```bash
python3 "$TASK_ROOT/http-tools/start_http.py" stop --task-root "$TASK_ROOT" --run-id http-manual-001
```

Stop checks the exact owned unit description and invocation ID. It never stops DataSystem, other OV services or unrelated model servers. Retain the state and journal. The product bootstrap intentionally exits 143 after SIGTERM; the latest launcher marks this expected exit as successful, while the original recorded HTTP run retains systemd's failed/143 classification. In that recorded run the provider's ACTIVE marker was cleared to zero bytes, confirming clean provider close.

`collect_http_evidence.py` exports an explicit allowlist with redacted API-key fields and scans exported bytes against generated user/root/model credential values. It is a collector for the named recorded run layout, not a generic recursive folder packer. Copy only the exported evidence tree and `.py`/README sources; exclude `__pycache__`, raw configs and credentials.

## Recorded result and script revisions

`http-main-001` passed 19 filesystem-route requests and 3 semantic-ingestion/search requests; semantic processing completed one item and embedding completed three, with zero errors. Find returned two indexed resources from the uploaded target. The real plugin audited 10,403 callbacks with status zero. The fixture served 66 embedding and 10 chat calls, including resource-reason/session side effects. These are correctness/wiring observations, not performance comparisons.

The first route attempt used the ROOT key and correctly failed with HTTP403; it is retained. After provisioning the tenant key the second route attempt passed. The recorded server initially used a synthetic lab root key. After validation, reproduction scripts were hardened to generate a fresh root key per run, use private file permissions and recognize expected SIGTERM143. These changes were source/syntax checked; they do not change storage/model/API logic, and were not rerun concurrently with formal benchmarks.
