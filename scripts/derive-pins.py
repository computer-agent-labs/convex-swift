#!/usr/bin/env python3
"""Works out, from a Convex Swift release alone, what its Rust library was built from, or fails saying why.

    scripts/derive-pins.py SWIFT_CHECKOUT VERSION MOBILE_CHECKOUT [--convex-mobile-commit SHA]

SWIFT_CHECKOUT is a clone of convex/convex-swift, MOBILE_CHECKOUT one of convex/convex-mobile (both with their full
commit history; blobless is fine). Prints JSON:

- libraryCommit: the last convex-swift commit at or before VERSION that changed libconvexmobile-rs.xcframework.
- convexMobileCommit: the convex-mobile commit whose rust/ that library was built from. convex-mobile records each
  Swift release in its `ios` submodule ("Update ios submodule"), so the first convex-mobile commit whose `ios` is
  VERSION names the source. It counts only if rust/ is the same there as in the newest convex-mobile commit from before
  the library was committed (so nothing in rust/ changed between the build and the release). When the library commit's
  message names a convex-mobile commit (0.8.1's does), its rust/ must be the same too, and it's the one used.
- rustToolchain: the Rust release named by every object in upstream's macOS arm64 library (its `.comment`).
- arm64Sha256: upstream's macOS arm64 library.
- buildScriptSha256: convex-mobile's rust/build-ios.sh at that commit, which must be one reviewed here (KNOWN_BUILD_SCRIPTS):
  a different build process stops the release until someone has read it.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

XCF = 'libconvexmobile-rs.xcframework'
# rust/build-ios.sh as reviewed: it builds each Apple target with `cargo build --lib --release --target T`, generates
# the Swift bindings with uniffi-bindgen and makes the xcframework (ios-arm64, ios-arm64-simulator, macos-arm64).
KNOWN_BUILD_SCRIPTS = {
  'fb9b8eec48db9aef36910b5dfbf53cebfeb877ed31d739bedd3cb798970f1f41',  # convex-mobile 59081a7 … ab08207 (0.8.1-0.9.0)
}


def fail(message):
  sys.exit(f'error: {message}')


def git(repo, *args):
  return subprocess.run(['git', '-C', repo, *args], check=True, capture_output=True, text=True).stdout.strip()


def rust_tree(mobile, commit):
  try:
    return git(mobile, 'rev-parse', f'{commit}:rust')
  except subprocess.CalledProcessError:
    fail(f'convex-mobile {commit} has no rust/ folder')


def main():
  parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
  parser.add_argument('swift')
  parser.add_argument('version')
  parser.add_argument('mobile')
  parser.add_argument('--convex-mobile-commit', help="only when it can't be derived; it must still match")
  args = parser.parse_args()
  swift, mobile, version = args.swift, args.mobile, args.version

  release = git(swift, 'rev-parse', f'refs/tags/{version}^{{commit}}')
  library = git(swift, 'log', '-1', '--format=%H', release, '--', XCF)
  if not library:
    fail(f'convex-swift {version} has no {XCF} commit')
  library_time = int(git(swift, 'log', '-1', '--format=%ct', library))
  message = git(swift, 'log', '-1', '--format=%B', library)

  main_ref = 'refs/remotes/origin/main'
  recorded = None
  for line in git(mobile, 'rev-list', '--reverse', main_ref, '--', 'ios').splitlines():
    entry = git(mobile, 'ls-tree', line, 'ios').split()
    if len(entry) >= 3 and entry[1] == 'commit' and entry[2] == release:
      recorded = line
      break
  if not recorded:
    fail(f"no convex-mobile commit records convex-swift {version} ({release[:12]}) in its ios submodule: can't tell "
         'what its library was built from')
  before = git(mobile, 'rev-list', '-1', f'--before={library_time}', main_ref)
  if not before:
    fail('convex-mobile has no commit from before the library was committed')
  if rust_tree(mobile, before) != rust_tree(mobile, recorded):
    fail(f'rust/ changed in convex-mobile between the library build ({before[:12]}, the last commit before '
         f'{library[:12]}) and the release ({recorded[:12]}): its library may not be that rust/')
  chosen = recorded
  named = sorted(set(re.findall(r'\b[0-9a-f]{40}\b', message)))
  if len(named) > 1:
    fail(f'the library commit {library[:12]} names more than one commit: {named}')
  for candidate, what in ((named[0] if named else None, 'the library commit names'),
                          (args.convex_mobile_commit, 'was given')):
    if not candidate:
      continue
    try:
      full = git(mobile, 'rev-parse', f'{candidate}^{{commit}}')
    except subprocess.CalledProcessError:
      fail(f'convex-mobile has no commit {candidate} ({what})')
    if rust_tree(mobile, full) != rust_tree(mobile, recorded):
      fail(f'rust/ at {full[:12]} ({what}) differs from the release\'s ({recorded[:12]})')
    chosen = full

  build_script = subprocess.run(['git', '-C', mobile, 'show', f'{chosen}:rust/build-ios.sh'], check=True,
                                capture_output=True).stdout
  build_sha = hashlib.sha256(build_script).hexdigest()
  if build_sha not in KNOWN_BUILD_SCRIPTS:
    fail(f"convex-mobile's rust/build-ios.sh at {chosen[:12]} isn't one reviewed here ({build_sha}): read what changed "
         'and, if this build still matches it, add its hash to KNOWN_BUILD_SCRIPTS')

  arm64 = os.path.join(swift, XCF, 'macos-arm64', 'libconvexmobile.a')
  with open(arm64, 'rb') as f:
    data = f.read()
  versions = sorted(set(m.decode() for m in re.findall(rb'rustc version (\d+\.\d+\.\d+)', data)))
  if len(versions) != 1:
    fail(f"upstream's macOS arm64 library names {versions or 'no'} Rust release(s); expected exactly one")

  json.dump({'version': version, 'releaseCommit': release, 'libraryCommit': library, 'convexMobileCommit': chosen,
             'rustToolchain': versions[0], 'arm64Sha256': hashlib.sha256(data).hexdigest(),
             'buildScriptSha256': build_sha}, sys.stdout, indent=1)
  print()


if __name__ == '__main__':
  main()
