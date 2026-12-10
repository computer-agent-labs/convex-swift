#!/usr/bin/env python3
"""Picks the next Convex Swift release to make universal, for the release workflow. Prints GitHub Actions outputs:
`version=…` and `release=…`, both empty when there's nothing to do.

With VERSION (and RELEASE, default 1) in the environment, it's that one, and it fails if a release with that tag
already exists here. Otherwise it's the oldest of convex/convex-swift's published releases (not drafts or pre-releases,
plain X.Y.Z tags) at or after FLOOR that has no published X.Y.Z-universal.N release here yet and isn't in SKIP, as
release 1. One per run: the next run takes the next. Only published releases count as done: a tag a stopped run left
without one is made again (the publish job pushes the same commit to it, or fails if it's another).
Reads GitHub's API with GH_TOKEN; GITHUB_REPOSITORY names this repository.
"""
import json
import os
import re
import sys
import urllib.request

UPSTREAM = 'convex/convex-swift'
# The first release made universal here; older ones aren't.
FLOOR = (0, 8, 2)
# Releases the daily run passes over, each with why: one that can't be made (its build failed for a reason that needs
# upstream or a person) would otherwise hold back every newer one. A manual run for the version still tries it.
SKIP = {
  # '0.9.1': 'why',
}
PLAIN = re.compile(r'(\d+)\.(\d+)\.(\d+)')


def api(path):
  out, url = [], f'https://api.github.com/{path}?per_page=100'
  while url:
    request = urllib.request.Request(url, headers={'Authorization': f'Bearer {os.environ["GH_TOKEN"]}',
                                                   'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(request, timeout=30) as response:
      out += json.load(response)
      links = response.headers.get('Link') or ''
    url = next((part.split(';')[0].strip(' <>') for part in links.split(',') if 'rel="next"' in part), None)
  return out


def main():
  repo = os.environ['GITHUB_REPOSITORY']
  ours = api(f'repos/{repo}/releases')   # drafts included: the token can see them
  version, release = os.environ.get('VERSION', '').strip(), os.environ.get('RELEASE', '').strip() or '1'
  if version:
    if not PLAIN.fullmatch(version) or not re.fullmatch(r'[1-9]\d*', release):
      sys.exit(f'error: version must be like 0.9.0 and release a positive number (got {version!r}, {release!r})')
    if any(r['tag_name'] == f'{version}-universal.{release}' for r in ours):
      sys.exit(f'error: a release {version}-universal.{release} already exists here: give the next release number')
  else:
    upstream = []
    for r in api(f'repos/{UPSTREAM}/releases'):
      m = PLAIN.fullmatch(r['tag_name'])
      if m and not r['draft'] and not r['prerelease'] and tuple(map(int, m.groups())) >= FLOOR:
        upstream.append(tuple(map(int, m.groups())))
    done = {tuple(map(int, m.groups())) for r in ours
            if not r['draft'] and (m := re.fullmatch(r'(\d+)\.(\d+)\.(\d+)-universal\.\d+', r['tag_name']))}
    skipped = {tuple(map(int, v.split('.'))) for v in SKIP}
    todo = sorted(set(upstream) - done - skipped)
    version = '.'.join(map(str, todo[0])) if todo else ''
    release = '1' if todo else ''
    print(f'upstream releases since {".".join(map(str, FLOOR))}: {len(set(upstream))}, to do: '
          f'{", ".join(".".join(map(str, v)) for v in todo) or "none"}'
          f'{", skipped: " + ", ".join(sorted(SKIP)) if SKIP else ""}', file=sys.stderr)
  print(f'version={version}')
  print(f'release={release}')


if __name__ == '__main__':
  main()
