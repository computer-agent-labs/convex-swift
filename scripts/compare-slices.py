#!/usr/bin/env python3
"""Compares two builds of the same static library (a release's x86_64 slice and a rebuild of it), object by object.

    scripts/compare-slices.py RELEASE.a REBUILD.a [--same-xcode]

Either may be universal: the x86_64 slice is taken. It prints how many Rust objects (`*.rcgu.o`) and other objects (the
C code: aws-lc, the crypto and TLS) are the same, and names the ones that differ.

- With --same-xcode (both built with the Xcode the release names): passes only when every object is the same. This is
  the full check.
- Without it: passes when every Rust object is the same, and checks nothing about the C objects (any difference
  there passes, not only one a different Xcode explains).

The archive's symbol table is not compared (it follows from the objects).
"""
import hashlib
import subprocess
import sys
import tempfile


def thin(path, tmp):
  archs = subprocess.run(['lipo', '-archs', path], check=True, capture_output=True, text=True).stdout.split()
  if archs == ['x86_64']:
    return path
  if 'x86_64' not in archs:
    sys.exit(f'error: {path} has no x86_64 slice ({archs})')
  out = f'{tmp}/{abs(hash(path))}.a'
  subprocess.run(['lipo', '-thin', 'x86_64', path, '-output', out], check=True)
  return out


def members(path):
  with open(path, 'rb') as f:
    data = f.read()
  if data[:8] != b'!<arch>\n':
    sys.exit(f'error: {path} is not an ar archive')
  i, out = 8, []
  while i < len(data):
    header = data[i:i + 60]
    name, size = header[:16].decode().strip(), int(header[48:58])
    body = data[i + 60:i + 60 + size]
    if name.startswith('#1/'):
      n = int(name[3:])
      name, body = body[:n].rstrip(b'\0').decode(), body[n:]
    if not name.startswith('__.SYMDEF'):
      out.append((name, hashlib.sha256(body).hexdigest()))
    i += 60 + size + (size % 2)
  return out


def main():
  args = [a for a in sys.argv[1:] if not a.startswith('--')]
  same_xcode = '--same-xcode' in sys.argv
  if len(args) != 2 or any(a not in ('--same-xcode',) for a in sys.argv[1:] if a.startswith('--')):
    sys.exit(__doc__)
  with tempfile.TemporaryDirectory() as tmp:
    a, b = (members(thin(p, tmp)) for p in args[:2])
  if [n for n, _ in a] != [n for n, _ in b]:
    sys.exit(f'error: the two hold different objects ({len(a)} and {len(b)})')
  rust = [(n, x == y) for (n, x), (_, y) in zip(a, b) if n.endswith('.rcgu.o')]
  other = [(n, x == y) for (n, x), (_, y) in zip(a, b) if not n.endswith('.rcgu.o')]
  print(f'Rust objects: {sum(s for _, s in rust)} of {len(rust)} the same')
  print(f'other (C) objects: {sum(s for _, s in other)} of {len(other)} the same')
  bad = [n for n, s in rust if not s] + ([n for n, s in other if not s] if same_xcode else [])
  for n in bad[:20]:
    print(f'  differs: {n}')
  if bad:
    sys.exit('error: the builds differ')
  print('the same' if all(s for _, s in other) else 'the same Rust; the C objects differ (a different Xcode)')


if __name__ == '__main__':
  main()
