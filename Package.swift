// swift-tools-version: 5.10
// The swift-tools-version declares the minimum version of Swift required to build this package.

import PackageDescription

// Changed in computer-agent-labs/convex-swift: the binary target below is a release download with a universal macOS slice (FORK.md).
let binaryTarget: Target = .binaryTarget(
  name: "ConvexMobileCoreRS",
  url: "https://github.com/computer-agent-labs/convex-swift/releases/download/0.8.2-universal.1/libconvexmobile-rs.xcframework.zip",
  checksum: "0e3a928dba7c3932e93b40e133356d2e87e66b4fcd8e55bb1597d746c4360ade"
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
