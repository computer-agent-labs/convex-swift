# Convex Swift 0.9.0, universal

This is [convex/convex-swift](https://github.com/convex/convex-swift) 0.9.0 with one change: its Rust library's
macOS slice is universal (`macos-arm64_x86_64`), so apps that use it can build for Intel Macs too. Upstream ships that
slice for Apple silicon only.

- **arm64:** upstream's `macos-arm64/libconvexmobile.a` from 0.9.0, byte for byte (SHA-256 28839265a56682af757d3fa38e3c7b1a180c9aa974046d9aadccf06fd3b3a861).
- **x86_64:** built from [convex/convex-mobile](https://github.com/convex/convex-mobile/tree/ab08207da4b0f37a59e46319bb0e03926cb134de) `rust/`, the source of
  0.9.0's library, with Rust 1.94.1 and its `Cargo.lock`, as upstream's `rust/build-ios.sh` builds its slices
  (SHA-256 b5fa8af82c4a076cb30152b40741612f835648a45e5deecb3c9090135fabb63a). The Swift bindings generated from it are the ones 0.9.0 ships, once both are formatted with swift-format (upstream formats them); its C header and module map are
  byte for byte 0.9.0's.
- **Everything else** (the Swift sources, the iOS slices, the headers) is upstream's. The xcframework is a release
  download, [`libconvexmobile-rs.xcframework.zip`](https://github.com/computer-agent-labs/convex-swift/releases/download/0.9.0-universal.1/libconvexmobile-rs.xcframework.zip), which Package.swift takes by URL and checksum (df1e435251a6baec98ac2e0d61e376a9de047ba6c8f6f55bb1a671fdd25f8a40).

Built by this repository's `scripts/build-universal.sh` with Xcode 26.3 Build version 17C529, and checked by `scripts/verify-release.py`
before it was published. Use it with `.package(url: "https://github.com/computer-agent-labs/convex-swift", exact: "0.9.0-universal.1")`.
