# Isolated raw-log suite compatibility patch

Base: DataSystem `5693607ffadabd4a450e3bceca93ee7373d8defd`. Patch SHA256: `4bbb81194fba10b36a00007e710f8fe6e1efbb88e2b8873478a195e97595a75c` (26869 bytes). Product SDK/Worker and original source inputs remain unchanged. This is an explicit experimental analysis-only change, not a claim that untouched main completed the suite.

Untouched main produced six valid per-Run model stages but failed publication with `17923 unmatched Trace IDs`. It tried archive filename slow-GET buckets for a full raw-log archive. The original failed receipt/models are retained. The patch adds explicit `input_layout=raw_logs` and derives complete read-model population bands from existing Triage SDK GET root access facts. Fast successful traces remain fast, SDK root failures get a separate band, and missing/conflicting root evidence stays unknown. Legacy `classified_traces` remains the default and keeps strict unmatched guards.

Exact duplicate evidence lines are deduplicated; distinct same-duration root lines are ambiguous. Band and overview quantiles use observed root duration, with null for unknown. Delivery independently checks layout, population, provenance, bands and root quantiles. Per-Run source/read/write/NUMA populations remain separate. Triage's pre-existing evidence retention cap can still cause unknown roots; the patch does not manufacture missing facts.

```bash
# In a NEW analysis-only checkout whose directory is named datasystem:
export ANALYZER="$LAB_ROOT/analysis-patched/datasystem"
export PATCH_DIR="$SCRIPT_ROOT/trace-tools/patches"
mkdir -p "$LAB_ROOT/analysis-patched"
git clone --no-checkout https://gitcode.com/openeuler/yuanrong-datasystem.git "$ANALYZER"
git -C "$ANALYZER" checkout --detach 5693607ffadabd4a450e3bceca93ee7373d8defd
cd "$PATCH_DIR"
sha256sum -c SHA256SUMS
git -C "$ANALYZER" apply --check "$PATCH_DIR/raw-suite-compat.patch"
git -C "$ANALYZER" apply --intent-to-add "$PATCH_DIR/raw-suite-compat.patch"
git -C "$ANALYZER" diff --binary HEAD > "$LAB_ROOT/effective-analyzer.patch"
sha256sum "$LAB_ROOT/effective-analyzer.patch"
# Require the exact patch SHA above; intent-to-add ensures new files enter diff.
"$LAB_ROOT/venv/bin/python" -m pytest -q \
  "$ANALYZER/tests/scripts/ds_trace_analysis/analysis/test_ds_trace_raw_suite.py"
```

Recorded validation: trace agent selected 88 regression tests passed in 8.09 seconds; independent reviewer read all changed files and ran the new raw suite module, 16 tests passed in 0.39 seconds. Tests cover boundaries0/4999/5000/6999/7000/9999/10000/20000/20001us, SDK root errors vs incidental Worker retries, missing/ambiguous roots, exact duplicates, unknown-null quantiles, legacy rejection, provenance/layout/overview tampering and a tiny full raw→pipeline→sealed publication/delivery flow. These source tests do not replace the six actual Run publication/browser checks.

Use a distinct output directory for the real rerun, pass `--input-layout raw_logs --analyzer-patch-sha256 <exact SHA>` to `run_trace_pipeline.py`, and reuse only the same immutable collected Run data. Record analyzer base SHA, patch SHA, model/cache provenance and final publication separately. Do not rename the original failed output or forge cache keys. Never push this patch to upstream during reproduction.

本目录 `.gitattributes` 仅豁免原始patch文件的Git空白提示：unified diff的空白context行必须保留，不能为文档格式检查改变已验证的4bbb补丁字节；SDK/分析/浏览器门禁均不受此属性影响。
