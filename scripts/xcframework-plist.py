#!/usr/bin/env python3
"""Prints upstream's xcframework Info.plist with its macOS slice made universal: the `macos-arm64` entry renamed
`macos-arm64_x86_64`, with x86_64 beside arm64. Nothing else changes. Used by build-universal.sh to write it and by
verify-release.py to check it.

    scripts/xcframework-plist.py UPSTREAM_INFO_PLIST
"""
import plistlib
import sys


def universal(info):
  mac = [lib for lib in info.get('AvailableLibraries', []) if lib.get('LibraryIdentifier') == 'macos-arm64']
  if len(mac) != 1 or mac[0].get('SupportedPlatform') != 'macos' or mac[0].get('SupportedArchitectures') != ['arm64'] \
      or 'SupportedPlatformVariant' in mac[0]:
    sys.exit("error: upstream's Info.plist has no single arm64-only macos-arm64 slice")
  mac[0]['LibraryIdentifier'] = 'macos-arm64_x86_64'
  mac[0]['SupportedArchitectures'] = ['arm64', 'x86_64']
  return info


def main():
  with open(sys.argv[1], 'rb') as f:
    info = plistlib.load(f)
  sys.stdout.buffer.write(plistlib.dumps(universal(info), sort_keys=True))


if __name__ == '__main__':
  main()
