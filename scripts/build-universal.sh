#!/bin/zsh
# Makes one universal release of Convex Swift: upstream's release, unchanged but for its macOS library, which gains an
# x86_64 slice built from source beside upstream's own arm64 slice, kept byte for byte.
#
#   scripts/build-universal.sh --version 0.9.0 [--release 1] [--repo OWNER/NAME] [--out NEW_DIR] [--convex-mobile-commit SHA]
#
# 1. Clones convex/convex-swift at VERSION and checks its library is what this expects: an xcframework with exactly
#    ios-arm64, ios-arm64-simulator and an arm64-only macos-arm64, and a Package.swift taking it by path.
# 2. Works out what that library was built from (scripts/derive-pins.py): the convex/convex-mobile commit, the Rust
#    release, and convex-mobile's build script, which must be one reviewed here. Anything it can't tell stops the build.
# 3. Builds convex-mobile's rust/ crate at that commit for x86_64-apple-darwin only, as upstream's rust/build-ios.sh
#    builds its slices (`cargo build --lib --release --target …`), with that Rust release and the crate's Cargo.lock
#    (--locked). Source paths are remapped and archive dates zeroed, so the same inputs and Xcode give the same bytes.
# 4. Generates the Swift bindings from it and refuses unless they're the ones the release ships: the C header and module
#    map byte for byte, the Swift byte for byte or, as upstream formats it, the same once both go through swift-format.
# 5. lipo's upstream's arm64 library and the x86_64 one into one macOS slice and checks its arm64 part is still
#    upstream's file. The xcframework is upstream's, its macOS slice renamed macos-arm64_x86_64 (Info.plist edited to
#    match); the iOS slices and headers stay upstream's.
# 6. Zips it (deterministically: SwiftPM's checksum is the zip's SHA-256) and links a test program against the zip for
#    arm64 and x86_64.
# 7. Writes the release commit on top of upstream's tag: Package.swift takes the zip by URL and checksum (the binary is a
#    release download, never committed) under a one-line change notice, the xcframework folder goes, FORK.md says
#    what this is. Tagged VERSION-universal.RELEASE with a fixed author and date, so the same zip gives the same commit.
#
# Outputs in DIR: libconvexmobile-rs.xcframework.zip, release.bundle (the tag's commit, a git bundle on top of
# upstream's tag) and pins.json. scripts/verify-release.py checks them before anything is published.
#
# Rust is installed under /private/tmp/convex-universal-rust (below), and the x86_64 slice's C code (aws-lc) is
# compiled by Xcode's clang: the same inputs and the Xcode a release names give the same bytes on any Apple silicon Mac.
# scripts/compare-slices.py compares a rebuild with a release.
set -euo pipefail
HERE="${0:A:h}"

VERSION=""; RELEASE=1; REPO="${GITHUB_REPOSITORY:-computer-agent-labs/convex-swift}"; OUT="$PWD/out"; CM_COMMIT=""
while (( $# )); do
  case "$1" in
    --version) VERSION="${2:?}"; shift 2 ;;
    --release) RELEASE="${2:?}"; shift 2 ;;
    --repo) REPO="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    --convex-mobile-commit) CM_COMMIT="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
