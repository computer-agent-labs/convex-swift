// swift-tools-version: 5.10
// The swift-tools-version declares the minimum version of Swift required to build this package.

import PackageDescription

// Changed in computer-agent-labs/convex-swift: the binary target below is a release download with a universal macOS slice (FORK.md).
let binaryTarget: Target = .binaryTarget(
  name: "ConvexMobileCoreRS",
  url: "https://github.com/computer-agent-labs/convex-swift/releases/download/0.9.0-universal.1/libconvexmobile-rs.xcframework.zip",
  checksum: "df1e435251a6baec98ac2e0d61e376a9de047ba6c8f6f55bb1a671fdd25f8a40"
)

let package = Package(
  name: "ConvexMobile",
  platforms: [
    .iOS(.v13),
    .macOS(.v10_15),
  ],
  products: [
    // Products define the executables and libraries a package produces, making them visible to other packages.
    .library(
      name: "ConvexMobile",
      targets: ["ConvexMobile"])
  ],
  targets: [
    binaryTarget,
    // Targets are the basic building blocks of a package, defining a module or a test suite.
    // Targets can depend on other targets in this package and products from dependencies.
    .target(
      name: "ConvexMobile",
      dependencies: [.target(name: "UniFFI")]),
    .target(
      name: "UniFFI",
      dependencies: [.target(name: "ConvexMobileCoreRS")],
      path: "Sources/UniFFI"),
    .testTarget(
      name: "ConvexMobileTests",
      dependencies: ["ConvexMobile"]),
  ]
)
