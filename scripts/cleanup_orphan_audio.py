"""
Remove audio left behind by deleted test podcasts.

Before the fix in delete_podcast, deleting a podcast removed only the audio of
its processed episodes. An upload whose processing failed had no episode, so
its file stayed in storage after the podcast was gone (seen for e2e test
podcasts during the storage bug, #35).

This lists audio folders that start with a prefix (default "e2e-", the e2e
test's podcasts) and belong to no defined podcast. Nothing is deleted without
--delete. Settings come from the same files as scripts/dev-api.sh (.env,
docker/local.env, docker/setup.env, docker/storage.env); no value is printed.

    venv/bin/python scripts/cleanup_orphan_audio.py              # list only
    venv/bin/python scripts/cleanup_orphan_audio.py --delete
    venv/bin/python scripts/cleanup_orphan_audio.py --prefix "" # every folder without a podcast (careful)
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Set

ROOT = Path(__file__).resolve().parent.parent
ENV_FILES = [".env", "docker/local.env", "docker/setup.env", "docker/storage.env"]


def load_env(root: Path = ROOT) -> None:
    """Later files win, as in scripts/dev-api.sh."""
    for name in ENV_FILES:
        path = root / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", line):
                key, value = line.split("=", 1)
                os.environ[key] = value.strip().strip("\"'")


def orphans(paths: Iterable[str], defined_folders: Set[str], prefix: str) -> Dict[str, List[str]]:
    """Files grouped by top-level folder, for folders with the prefix that no defined podcast owns."""
    found: Dict[str, List[str]] = defaultdict(list)
    for path in paths:
        folder, sep, _ = path.partition("/")
        if sep and folder.startswith(prefix) and folder not in defined_folders:
            found[folder].append(path)
    return dict(sorted(found.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prefix", default="e2e-", help='folder prefix (default "e2e-")')
    parser.add_argument("--delete", action="store_true", help="delete the listed files")
    args = parser.parse_args()

    load_env()
    sys.path.insert(0, str(ROOT))
    from runner.podcast_admin import PodcastAdmin, podcast_folder
    from seaweed_storage import SeaweedStorage

    storage = SeaweedStorage()
    admin = PodcastAdmin(storage_factory=lambda: storage)
    defined = {podcast_folder(str(d.get("podcast_name") or "").strip()) for d in admin.podcast_definitions()}
    files = [str(f.get("path") or "") for f in storage.find_files_recursive("")]
    found = orphans(files, defined, args.prefix)

    total = sum(len(v) for v in found.values())
    print(f"\n{len(found)} folder(s) without a podcast, {total} file(s):")
    for folder, paths in found.items():
        print(f"  {folder}/  ({len(paths)}: {', '.join(p.split('/', 1)[1] for p in paths)})")
    if not found or not args.delete:
        if found:
            print("\nNothing deleted. Run again with --delete to remove them.")
        return 0
    deleted = sum(1 for folder in found.values() for path in folder if storage.delete_file(path))
    print(f"\nDeleted {deleted} of {total} file(s).")
    return 0 if deleted == total else 1


if __name__ == "__main__":
    sys.exit(main())
