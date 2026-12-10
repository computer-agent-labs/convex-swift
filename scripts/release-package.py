#!/usr/bin/env python3
"""Prints upstream's Package.swift as a universal release has it: the binary target taken by URL and checksum instead
of by path, with a one-line notice above it that this repository changed it (Apache-2.0, section 4(b)). Nothing else
changes. Used by build-universal.sh to write it and by verify-release.py to check it.

    scripts/release-package.py UPSTREAM_PACKAGE_SWIFT URL CHECKSUM
"""
import sys

NOTICE = ('// Changed in computer-agent-labs/convex-swift: the binary target below is a release download with a '
          'universal macOS slice (FORK.md).\n')
TARGET = 'let binaryTarget: Target = .binaryTarget(\n'
PATH = '  path: "libconvexmobile-rs.xcframework"\n'


def release(text, url, checksum):
  if text.count(TARGET) != 1 or text.count(PATH) != 1 or text.index(PATH) < text.index(TARGET):
    sys.exit("error: upstream's Package.swift doesn't have the one binary target taking the xcframework by path")
  return text.replace(TARGET, NOTICE + TARGET).replace(PATH, f'  url: "{url}",\n  checksum: "{checksum}"\n')


def main():
  with open(sys.argv[1]) as f:
    sys.stdout.write(release(f.read(), sys.argv[2], sys.argv[3]))


if __name__ == '__main__':
  main()
