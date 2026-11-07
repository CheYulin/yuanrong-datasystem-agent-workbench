# Scoped report publication tooling

These tools prepare and validate a publication package. **No remote webroot mutation or commit has been performed by this preparation task.** Deployment and commit are separate explicit commands; defaults are check-only. Do not run them until the final frozen actual report and independent browser/download QA are reviewed.

Target: `perf/openviking-yuanrong-e2e-20261106.html` plus its same-named asset directory. Experiment starts 2026-11-06; the current actual publication date is 2026-11-07 Asia/Shanghai. Filename date is the experiment identifier, not a substitute for publication metadata. `d`/`u` are the actual publication date; old research pages retain their original `d` and receive only a related-link revision `u`.

## 1. Fresh read-only baseline

```sh
python3 snapshot_site.py --ssh-host xqyun-32c32g --webroot /var/www/html \
  --output /tmp/ovyr-site-baseline-final
```

This reads under `/tmp/yche-homepage-publication.lock` and writes a tar/JSON snapshot outside the webroot. It captures the current CLAUDE/template/style, canonical SC keys, shared index+metadata (including gzip when present), two related HTML pages and SHA manifests, Git branch/head/dirty/staging state. It never pulls, resets, stages or pushes.

The inspected canonical perf groups are `trace`, `rpc`, `io`, `resource`, `bench`, `method`. Default is `trace` / `Trace 与延迟定位`. Preparation rechecks the selected group against the fresh snapshot; application rechecks it again against the live index.

## 2. Freeze actual artifacts and prepare a package

The final generator output root must contain the new page/assets and a complete `SHA256SUMS` under its asset directory. Use the artifact manifest's SHA as an explicit freeze input:

```sh
python3 prepare_publication.py \
  --baseline /tmp/ovyr-site-baseline-final \
  --artifact-root /tmp/ovyr-final-public \
  --expected-manifest-sha ACTUAL_FINAL_MANIFEST_SHA256 \
  --output /tmp/ovyr-publication-final \
  --group trace
```

Optional complete pipeline report:

```sh
  --pipeline-dir /path/to/actual/pipeline/report
```

Only that actual generated report directory is copied under `perf/<slug>/trace-report/`. It must have `index.html`; symlinks, raw logs, source/binary/config/key types and credential-like directory names are rejected. This is not permission to copy the entire lab, HTTP deployment, raw logs, configs or credentials. The publisher still must inspect the actual generated models for public suitability.

Declare every exact non-Git artifact explicitly, for example:

```sh
  --external-artifact perf/openviking-yuanrong-e2e-20261106/reproducible-scripts.tar.gz
```

Archives must already be sanitized source-only bundles. Their exact SHA remains in the published manifest and publication receipt; no global `git add -f` or ignore bypass is used. The only auto-approved ignored text case is a generated processed `.csv` inside the exact new report subtree; it is decoded and size-checked, then staged through an explicit path/blob list. Other ignored files cause a preflight failure unless declared as exact external artifacts. Large binary/media exclusions are exact paths, never glob-wide exceptions.

Preparation verifies every final artifact byte against the supplied manifest, optionally adds the pipeline subtree, rebuilds a complete published manifest, and emits:

- `plan.json`: all incoming hashes, baseline CAS hashes, exactly one new index/metadata record, artifact exclusions and dates.
- `incoming/`: only the new report subtree plus the two narrow related-page patches/manifests.
- `preview-index.html` and `preview-metadata.json`: reviewable shared-index changes.
- `format-check.txt`: isolated Git-index whitespace validation before deployment.
- `publication-package.tar.gz`: exact transfer package, no raw lab data or baseline secrets.

The two related pages receive one small experiment link each. The Provider review also gets the requested one-sentence clarification that current CacheFS caches read_dir(ls), stat, tree/glob/grep results while byte reads delegate to the backend. Neither historical code evidence nor version identities are rewritten. Each related SHA manifest changes only its HTML row.

## 3. Transfer, inspect and apply after final QA