fail() { echo "error: $*" >&2; exit 1; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
[[ "$VERSION" =~ '^[0-9]+\.[0-9]+\.[0-9]+$' ]] || fail "--version must be a Convex Swift release like 0.9.0"
[[ "$RELEASE" =~ '^[1-9][0-9]*$' ]] || fail "--release must be a positive number"
[[ "$REPO" =~ '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' ]] || fail "--repo must be OWNER/NAME"
TAG="$VERSION-universal.$RELEASE"
LIB=convexmobile
XCF="lib${LIB}-rs.xcframework"
ZIP="$XCF.zip"
URL="https://github.com/$REPO/releases/download/$TAG/$ZIP"
TARGET=x86_64-apple-darwin
MIN_MACOS=10.15   # Package.swift's own minimum

OUT="${OUT:A}"
WORK="$OUT/work"
# Everything is made afresh in OUT, so it must be new or empty: nothing else is deleted.
[[ ! -e "$OUT" || -z "$(ls -A "$OUT")" ]] || fail "$OUT isn't empty: give a new or empty folder"
mkdir -p "$WORK"

echo "== convex-swift $VERSION"
SWIFT="$WORK/convex-swift"
git clone --quiet --filter=blob:none https://github.com/convex/convex-swift "$SWIFT"
git -C "$SWIFT" -c advice.detachedHead=false checkout --quiet "refs/tags/$VERSION"
slices=(${(o)$(cd "$SWIFT/$XCF" && print -l -- *(/))})
[[ "${slices[*]}" == "ios-arm64 ios-arm64-simulator macos-arm64" ]] \
  || fail "convex-swift $VERSION's xcframework has ${slices[*]}, not ios-arm64, ios-arm64-simulator and macos-arm64"
upstream_arm64="$SWIFT/$XCF/macos-arm64/lib$LIB.a"
[[ "$(lipo -archs "$upstream_arm64")" == arm64 ]] \
  || fail "convex-swift $VERSION's macOS library is $(lipo -archs "$upstream_arm64"), not arm64 only (does upstream ship x86_64 now?)"
[[ "$(grep -c 'path: "libconvexmobile-rs.xcframework"' "$SWIFT/Package.swift")" == 1 ]] \
  || fail "convex-swift $VERSION's Package.swift doesn't take the xcframework by one path"
UP="$WORK/upstream-$XCF"
cp -R "$SWIFT/$XCF" "$UP"

echo "== what its library was built from"
MOBILE="$WORK/convex-mobile"
git clone --quiet --filter=blob:none https://github.com/convex/convex-mobile "$MOBILE"
python3 -I "$HERE/derive-pins.py" "$SWIFT" "$VERSION" "$MOBILE" ${CM_COMMIT:+--convex-mobile-commit "$CM_COMMIT"} > "$OUT/pins.json"
pin() { python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$OUT/pins.json" "$1"; }
COMMIT="$(pin convexMobileCommit)"; RUST="$(pin rustToolchain)"; ARM64_SHA="$(pin arm64Sha256)"
cat "$OUT/pins.json"
git -C "$MOBILE" -c advice.detachedHead=false checkout --quiet "$COMMIT"

# Rust lives at one fixed path on every Mac, not in the home folder: the library carries the cargo binary's own path
# (uniffi_testing's env!("CARGO")), which no path remapping reaches, so a different path is different bytes.
RUST_ROOT=/private/tmp/convex-universal-rust
export RUSTUP_HOME="$RUST_ROOT/rustup" CARGO_HOME="$RUST_ROOT/cargo"
command -v rustup >/dev/null || fail "no rustup (https://rustup.rs)"
if ! rustup run "$RUST" rustc --version >/dev/null 2>&1; then
  rustup toolchain install "$RUST" --profile minimal --no-self-update
fi
rustup target add --toolchain "$RUST" "$TARGET" >/dev/null
# The library carries source paths (panic locations, C asserts): name them the same on every Mac. The two prefixes
# don't nest, so the order of the maps doesn't matter.
[[ "$WORK/" != "$CARGO_HOME/"* && "$CARGO_HOME/" != "$WORK/"* ]] || fail "CARGO_HOME ($CARGO_HOME) and $WORK nest"
maps=(-ffile-prefix-map="$WORK"=/work -ffile-prefix-map="$CARGO_HOME"=/cargo)
export RUSTFLAGS="--remap-path-prefix=$WORK=/work --remap-path-prefix=$CARGO_HOME=/cargo"
export CFLAGS="${maps[*]}" CXXFLAGS="${maps[*]}"
export CARGO_TARGET_DIR="$WORK/target"
export SOURCE_DATE_EPOCH="$(git -C "$MOBILE" log -1 --format=%ct)"
export ZERO_AR_DATE=1
unset MACOSX_DEPLOYMENT_TARGET

echo "== cargo build $TARGET (Rust $RUST, convex-mobile ${COMMIT:0:12})"
( cd "$MOBILE/rust" && MACOSX_DEPLOYMENT_TARGET="$MIN_MACOS" \
    rustup run "$RUST" cargo build --locked --lib --release --target "$TARGET" )
x86="$CARGO_TARGET_DIR/$TARGET/release/lib$LIB.a"
[[ -f "$x86" && "$(lipo -archs "$x86")" == x86_64 ]] || fail "no x86_64 $x86"

echo "== bindings"
gen="$WORK/uniffi"
( cd "$MOBILE/rust" && rustup run "$RUST" cargo run --quiet --locked --features=uniffi/cli --bin uniffi-bindgen \
    generate --no-format --library "$CARGO_TARGET_DIR/$TARGET/release/lib$LIB.dylib" --language swift --out-dir "$gen" )
# Unformatted (--no-format: uniffi-bindgen otherwise runs whatever `swiftformat` the Mac has, and GitHub's runners have
# one). Upstream runs the generated Swift through swift-format (default settings) for some releases (0.9.0), not others
# (0.8.2): the same as generated, or the same once both are formatted.
if cmp -s "$gen/$LIB.swift" "$SWIFT/Sources/UniFFI/$LIB.swift"; then
  BINDINGS="byte for byte the ones $VERSION ships"
else
  xcrun swift-format format "$gen/$LIB.swift" > "$WORK/generated-formatted.swift"
  xcrun swift-format format "$SWIFT/Sources/UniFFI/$LIB.swift" > "$WORK/upstream-formatted.swift"
  cmp -s "$WORK/generated-formatted.swift" "$WORK/upstream-formatted.swift" \
    || fail "the generated $LIB.swift differs from convex-swift $VERSION's Sources/UniFFI, even after swift-format"
  BINDINGS="the ones $VERSION ships, once both are formatted with swift-format (upstream formats them)"
fi
cmp -s "$gen/${LIB}FFI.h" "$UP/macos-arm64/Headers/${LIB}FFI.h" || fail "the generated ${LIB}FFI.h differs from $VERSION's"
cmp -s "$gen/${LIB}FFI.modulemap" "$UP/macos-arm64/Headers/module.modulemap" || fail "the generated module map differs from $VERSION's"

echo "== xcframework"
universal="$WORK/universal/lib$LIB.a"
mkdir -p "${universal:h}"
lipo -create "$upstream_arm64" "$x86" -output "$universal"
archs=(${(o)=$(lipo -archs "$universal")})
[[ "${archs[*]}" == "arm64 x86_64" ]] || fail "universal library has ${archs[*]}"
lipo -thin arm64 "$universal" -output "$WORK/universal/arm64-check.a"
[[ "$(sha "$WORK/universal/arm64-check.a")" == "$ARM64_SHA" ]] || fail "the universal library's arm64 slice isn't upstream's byte for byte"
# By hand rather than with `xcodebuild -create-xcframework`, which lists the slices in a different order each run.
NEWXCF="$WORK/xcf/$XCF"
mkdir -p "${NEWXCF:h}"
cp -R "$UP" "$NEWXCF"
mv "$NEWXCF/macos-arm64" "$NEWXCF/macos-arm64_x86_64"
cp "$universal" "$NEWXCF/macos-arm64_x86_64/lib$LIB.a"
python3 -I "$HERE/xcframework-plist.py" "$UP/Info.plist" > "$NEWXCF/Info.plist"

python3 -I - "${NEWXCF:h}" "$XCF" "$OUT/$ZIP" <<'EOF'
import os, sys, zipfile
base, name, out = sys.argv[1:]
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
  for d, dirs, files in os.walk(os.path.join(base, name)):
    dirs.sort()
    rel = os.path.relpath(d, base)
    i = zipfile.ZipInfo(rel + '/', (1980, 1, 1, 0, 0, 0)); i.external_attr = (0o40755 << 16) | 0x10
    z.writestr(i, b'')
    for f in sorted(files):
      i = zipfile.ZipInfo(os.path.join(rel, f), (1980, 1, 1, 0, 0, 0)); i.external_attr = 0o100644 << 16
      i.compress_type = zipfile.ZIP_DEFLATED
      with open(os.path.join(d, f), 'rb') as src:
        z.writestr(i, src.read(), compresslevel=9)
EOF
CHECKSUM="$(sha "$OUT/$ZIP")"

echo "== link test (arm64, x86_64)"
T="$WORK/linktest"
mkdir -p "$T/Sources/LinkTest" "$T/pkg"
git -C "$SWIFT" archive HEAD | tar -x -C "$T/pkg" -f -
rm -rf "$T/pkg/$XCF"
cp "$OUT/$ZIP" "$T/pkg/"
sed -i '' 's#path: "libconvexmobile-rs.xcframework"#path: "libconvexmobile-rs.xcframework.zip"#' "$T/pkg/Package.swift"
cat > "$T/Package.swift" <<'EOF'
// swift-tools-version: 5.10
import PackageDescription
let package = Package(name: "LinkTest", platforms: [.macOS("11.0")], dependencies: [.package(path: "pkg")],
  targets: [.executableTarget(name: "LinkTest", dependencies: [.product(name: "ConvexMobile", package: "pkg")])])
EOF
print -r -- 'import ConvexMobile
let client = ConvexClient(deploymentUrl: "https://example.convex.cloud")
_ = client' > "$T/Sources/LinkTest/main.swift"
for arch in arm64 x86_64; do
  ( cd "$T" && swift build -c release --arch "$arch" --scratch-path ".build-$arch" > "$WORK/linktest-$arch.log" 2>&1 ) \
    || { tail -20 "$WORK/linktest-$arch.log" >&2; fail "the test program doesn't link for $arch"; }
  ! grep -q 'ld: warning: ignoring file' "$WORK/linktest-$arch.log" || fail "the linker ignored part of the library for $arch"
done

echo "== release commit $TAG"
git -C "$SWIFT" rm -r --quiet "$XCF"
python3 -I "$HERE/release-package.py" "$SWIFT/Package.swift" "$URL" "$CHECKSUM" > "$WORK/Package.swift"
mv "$WORK/Package.swift" "$SWIFT/Package.swift"
X86_SHA="$(sha "$x86")"
XCODE="$(xcodebuild -version | tr '\n' ' ' | sed 's/ *$//')"
cat > "$SWIFT/FORK.md" <<EOF
# Convex Swift $VERSION, universal

This is [convex/convex-swift](https://github.com/convex/convex-swift) $VERSION with one change: its Rust library's
macOS slice is universal (\`macos-arm64_x86_64\`), so apps that use it can build for Intel Macs too. Upstream ships that
slice for Apple silicon only.

- **arm64:** upstream's \`macos-arm64/lib$LIB.a\` from $VERSION, byte for byte (SHA-256 $ARM64_SHA).
- **x86_64:** built from [convex/convex-mobile]($( print -r -- "https://github.com/convex/convex-mobile/tree/$COMMIT" )) \`rust/\`, the source of
  $VERSION's library, with Rust $RUST and its \`Cargo.lock\`, as upstream's \`rust/build-ios.sh\` builds its slices
  (SHA-256 $X86_SHA). The Swift bindings generated from it are $BINDINGS; its C header and module map are
  byte for byte $VERSION's.
- **Everything else** (the Swift sources, the iOS slices, the headers) is upstream's. The xcframework is a release
  download, [\`$ZIP\`]($URL), which Package.swift takes by URL and checksum ($CHECKSUM).

Built by this repository's \`scripts/build-universal.sh\` with $XCODE, and checked by \`scripts/verify-release.py\`
before it was published. Use it with \`.package(url: "https://github.com/$REPO", exact: "$TAG")\`.
EOF
STAMP="$(git -C "$SWIFT" log -1 --format=%cI "refs/tags/$VERSION")"
git -C "$SWIFT" add -A
GIT_AUTHOR_NAME="github-actions[bot]" GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com" \
GIT_COMMITTER_NAME="github-actions[bot]" GIT_COMMITTER_EMAIL="41898282+github-actions[bot]@users.noreply.github.com" \
GIT_AUTHOR_DATE="$STAMP" GIT_COMMITTER_DATE="$STAMP" \
  git -C "$SWIFT" -c commit.gpgsign=false commit --quiet -m "Convex Swift $VERSION with a universal macOS library (arm64 + x86_64)"
git -C "$SWIFT" tag "$TAG"
git -C "$SWIFT" bundle create --quiet "$OUT/release.bundle" "refs/tags/$TAG" "^refs/tags/$VERSION"
python3 -I - "$OUT/pins.json" "$TAG" "$CHECKSUM" "$X86_SHA" "$(git -C "$SWIFT" rev-parse HEAD)" "$XCODE" <<'EOF'
import json, sys
path, tag, checksum, x86, commit, xcode = sys.argv[1:]
pins = json.load(open(path))
pins.update(tag=tag, checksum=checksum, x86Sha256=x86, tagCommit=commit, xcode=xcode)
json.dump(pins, open(path, 'w'), indent=1)
EOF

echo
echo "$TAG: commit $(git -C "$SWIFT" rev-parse --short HEAD), $ZIP $(stat -f %z "$OUT/$ZIP") bytes, checksum $CHECKSUM"
echo "arm64 (upstream's) $ARM64_SHA; x86_64 $X86_SHA"
