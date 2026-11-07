# Independent extraction and callback review

These readers do not launch traffic, change upstream source, or replace the official Trace parser. Run them only against completed artifacts. Analyzer input is fixed DataSystem `5693607ffadabd4a450e3bceca93ee7373d8defd`.

```bash
python3 extract_trace_summary.py \
  --pipeline-root /var/tmp/ovyr-trace-perf02/report \
  --output /path/to/new/sdk-observed-phases.json
python3 review_callbacks.py \
  --run-root /home/worktrees/ov-yuanrong-20261106/runs/perf02-dynamic-r01 \
  --output /path/to/new/perf02-dynamic-r01-independent.json
python3 -m unittest discover -s . -p 'test_*.py'
```

`extract_trace_summary.py` requires `pipeline.validation.json.valid`, the named suite's valid publication, and the selected publication's own manifest. A stale root compatibility manifest is ignored. For a provisional single triage input use `--run logical-run=/path/to/summary.json`; its output explicitly records that sealed-pipeline validation was bypassed. Duplicate Run IDs and escaped publication paths are rejected. If the full pipeline failed only after all Run models validated, the explicit `--pipeline-root ... --allow-validated-stages` mode checks the six model validations and every checkpoint hash per Run. It emits `pipeline_valid:false`, the original failed suite status and complete model paths/SHA/validation; it does not make the original publication valid. Outputs must be fresh paths; historical reports are not overwritten.

| Normalized phase | Actual upstream source | Sample population |
|---|---|---|
| `client_access.trace_max` | `traces[id].access_latency_ms_by_role.client.max` × 1000 | One observed maximum per attributable Trace, not a request distribution |
| `latencySummary.<field>` | `traces[id].latency_summary_us[field]` | Per-Trace accumulation, retaining explicitly observed zero |
| `rpc.<method>.<field>` | `traces[id].rpc_calls[].fields_us[field]` | Actual observed RPC events |
| `rpc_stage_window.<field>` | `traces[id].rpc_stage_windows[].duration_us` | Actual observed stage events matching that SDK operation |

These persisted fields are defined by `scripts/trace_analysis/analysis/triage_accumulator.py`. A trace with exactly one SDK operation name is eligible even when that operation occurred multiple times; its accumulated rows remain labeled as Trace observations. Mixed SDK-operation traces are excluded from operation attribution and counted. No missing derived budget is imported as zero. Raw `latencySummary` includes some upstream derived parent budgets (total minus recorded children, clamped at zero); coverage marks these, and a zero is not proof of zero work. Dropped-tick/phase counters are excluded from duration rows. RPC duration fields use the explicit list emitted in `brpc_perf_trace.h`; `cntl_deadline_us` is an absolute deadline and is excluded. RPC zeros can be clock-guard or truncation values. Parent/child and client/worker windows can overlap; phase percentiles do not form a stacked end-to-end duration.

Coverage carries observed Trace count, eligible single-operation Trace count and sample unit. Absence across an entire Run yields no measured row, with the general missing-evidence limitation retained. Quantiles use linear interpolation at `(n-1)*q`, matching upstream `analysis/stats.py` and `suite.py`; this differs from the application's nearest-rank percentiles. P99 at 100 samples has weak tail support regardless of whether the application's `n<100` warning is false.

`review_callbacks.py` builds application intervals from `start_monotonic_ns + duration_ns`; `end_monotonic_ns` includes subsequent digest validation. The measured binding-call duration includes Python/Rust argument/result conversion and GIL reacquisition, not just Rust/SDK execution. It separately sweeps actual application and callback intervals on the same host, reports mean/peak overlap, and retains callbacks outside or straddling cohorts. Cohort containment does not establish request identity: background callbacks can be present. SDK-call wall times in Provider phase timers are not remote-only service durations. Audit JSON flush happens after the audited callback duration, so phase shares are not application-latency shares.

CPU deltas use only actual cgroup samples inside each cohort and state their covered interval; too-short or absent coverage stays null. Sampled `memory.current` min/max is not a per-cohort memory peak. CPU quota and interval overlap do not establish dedicated cores or hardware exclusivity. Stable-query correctness and strict mutation findings remain separate gates. No cross-version or product-peak performance claim follows from this serialized whole-state prototype.

The recorded untouched main pipeline failed only at the suite raw-archive filename contract; its 36 Run-stage gates were valid. The separately patched analyzer sealed a valid publication, and all 153 normalized SDK rows were exactly equal. `link_sdk_history.py` preserves both statuses in V3. `compare_trace_models.py` compares every JSON leaf and Trace ID set, `compare_trace_archives.py` hashes all member bytes, and `finalize_model_comparison.py` reviews only exact named provenance-field differences; it does not skip whole metadata subtrees. The six-Run audit compared 14,447,040 numeric leaves with zero differences. `extract_size_classes.py` records observed byte-size classes without assigning key roles. Full commands and provenance are in the manual.