Upload/extract the prepared package to a new directory under server `/tmp`, outside `/var/www/html`. First run check-only:

```sh
python3 /tmp/ovyr-publication-final/apply_publication.py \
  --package /tmp/ovyr-publication-final --webroot /var/www/html
```

After the parent has reviewed final QA and this check, add `--apply`. The apply step:

1. Acquires the shared publication lock and checks the complete incoming inventory/hash list.
2. Requires the new page and asset directory to be absent; compares every existing owned/shared baseline hash, including gzip files, before touching anything.
3. Preserves unrelated current index/metadata entries byte-for-byte outside the three own records; adds exactly one new record and revises only the two related `u` dates.
4. Saves existing owned/shared files to package `backup/` with `backup-manifest.json`, outside the webroot.
5. Copies all new assets into a temporary owned directory, atomically renames it, then installs the new page, related links and shared index/metadata. Index gzip and existing metadata/related HTML gzip are synchronized.
6. Verifies deployed bytes/decompressed gzip and writes `publication.json`.

Any CAS mismatch means refresh the baseline and regenerate the package; do not overwrite concurrent changes. If a mid-apply I/O error occurs, `publication-failure.json` lists what was written and the backup location. Do not replay blindly. Under the lock, compare current values to the known intended hashes before restoring only the listed backups; remove a newly created report subtree only after confirming its exact inventory matches this package and contains no extra files. Unknown concurrent content must be preserved.

## 4. Public and browser checks

```sh
python3 public_verify.py --package /tmp/ovyr-publication-final \
  --receipt /path/to/copied/publication.json \
  --output /tmp/ovyr-public-verification.json
```

The verifier checks all new and related artifact bytes, unique homepage registration and metadata semantics. HTML comparison removes only known reader/navigation injected asset elements plus terminal newline differences; it does not globally collapse source whitespace or hide arbitrary HTML changes. Static assets compare by SHA. Use the separate report/official-pipeline browser verifiers for actual rendering, navigation, responsive widths and downloads; this content check is not browser QA.

## 5. Scoped Git record, no push

On the server run `commit_publication.py` in check-only mode first, then `--commit` after the final deployment/public QA is accepted.

```sh
python3 /tmp/ovyr-publication-final/commit_publication.py \
  --package /tmp/ovyr-publication-final --webroot /var/www/html --commit
```

It refuses unrelated staging. New content uses an exact path/blob allowlist, excluding only explicitly declared digest-recorded artifacts. Shared index/metadata **and related HTML/manifests** are patched from HEAD before staging, so unrelated dirty worktree edits are preserved and are not swept into this commit. Each committed related manifest hashes its committed HEAD-derived HTML, while the deployed worktree manifest hashes the preserved worktree HTML. It verifies staged paths and whitespace, records the resulting commit, and **never pushes** existing unpublished history.

## Local tooling verification

`test_publication_local.py` exercises check-only, deploy, one-entry cardinality, narrow related patches, HEAD-derived commit, unrelated dirty-entry preservation and a real shared-index CAS rejection in a disposable `/tmp` Git site. It never contacts or changes the real publication webroot:

```sh
python3 test_publication_local.py --baseline /tmp/read-only-baseline \
  --artifact-root /tmp/unpublished-local-report --work-dir /tmp/new-local-publisher-test
```

The current preparation ran that integration check successfully, as well as Python syntax checks and read-only tests of the public HTML normalizer against both current research pages. These are tooling checks; final actual experiment/publication QA remains the parent's responsibility.

## Large report text: lossless Git snapshots

For the full Trace report, add `--snapshot-large-html-threshold 1024` to `prepare_publication.py`. Despite the compatibility flag name, this applies to large `.html`, `.json`, `.js`, `.css`, `.csv`, `.txt`, `.md`, `.svg` and `.map` files under this report's own asset subtree. Original complete files are deployed unchanged. They are **not** classified as external artifacts. The exact Git representation is stored in the report's own `git-snapshots/` directory, with `snapshot-manifest.json`, lossless gzip byte streams, source/representation SHA256 and sizes, a standalone restore program, and whitespace-normalized `.content.txt` for HTML body review. Script/style/template text is excluded from the review text, while the complete original HTML remains restorable.

