# Experiment report generator (source only; no deployment)

`generate_report.py` reads explicit actual artifacts and writes a six-chapter static report, data JSON, offline ECharts, script downloads, source hashes and a proposed index entry. It never logs into the publication server, registers an index, commits or pushes. Use a fresh output root for each immutable report snapshot.

```sh
python3 generate_report.py --output /tmp/ovyr-report-final \
  --versions ../versions.json \
  --receipt sdk-build=/path/to/sdk-build-receipt.json \
  --receipt main-wheel=/path/to/build-main.json \
  --receipt official-dynamic-fixture=/path/to/contract-main.json \
  --receipt actual-sdk-contract=/path/to/plugin-contract-receipt.json \
  --run latest-off=/path/to/run-latest-off \
  --run latest-dynamic=/path/to/run-latest-dynamic \
  --run historical-yuanrong=/path/to/run-historical-yuanrong \
  --http latest-http=/path/to/http-run \
  --trace-dir /path/to/trace-pipeline-work \
  --trace-summary /path/to/trace-summary.json \
  --scope /path/to/public-resource-scope.json \
  --findings /path/to/reviewed-findings.json \
  --manual /path/to/manual-repro.md \
  --bundle /path/to/reproducible-scripts.tar.gz \
  --script lab.py=../lab.py \
  --script workload.py=../workload-tools/workload.py \
  --script run_trace_pipeline.py=../trace-tools/run_trace_pipeline.py
```

Repeat `--receipt LABEL=FILE_OR_DIR`, `--run ID=DIR`, `--http ID=DIR` and `--script NAME=FILE` as needed. The receipt label should include `fixture` for official fixture-only tests: their pass cannot stand in for the real SDK contract. A receipt directory is recursively scanned for JSON records with build/status fields; use a narrowly scoped evidence directory rather than an entire source checkout.

Run directories use `run.status.json`, `summary.json`, `mutation-checks.json`, `cache-acceptance.json`, and `verification.json` produced by the actual workload driver. If `provider-callbacks.jsonl` exists, it is automatically used; otherwise provide `--provider-audit ID=PATH` explicitly. Audit summaries use all rows; the scatter deterministically samples at most roughly 5,000 rows and labels that display limitation.

`--trace-dir` reads `wrapper.latest.json`, `trace-audit.json`, and `report/pipeline.validation.json` from the current official pipeline wrapper. It preserves the distinction between structural validity, runtime evidence and browser validation. If independently validated, pass `--trace-browser-qa FILE` with an actual receipt containing `status: "passed"` or `valid: true`; an absent receipt cannot promote it to passed. Use `--trace-public-url URL` to link a separately published complete pipeline artifact. A parser structure pass is not labelled as successful runtime recovery or full coverage.

The optional Trace phase table uses normalized data prepared from the actual pipeline outputs:

```json
{
  "rows": [
    {"run":"RUN_ID", "operation":"SDK_OPERATION", "phase":"MEASURED_PHASE", "samples":123,
     "p50_us":12.3, "p99_us":45.6, "coverage":"actual coverage statement and source artifact"}
  ],
  "limitations": ["Measured limitations from pipeline outputs"]
}
```

These are schema examples, not experimental results; never copy the example numbers into a report. Omit `--trace-summary` until genuine values have been extracted. Missing phase values remain missing rather than falling back to Provider timing.

`--findings` is a list (or `{findings:[...]}`) of reviewed `{title, summary, evidence, scope}` objects. The generator deliberately does not infer causal bottlenecks from a high P99 or from source code alone. `--scope` is an explicitly public JSON description of quotas, topology, telemetry and interference. Do not feed secrets, private credentials or unrestricted raw process environments.

The provided `reference` directory contains the actual canonical site template/rules and same-style CSS/ECharts. An alternative `--asset-source DIR` must contain `report.css` and `echarts.min.js`. No remote CDN is needed by generated chart assets. The report still uses the site's shared `/assets/css` and `/assets/js` navigation/comment layer, matching existing pages.

Generation with no run/receipt input is supported only as a layout preview: it displays unobserved evidence and empty charts rather than inventing counts, latency or passed gates. The generated `publication-proposal.json` has an intentionally unresolved group key and explicit `not_registered_or_deployed=true`; the publisher must choose the current canonical category/group, inspect the final evidence and complete real browser/public/download verification.

`validate_report.cjs` checks 1440/900/390 widths, six numbered chapters, eight charts, graph legends and centered captions, plus PNG export. Set `REPORT_URL` and `QA_OUTPUT` for a real generated snapshot. It uses the local installed Playwright/Chrome paths used elsewhere in this task and does not itself prove end-to-end workload success.

HTTP inputs use a strict allowlist: `status.json` plus `http-operations.jsonl` (or semantic `operations.json`) are read, but only result status, model mode/scope, request counts, retrieved-resource count and per-step status/HTTP code/duration are published. Raw response/request bodies, headers, API keys, generated configs and credentials are neither copied nor embedded. Never provide an entire HTTP deployment directory as a receipt or bundle; only pass a sanitized source-only package.

Provider phase bars use only callbacks with every phase field present, making the phase means share one sample population. Missing fields are not filled with zero. Audit byte totals remain missing when the corresponding fields are absent. The downloadable full normalized data uses all supplied audit rows; chart JS caps only display scatter samples, not the aggregates.

Strict mutation mismatches are loaded from each Run's `mutation-mismatches/*.json`. The original failed immediate check stays failed even if polling later matches; the observed match interval is labelled an upper bound including polling/query time. This does not isolate an upstream bug without an appropriate control.

The reviewed final findings schema may also be `{top_findings:[{id,state,text,...}], callback_phase_rankings:[...]}`. The first supplies conclusions without inventing values; the second provides prevalidated same-cohort warm `hget` phase means grouped by concurrency and repeat. When present it drives the Provider phase chart; otherwise the chart uses complete callback audit groups. `lock_wait_us` is labelled 入口/锁等待 because its timing includes callback-entry bookkeeping; `decode_us` includes state validation and TTL scanning. Fractions belong to that Provider callback population, not application latency. Full performance and SDK phase tables default to collapsed details.

The evidence gate graph separately exposes failed immediate mutation checks, historical F1, and the original main pipeline outcome. `analyzer_patch_sha256` produces a separate 分析兼容补丁 label; successful patched execution/browser QA cannot rewrite the original pipeline failure. Supply the reviewed `sdk_phase_pipeline_status` string preserving that original result. The semantic `<main>` and native sidebar are checked after shared compact-navigation initialization, including real chapter clicks, Run-select changes, actual main left position, all 1440/900/390 widths and chart export.

`--trace-bundle PATH` optionally copies the reviewed complete safe offline Trace report archive byte-for-byte to `trace-report-offline.tar.gz` and adds a separate download link with SHA256; `--bundle` remains the source/script package. This option does not itself validate the archive privacy/content: only use the exporter's fully validated generated-report archive. Publication must explicitly list both archive paths as exact digest-recorded Git-external artifacts.
