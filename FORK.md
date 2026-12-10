# Convex Swift, universal

This repository republishes each [convex/convex-swift](https://github.com/convex/convex-swift) release with one change:
its Rust library's macOS slice is universal (arm64 + x86_64), so apps that use it can also build for Intel Macs. Upstream
ships that slice for Apple silicon only ([convex/convex-mobile#18](https://github.com/convex/convex-mobile/issues/18)).

## Using it

Take the release tag that matches the Convex Swift version you want:

```swift
.package(url: "https://github.com/computer-agent-labs/convex-swift", exact: "0.9.0-universal.1")
```

`<version>-universal.<n>` is Convex Swift `<version>`. `<n>` counts our own releases of it: a new one only if our build
changes. Each release's `FORK.md` says exactly what's in it.

## What a release is

One commit on top of upstream's release tag, nothing else changed:

- **arm64 is upstream's.** The macOS library's arm64 part is upstream's file, byte for byte; the release checks its
  SHA-256 twice.
- **x86_64 is built from upstream's source.** From the convex/convex-mobile commit that upstream's library was built
  from, with the same Rust release and the crate's `Cargo.lock`, as upstream's `rust/build-ios.sh` builds its slices.
  The Swift bindings generated from it must be the ones upstream ships (the C header byte for byte).
- **Everything else is upstream's:** the Swift sources, the iOS slices, the headers.
- **The xcframework is a release download**, which `Package.swift` takes by URL and checksum, under a one-line notice
  that this repository changed it. Nothing large is committed.

## How releases are made

[`.github/workflows/universal-release.yml`](.github/workflows/universal-release.yml) checks daily for a new upstream
release (and runs by hand for one version):

1. [`scripts/build-universal.sh`](scripts/build-universal.sh) works out what upstream's library was built from
   ([`scripts/derive-pins.py`](scripts/derive-pins.py)): the convex-mobile commit (the one that records the release in
   its `ios` submodule, with `rust/` unchanged since the library build), the Rust release (named inside upstream's
   library), and convex-mobile's build script, which must be one reviewed here. It builds the x86_64 slice, checks it,
   links a test program for both chips, and makes the release commit and zip. This job has read access only.
2. [`scripts/verify-release.py`](scripts/verify-release.py) checks all of it against upstream again, in the job that
   publishes: the commit changes only `Package.swift`'s binary target and adds `FORK.md`, and the zip is upstream's
   xcframework file for file but for the universal macOS library, whose arm64 part is upstream's.
3. Only then is the tag pushed and a draft release made with the zip. The draft's zip is checked, then published:
   releases here are immutable, so once published neither the tag nor the zip can change. The download is checked
   again.

Anything it can't work out, or any check that fails, stops the release: nothing is published, and the workflow run says
why. A change in upstream's build process (a new `build-ios.sh`, a different xcframework layout, or upstream shipping
x86_64 itself) needs a person.

## Keeping it running

- **The daily run can stop.** GitHub turns off a public repository's scheduled workflows after 60 days with no activity
  in it, and Convex's releases can be further apart than that. Before you rely on a new upstream release being here,
  check the workflow is enabled (Actions tab), or run it by hand for that version.
- **A release that can't be made** (its build fails for a reason that needs upstream or a person) would hold back every
  newer one, since a run takes the oldest. Add it to `SKIP` in [`scripts/plan.py`](scripts/plan.py), with why; a manual
  run for that version still tries it.
- **The Xcode it builds with is pinned** (`DEVELOPER_DIR` in the workflow, named in each release's `FORK.md`). When
  GitHub's runner image drops that Xcode, the build fails: move it to one the image has. Releases made with different
  Xcode releases differ in their C objects, not their Rust ones.
- **Tags don't move.** Releases are immutable: a published release's tag and zip are locked, and a deleted one's tag
  name can't be used again. A release that needs changing gets a new `<n>`.

## Checking a release yourself

Builds are reproducible: Rust is installed at one fixed path, source paths are remapped and archive dates zeroed, so
the same inputs give the same Rust objects on any Apple silicon Mac, and the same Xcode gives the same C objects too.
To check a release's x86_64 slice, rebuild it (`scripts/build-universal.sh --version <version> --out DIR`, with the
release's `--release` number) and compare:

```sh
scripts/compare-slices.py <release zip's>/macos-arm64_x86_64/libconvexmobile.a DIR/work/target/x86_64-apple-darwin/release/libconvexmobile.a
```

With `--same-xcode`, built with the Xcode the release names, it passes only when every object is the same: the full
check. Without it, it checks the Rust objects only and nothing about the C ones (aws-lc, the crypto and TLS).