Compressed streams above 95,000,000 bytes are split into ordered pieces; each tracked file must remain below 100,000,000 bytes. Only exact escaped original paths are appended to `.gitignore`; no extension glob is introduced. `.gitignore` participates in baseline CAS, outside-webroot backup and the scoped HEAD-derived commit, preserving unrelated dirty ignore edits. Before exclusion from Git, every compressed piece is checked and fully decompressed to the original SHA256/size, and deployed originals must match. Other generated assets are still tracked normally. Source inputs are read-only.

Restore a clean checkout (only absent original files are created):

```sh
python3 perf/openviking-yuanrong-e2e-20261106/git-snapshots/restore_snapshots.py \
  --root /path/to/site-checkout \
  --manifest /path/to/site-checkout/perf/openviking-yuanrong-e2e-20261106/git-snapshots/snapshot-manifest.json \
  --restore
```

The default command without `--restore` only verifies representations; `--require-originals` additionally requires installed originals. A differing existing target is rejected before any restore writes. `test_snapshots.py` covers synthetic HTML+JSON, forced multi-piece gzip, clean restore, differing-target refusal and unrelated HTML preservation. `test_publication_local.py --snapshot-threshold 1000` also covers a complete disposable-site deployment/commit/clean-clone restoration and preservation of unrelated dirty `.gitignore` edits. These are tool tests, not formal public-export validation. Use the actual frozen export and inspect its file inventory, compressed sizes and complete restoration receipts before publication.

Atomic installation uses an exclusively created, unpredictable `mkstemp` file in each target's own directory, then writes, flushes/fsyncs, sets mode and renames. Unknown old `.page.incoming` / `.name.ovyr-incoming` files or symlinks are left untouched; failure cleanup removes only the temp inode created by that call. Snapshot verification and restoration reject every symlink path component, including ancestors that happen to resolve within the root. The local integration fixture actually leaves stale files and a symlink pointing to an unrelated victim during apply, then checks all remain unchanged. The snapshot fixture separately verifies in-root ancestor symlink rejection before restoration.

完整发布后运行 `node validate_public_homepage.cjs --base-url https://yche.me --output /new/path/homepage-qa.json`，验证1440/390首页唯一条目、搜索/点击与两研究页实际关联。Playwright/Chrome可由 `OVYR_PLAYWRIGHT_MODULE` / `OVYR_CHROME_EXECUTABLE` 指定；工具只读，不改站点。

本批次以1024字节阈值对全部生成HTML作无损快照，保留上游模板原始空白。派生正文审阅文本仅规范末尾空行；原HTML/模型/补丁不作格式重写。原始4bbb补丁从源码包获取。

最终公网QA使用卡片内可见 `a.ctitle` 普通点击；旧页等待共享初始化和真实 `.content-area.ov-main`，新报告仍要求可见 `main.yche-compact-main`。首次两次测试定位失败按历史回执保留，验收预期不降。

最终验收补充交付使用 `prepare_delivery_addendum.py --base-package <已发布的准备包> --initial-publication <原发布回执> --source-bundle <最终源包> --readme <说明> --verification <验收摘要> --validator <已公测脚本> --output <新准备目录>`。它保留原006和所有Trace/data.json/data.js，生成最终源包/说明/记录/脚本，以及第6章入口和两旧页的版本化关联；`delivery-delta.tar.gz`仅传新增/变化的owned文件。远端先运行 `apply_delivery_delta.py --package <解压目录> --webroot /var/www/html`，核对CAS后加 `--apply`；保留初始/独立delta/final aggregate三类回执。它不写首页、元数据或.gitignore。失败时按receipt检查已写路径与备份，不盲目重放。独立临时fixture用 `python3 analysis-tools/test_delivery_addendum_independent.py`，可用 `OVYR_DELIVERY_TEST_RECEIPT` 指定仓库外回执路径。
