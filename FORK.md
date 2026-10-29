# Convex Swift 0.8.2, universal

This is [convex/convex-swift](https://github.com/convex/convex-swift) 0.8.2 with one change: its Rust library's
macOS slice is universal (`macos-arm64_x86_64`), so apps that use it can build for Intel Macs too. Upstream ships that
slice for Apple silicon only.

- **arm64:** upstream's `macos-arm64/libconvexmobile.a` from 0.8.2, byte for byte (SHA-256 bb9377d7159fcf890f133e4ec1f4f09991727dcd28352823d6a84ba7300251b8).
- **x86_64:** built from [convex/convex-mobile](https://github.com/convex/convex-mobile/tree/59081a707f3b13a7d3268e028e41c55316c46996) `rust/`, the source of
  0.8.2's library, with Rust 1.85.0 and its `Cargo.lock`, as upstream's `rust/build-ios.sh` builds its slices
  (SHA-256 8789d107a6d875fdece26e550660a7c59358895bdbce0ce7a3cf916a8a47396c). The Swift bindings generated from it are byte for byte the ones 0.8.2 ships; its C header and module map are
  byte for byte 0.8.2's.
- **Everything else** (the Swift sources, the iOS slices, the headers) is upstream's. The xcframework is a release
  download, [`libconvexmobile-rs.xcframework.zip`](https://github.com/computer-agent-labs/convex-swift/releases/download/0.8.2-universal.1/libconvexmobile-rs.xcframework.zip), which Package.swift takes by URL and checksum (0e3a928dba7c3932e93b40e133356d2e87e66b4fcd8e55bb1597d746c4360ade).

Built by this repository's `scripts/build-universal.sh` with Xcode 26.3 Build version 17C529, and checked by `scripts/verify-release.py`
before it was published. Use it with `.package(url: "https://github.com/computer-agent-labs/convex-swift", exact: "0.8.2-universal.1")`.
