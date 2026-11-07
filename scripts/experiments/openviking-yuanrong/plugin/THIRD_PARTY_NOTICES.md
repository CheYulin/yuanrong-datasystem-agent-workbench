# Source provenance and retained upstream license texts

This file records source origins and preserves the upstream documents; it does not determine legal applicability or replace the upstream terms.

## OpenViking

Official current source: `volcengine/OpenViking` commit `b8e88959f3ab437b4d08514eceaa7221cca470dc`.

- The three Lua bodies embedded in `script_sources.h` are exact text from `crates/ragfs/src/cache/wrapper.rs`: `ragfs.cache.query.begin_fill.v1`, `ragfs.cache.query.fill_if_epoch.v1`, `ragfs.cache.query.delete_bucket.v1`.
- `reference-interface/openviking_cache_provider_v1.h` is an unchanged copy of `crates/ragfs/include/openviking_cache_provider_v1.h` for provenance. The CMake build uses the explicitly supplied current OpenViking include directory, not an implicit substitute.
- The official repository root `LICENSE` text is retained verbatim in both `LICENSE` and `LICENSE.OpenViking.current` (GNU Affero General Public License v3 text).
- The `crates/LICENSE` text is retained verbatim in `LICENSE.OpenViking.crates.current` (Apache License 2.0 text). The relevant Cargo crate metadata also declares Apache-2.0. Both original documents are kept without inferring that one cancels or overrides the other.

Historical reference: `tuofang/OpenViking` commit `ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292`, connected to public PR https://github.com/volcengine/OpenViking/pull/2520.

- The reference implementation informs the SDK adaptation/protocol mapping. It is not the user's private SDK or library.
- Its exact root `LICENSE` and `crates/LICENSE` texts are retained as `LICENSE.OpenViking.reference` and `LICENSE.OpenViking.crates.reference`, respectively.

The new adapter does not claim that all material in this source bundle was independently authored or that all components share one license.

## DataSystem

The build consumes the public DataSystem SDK from `openeuler/yuanrong-datasystem` commit `5693607ffadabd4a450e3bceca93ee7373d8defd`. Original SDK headers retain their own copyright/license notices and are supplied by the SDK build, not rewritten here. The historical native validation separately uses the explicitly recorded rc44 SDK/Worker build, not the current SDK ABI.

## nlohmann/json

`vendor/nlohmann/json.hpp` is the unchanged v3.11.3 public single header. Its embedded copyright and MIT license notice are retained. SHA-256: `9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6`.

See `SOURCE-SHA256SUMS` for exact file bytes. Binary hashes and runtime receipts remain separate from documentation/source-attribution updates.
