#!/usr/bin/env python3
"""Lists what a published NowCaption RPM repository holds, for .github/workflows/rpm-repo.yml.

    repo-files.py BASEURL
    repo-files.py --check FOLDER

BASEURL is the repository's baseurl, such as
https://github.com/Techlm77/NowCaption/releases/download/fedora-repo. Prints one line per file the
repository's repodata/repomd.xml names, and per package its primary list names:

    file repomd.xml
    file <checksum>-primary.xml.zst
    package nowcaption-1.2.12-1.x86_64.rpm 1.2.12-1

(file names without their "repodata/" folder: on GitHub they are all files of one release.)
Prints nothing when the repository has not been published yet (repomd.xml is not found). Reads
gzip, xz and zstd lists (zstd with the zstd tool, as Python before 3.14 cannot).

--check FOLDER checks a repository about to be published, its files all in FOLDER as they will be
in the release: every file repomd.xml names, and every package, is there with the checksum the
lists give it. Exits 1, saying what is wrong, if not.
"""
import gzip
import hashlib
import lzma
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = '{http://linux.duke.edu/metadata/repo}'
COMMON = '{http://linux.duke.edu/metadata/common}'


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as response:  # follows GitHub's redirect
        return response.read()


def decompress(name, data):
    if name.endswith('.gz'):
        return gzip.decompress(data)
    if name.endswith('.xz'):
        return lzma.decompress(data)
    if name.endswith('.zst'):
        return subprocess.run(['zstd', '-dc'], input=data, capture_output=True, check=True).stdout
    return data


def entries(repomd, get):
    """(kind, file name, sha256 or None, version-release or None) for everything a repomd.xml's text
    names: itself, its lists, and the packages its primary list names. get(href) returns a file."""
    found = [('file', 'repomd.xml', None, None)]
    primary = None
    for data in ET.fromstring(repomd).iter(REPO + 'data'):
        href = data.find(REPO + 'location').get('href')
        checksum = data.find(REPO + 'checksum')
        sha = checksum.text if checksum.get('type') == 'sha256' else None
        found.append(('file', href.rsplit('/', 1)[-1], sha, None))
        if data.get('type') == 'primary':
            primary = href
    if primary is None:
        raise SystemExit('repomd.xml names no primary list')
    for package in ET.fromstring(decompress(primary, get(primary))).iter(COMMON + 'package'):
        version = package.find(COMMON + 'version')
        checksum = package.find(COMMON + 'checksum')
        href = package.find(COMMON + 'location').get('href')
        found.append(('package', href.rsplit('/', 1)[-1], checksum.text if checksum.get('type') == 'sha256' else None,
                      f'{version.get("ver")}-{version.get("rel")}'))
    return found


def listing(repomd, get):
    """The lines repo-files.py BASEURL prints, for a repomd.xml's text."""
    return [f'{kind} {name}' + (f' {evr}' if evr else '') for kind, name, _, evr in entries(repomd, get)]


def check(folder):
    """Problems with the repository in folder (all its files side by side), as a list of messages."""
    problems = []
    found = entries((folder / 'repomd.xml').read_bytes(), lambda href: (folder / href.rsplit('/', 1)[-1]).read_bytes())
    for _, name, sha, _ in found[1:]:
        file = folder / name
        if not file.is_file():
            problems.append(f'{name} is missing')
        elif sha is None:
            problems.append(f'{name} has no sha256 in the list')
        elif hashlib.sha256(file.read_bytes()).hexdigest() != sha:
            problems.append(f'{name} does not match its sha256 in the list')
    if not any(kind == 'package' for kind, *_ in found):
        problems.append('the list names no package')
    return problems


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--check':
        folder = Path(sys.argv[2])
        problems = check(folder)
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            raise SystemExit(1)
        print(f'ok: {folder} holds everything its repomd.xml names, with the right checksums')
        return
    if len(sys.argv) != 2:
        raise SystemExit(__doc__.split('\n\n')[1])
    base = sys.argv[1].rstrip('/')
    try:
        repomd = fetch(base + '/repodata/repomd.xml')
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return
        raise
    print('\n'.join(listing(repomd, lambda href: fetch(f'{base}/{href}'))))


if __name__ == '__main__':
    main()
