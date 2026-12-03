#!/usr/bin/env python3
"""Samba „dfree command“: zeigt für Freigaben mit Speicherbegrenzung die Begrenzung als Größe an."""
import json
import os
import sys

QUOTA_FILE = "/run/raidpool-quota.json"


def main():
    path = os.path.realpath(sys.argv[1] if len(sys.argv) > 1 else ".")
    st = os.statvfs(path)
    total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
    try:
        with open(QUOTA_FILE, encoding="utf-8") as fh:
            quotas = json.load(fh)
    except (OSError, ValueError):
        quotas = {}
    best = None
    for root, (limit, used) in quotas.items():
        if (path == root or path.startswith(root + "/")) and (best is None or len(root) > len(best[0])):
            best = (root, limit, used)
    if best:
        total = min(total, best[1])
        free = max(0, min(free, best[1] - best[2]))
    print(f"{total // 1024} {free // 1024} 1024")


if __name__ == "__main__":
    main()
