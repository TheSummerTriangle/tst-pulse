#!/usr/bin/env python3
"""Scan the release tree, Git objects and optional tarball without echoing matches."""
import argparse
import hashlib
import ipaddress
import re
from pathlib import Path, PurePosixPath
import struct
import subprocess
import sys
import tarfile

PATTERNS = {
    "credential": rb"(?i)(?:sk-(?:ant-|proj-|or-v1-)?[a-z0-9_-]{24,}|gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{30,}|AIza[a-z0-9_-]{35}|ya29\.[a-z0-9_-]{30,}|xox[abprs]-[a-z0-9-]{24,}|eyJ[a-z0-9_-]{16,}\.eyJ[a-z0-9_-]{16,}\.[a-z0-9_-]{16,}|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----)",
    "assigned secret": rb'''(?im)^\s*(?:[a-z0-9_]*API_KEY|[a-z0-9_]*ACCESS_TOKEN|[a-z0-9_]*SECRET)\s*=\s*["']?[a-z0-9_/+=-]{20,}["']?\s*$''',
    "private IPv6 address": rb"(?i)\b(?:f[cd][0-9a-f]{2}|fe80):(?:[0-9a-f]{0,4}:){1,6}[0-9a-f]{0,4}\b",
    "personal path": rb"/(?:home|Users)/[a-zA-Z0-9_.-]+(?:/|\b)",
    "email": rb"(?i)\b[a-z0-9_.+%-]+@[a-z0-9.-]+\.[a-z]{2,}\b",
    "local hostname": rb"(?i)\b[a-z0-9][a-z0-9-]*\.(?:lan|local|internal|home\.arpa)\b",
}
IP = re.compile(rb"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
PRIVATE_NETWORKS = tuple(ipaddress.IPv4Network((network << 16, bits))
                         for network, bits in ((0x0A00, 8), (0xAC10, 12), (0xC0A8, 16)))
FORBIDDEN = {".env", ".git", ".venv", "__pycache__", "auth.json", "credentials.json", "config.json",
             "history.sqlite3", "usage-cache.json", ".claude", ".codex", ".ssh", ".npmrc", ".netrc", "id_rsa"}
BUILD = {"__pycache__", ".venv", "build", "dist"}
MAX_BYTES = 10_000_000


def git(*args):
    return subprocess.check_output(["git", *args])


def ref(label):
    return hashlib.sha256(label.encode(errors="replace")).hexdigest()[:12]


class Audit:
    def __init__(self):
        self.issues = []
        self.metadata = set()
        self.counts = {}

    def flag(self, area, label, kind):
        self.issues.append(f"{area} [{ref(label)}]: {kind}")

    def scan(self, area, label, data):
        self.counts[area] = self.counts.get(area, 0) + 1
        if len(data) > MAX_BYTES:
            self.flag(area, label, "manual review required for large object")
            return
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            self.scan_png(area, label, data)
            return
        if b"\0" in data[:4096]:
            self.flag(area, label, "unreviewed binary")
            return
        for kind, pattern in PATTERNS.items():
            if re.search(pattern, data) or (area != "Git message" and re.search(pattern, label.encode())):
                self.flag(area, label, kind)
        for match in IP.finditer(data):
            try:
                address = ipaddress.IPv4Address(match[0].decode())
            except ValueError:
                continue
            if any(address in network for network in PRIVATE_NETWORKS):
                self.flag(area, label, "private IPv4 address")
                break

    def scan_png(self, area, label, data):
        position, ended = 8, False
        while position + 12 <= len(data):
            size, kind = struct.unpack_from(">I4s", data, position)
            position += size + 12
            if kind not in (b"IHDR", b"IDAT", b"IEND", b"pHYs", b"sRGB", b"gAMA", b"cHRM", b"PLTE", b"tRNS"):
                self.flag(area, label, "PNG metadata or nonstandard chunk")
            if kind == b"IEND":
                ended = position == len(data)
                break
        if not ended:
            self.flag(area, label, "invalid PNG or trailing bytes")

    def scan_git(self):
        objects = git("rev-list", "--objects", "--all", "--reflog").splitlines()
        tags = git("for-each-ref", "--format=%(objectname)", "refs/tags").splitlines()
        for row in dict.fromkeys([line.split(b" ", 1)[0] for line in objects] + tags):
            oid = row.decode("ascii")
            kind = git("cat-file", "-t", oid).strip()
            if kind == b"blob":
                if int(git("cat-file", "-s", oid)) > MAX_BYTES:
                    self.flag("Git blob", oid, "manual review required for large object")
                else:
                    self.scan("Git blob", oid, git("cat-file", "blob", oid))
            if kind in (b"tag", b"commit"):
                header, _, message = git("cat-file", kind.decode(), oid).partition(b"\n\n")
                for field in header.splitlines():
                    if field.startswith((b"author ", b"committer ", b"tagger ")):
                        email = re.search(rb"<([^>]+)>", field)
                        if email:
                            address = email[1].lower()
                            category = "GitHub noreply" if address.endswith(b"@users.noreply.github.com") else "custom email"
                            self.metadata.add((category, ref(address.decode(errors="replace"))))
                self.scan("Git message", oid, message)
        for commit in git("rev-list", "--all", "--reflog").splitlines():
            for raw in git("ls-tree", "-rz", "--name-only", commit.decode()).split(b"\0"):
                if raw:
                    self.check_path("Git path", raw.decode(errors="replace"))
        for name in git("for-each-ref", "--format=%(refname)").splitlines():
            self.check_path("Git ref", name.decode(errors="replace"))

    def check_path(self, area, name):
        parts = PurePosixPath(name).parts
        if any(part in FORBIDDEN or part.startswith(".env.") for part in parts):
            self.flag(area, name, "private/cache filename")
        self.scan(area, name, name.encode(errors="replace"))

    def scan_worktree(self):
        for area, args in [("Tracked", ("--cached",)), ("Untracked", ("--others", "--exclude-standard")),
                           ("Ignored", ("--others", "--ignored", "--exclude-standard"))]:
            for raw in git("ls-files", "-z", *args).split(b"\0"):
                if not raw:
                    continue
                name = raw.decode(errors="replace")
                path = Path(name)
                if area == "Ignored" and any(part in BUILD for part in path.parts):
                    self.counts["Excluded build files"] = self.counts.get("Excluded build files", 0) + 1
                    continue
                self.check_path(area, name)
                if path.is_symlink() or not path.is_file():
                    self.flag(area, name, "manual review required for symlink or missing file")
                elif path.stat().st_size > MAX_BYTES:
                    self.flag(area, name, "manual review required for large file")
                else:
                    self.scan(area, name, path.read_bytes())

    def scan_archive(self, filename):
        tracked = set(git("ls-files", "-z").decode().split("\0"))
        with tarfile.open(filename, mode="r:*") as archive:
            for entry in archive:
                name = entry.name
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or not (entry.isfile() or entry.isdir()):
                    self.flag("Archive", name, "unsafe archive entry")
                    continue
                if entry.isdir():
                    continue
                relative = "/".join(path.parts[1:]) if len(path.parts) > 1 and path.parts[0].startswith("tst-pulse-") else name
                if path.parts[0].startswith("tst-pulse-plasma-"):
                    relative = "plasma/" + relative
                if relative not in tracked:
                    self.flag("Archive", name, "file outside tracked release inputs")
                self.check_path("Archive", relative)
                if entry.size > MAX_BYTES:
                    self.flag("Archive", name, "manual review required for large file")
                else:
                    self.scan("Archive", relative, archive.extractfile(entry).read())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--reviewed-noreply", action="store_true", help="acknowledge public GitHub noreply identifiers")
    args = parser.parse_args()
    audit = Audit()
    audit.scan_git()
    audit.scan_worktree()
    if args.archive:
        audit.scan_archive(args.archive)
    for area, count in sorted(audit.counts.items()):
        print(f"{area}: {count} checks")
    for category, fingerprint in sorted(audit.metadata):
        print(f"Git identity: {category} [{fingerprint}]")
        if category != "GitHub noreply" or not args.reviewed_noreply:
            audit.issues.append("Git author/tagger identity requires review.")
    for issue in dict.fromkeys(audit.issues):
        print(issue, file=sys.stderr)
    print("Privacy check requires review." if audit.issues else "Privacy check passed. Review screenshot pixels before publishing.")
    return bool(audit.issues)


if __name__ == "__main__":
    sys.exit(main())
