#!/usr/bin/env python3
"""Checks a universal release that scripts/build-universal.sh made, against upstream itself, before it's published.

    scripts/verify-release.py OUT UPSTREAM_GIT REPO TAG

OUT is build-universal.sh's output folder (the zip, release.bundle, pins.json); UPSTREAM_GIT a full clone of
convex/convex-swift (bare is fine), into which the release's tag is fetched from the bundle, ready to push; REPO is
OWNER/NAME of this repository; TAG the release the workflow planned, VERSION-universal.N (the build's own pins.json
must say the same). It runs where publishing happens, apart from the build (which runs other people's build
scripts), and fails unless:

- TAG's commit is one commit on top of upstream's VERSION tag;
- that commit only adds FORK.md, deletes the xcframework folder and changes Package.swift's binary target from the path
  to this release's zip URL and its checksum, under the change notice (scripts/release-package.py), nothing else;
- the zip's SHA-256 is that checksum, and its xcframework is upstream's file for file: the iOS slices, headers and every
  other file byte for byte, Info.plist with only the macOS slice renamed and given x86_64, and the macOS library
  arm64 + x86_64 with an arm64 part that is upstream's library byte for byte.
"""
import hashlib
import importlib.util
import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import zipfile

XCF = 'libconvexmobile-rs.xcframework'
ZIP = XCF + '.zip'
LIB = 'libconvexmobile.a'
HERE = os.path.dirname(os.path.abspath(__file__))


def fail(message):
  sys.exit(f'error: {message}')


def git(repo, *args, binary=False):
  out = subprocess.run(['git', '-C', repo, *args], check=True, capture_output=True).stdout
  return out if binary else out.decode().strip()


def sha(data):
  return hashlib.sha256(data).hexdigest()


def tool(name):
  spec = importlib.util.spec_from_file_location(name.replace('-', '_'), os.path.join(HERE, f'{name}.py'))
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


def main():
  out, up, repo, tag = sys.argv[1:5]
  m = re.fullmatch(r'(\d+\.\d+\.\d+)-universal\.([1-9]\d*)', tag)
  if not m:
    fail(f'tag {tag!r} isn\'t VERSION-universal.N')
  version = m.group(1)
  with open(os.path.join(out, 'pins.json')) as f:
    pins = json.load(f)
  if pins.get('tag') != tag or pins.get('version') != version:
    fail(f"the build made {pins.get('tag')!r} ({pins.get('version')!r}), not the planned {tag}")
  url = f'https://github.com/{repo}/releases/download/{tag}/{ZIP}'

  with open(os.path.join(out, ZIP), 'rb') as f:
    zip_bytes = f.read()
  checksum = sha(zip_bytes)
  if checksum != pins['checksum']:
    fail(f'the zip is {checksum}, pins.json says {pins["checksum"]}')

  # The commit.
  bundle = os.path.join(out, 'release.bundle')
  git(up, 'bundle', 'verify', '--quiet', bundle)
  git(up, 'fetch', '--quiet', bundle, f'refs/tags/{tag}:refs/tags/{tag}')
  base = git(up, 'rev-parse', f'refs/tags/{version}^{{commit}}')
  commit = git(up, 'rev-parse', f'refs/tags/{tag}^{{commit}}')
  parents = git(up, 'log', '-1', '--format=%P', commit).split()
  if parents != [base]:
    fail(f'{tag} ({commit[:12]}) isn\'t one commit on top of upstream {version} ({base[:12]})')
  upstream_files = git(up, 'ls-tree', '-r', '--name-only', base, '--', XCF).splitlines()
  expected = {('A', 'FORK.md'), ('M', 'Package.swift')} | {('D', p) for p in upstream_files}
  changes = set()
  for line in git(up, 'diff', '--no-renames', '--name-status', base, commit).splitlines():
    status, path = line.split('\t', 1)
    changes.add((status, path))
  if changes != expected:
    fail(f'{tag} changes more or less than expected: extra {sorted(changes - expected)[:5]}, '
         f'missing {sorted(expected - changes)[:5]}')
  old = git(up, 'show', f'{base}:Package.swift', binary=True).decode()
  want = tool('release-package').release(old, url, checksum)
  if git(up, 'show', f'{commit}:Package.swift', binary=True).decode() != want:
    fail(f"{tag}'s Package.swift isn't upstream's with only the binary target moved to {url} and {checksum}")

  # The zip.
  with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(os.path.join(out, ZIP)) as z:
    names = [i.filename for i in z.infolist() if not i.is_dir()]
    for name in names:
      parts = name.split('/')
      if name.startswith('/') or '..' in parts or parts[0] != XCF:
        fail(f'the zip has an unexpected path: {name!r}')
    def ours(path):
      return path.replace(f'{XCF}/macos-arm64/', f'{XCF}/macos-arm64_x86_64/', 1)
    want_names = {ours(p): p for p in upstream_files}
    if set(names) != set(want_names):
      fail(f'the zip\'s files differ from upstream\'s: extra {sorted(set(names) - set(want_names))[:5]}, '
           f'missing {sorted(set(want_names) - set(names))[:5]}')
    plists = tool('xcframework-plist')
    arm64_sha = None
    for name in names:
      data = z.read(name)
      upstream = git(up, 'show', f'{base}:{want_names[name]}', binary=True)
      if name == f'{XCF}/Info.plist':
        if plistlib.loads(data) != plists.universal(plistlib.loads(upstream)):
          fail('the xcframework Info.plist is more than upstream\'s with the macOS slice made universal')
      elif name == f'{XCF}/macos-arm64_x86_64/{LIB}':
        lib = os.path.join(tmp, LIB)
        with open(lib, 'wb') as f:
          f.write(data)
        archs = sorted(subprocess.run(['lipo', '-archs', lib], check=True, capture_output=True, text=True).stdout.split())
        if archs != ['arm64', 'x86_64']:
          fail(f'the macOS library has {archs}')
        thin = os.path.join(tmp, 'arm64.a')
        subprocess.run(['lipo', '-thin', 'arm64', lib, '-output', thin], check=True)
        with open(thin, 'rb') as f:
          arm64_sha = sha(f.read())
        if arm64_sha != sha(upstream) or arm64_sha != pins['arm64Sha256']:
          fail(f"the macOS library's arm64 part ({arm64_sha}) isn't upstream's ({sha(upstream)})")
      elif data != upstream:
        fail(f'{name} isn\'t upstream\'s byte for byte')
    if not arm64_sha:
      fail('the zip has no macOS library')
  print(f'{tag}: verified ({commit[:12]} on {version}; zip {checksum}; arm64 upstream\'s {arm64_sha[:16]}…)')


if __name__ == '__main__':
  main()
