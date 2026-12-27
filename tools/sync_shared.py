"""Copies the files NovaFlix shares with its sister add-on AniVerse, which is their source (DEC-072).

Usage:  .venv\\Scripts\\python tools\\sync_shared.py [--from <AniVerse's folder>] [--ref origin/main] [--take]
"git fetch" in AniVerse's folder first: origin/main is what that folder last saw.

AniVerse's tools/shared_files.txt names the files. They are read from one of its commits, never from its working folder, and
written to the same places here; shared.json notes that commit and each file's sha256 (tests/test_shared_copy.py). So nothing
changes here until this script is run. A copy is never edited: a change belongs into AniVerse. The script stops when somebody
did it all the same, and when the list names a file for the first time that NovaFlix has of its own: --take replaces it."""

import argparse
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NOTE = "shared.json"
LIST = "tools/shared_files.txt"
SOURCE_ADDON, ADDON = "plugin.video.aniverse", "plugin.video.novaflix"


class SyncError(Exception):
    pass


def git(folder, *args):
    done = subprocess.run(["git", "-C", folder, *args], capture_output=True)
    if done.returncode:
        raise SyncError(done.stderr.decode("utf-8", "replace").strip())
    return done.stdout


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def names(text):
    """The paths of a list, with {addon} still in them."""
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


def noted(root):
    path = os.path.join(root, NOTE)
    if not os.path.isfile(path):
        return {"commit": "", "files": {}}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def changed_here(root):
    """Copies that are not what was copied."""
    out = []
    for name, wanted in noted(root)["files"].items():
        path = os.path.join(root, name)
        if not os.path.isfile(path) or digest(open(path, "rb").read()) != wanted:
            out.append(name)
    return out


def sync(source, ref, root=ROOT, take=False):
    """Returns (commit, files that changed, files that went). Everything is read and checked before anything is written."""
    touched = [n for n in changed_here(root) if os.path.isfile(os.path.join(root, n))]
    if touched:
        raise SyncError("changed here, not in AniVerse: " + ", ".join(touched))
    commit = git(source, "rev-parse", ref + "^{commit}").decode().strip()
    before, files, new, own = noted(root)["files"], {}, {}, []
    for name in names(git(source, "show", f"{commit}:{LIST}").decode("utf-8")):
        data = git(source, "show", f"{commit}:{name.replace('{addon}', SOURCE_ADDON)}").replace(b"\r\n", b"\n")
        name = name.replace("{addon}", ADDON)
        files[name] = digest(data)
        path = os.path.join(root, name)
        if not os.path.isfile(path) or digest(open(path, "rb").read()) != files[name]:
            new[name] = data
            if name not in before and os.path.isfile(path):
                own.append(name)
    if own and not take:
        raise SyncError("NovaFlix's own, --take replaces them: " + ", ".join(own))
    for name, data in new.items():
        os.makedirs(os.path.dirname(os.path.join(root, name)), exist_ok=True)
        with open(os.path.join(root, name), "wb") as f:
            f.write(data)
    gone = [n for n in before if n not in files]
    for name in gone:
        if os.path.isfile(os.path.join(root, name)):
            os.remove(os.path.join(root, name))
    with open(os.path.join(root, NOTE), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"commit": commit, "files": files}, f, indent=1)
        f.write("\n")
    return commit, list(new), gone


def beside():
    """AniVerse's folder next to NovaFlix's, also when this is one of its worktrees."""
    common = git(ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
    return os.path.join(os.path.dirname(os.path.dirname(common)), "AniVerse")


def main():
    parser = argparse.ArgumentParser(description="Copy the shared files from AniVerse.")
    parser.add_argument("--from", dest="source", default=None)
    parser.add_argument("--ref", default="origin/main")
    parser.add_argument("--take", action="store_true", help="replace files NovaFlix has of its own")
    args = parser.parse_args()
    try:
        commit, new, gone = sync(args.source or beside(), args.ref, take=args.take)
    except SyncError as exc:
        sys.exit(f"nothing copied: {exc}")
    print(f"AniVerse {commit[:7]}: {len(new)} changed, {len(gone)} gone")
    for name in new + [f"(gone) {n}" for n in gone]:
        print(" ", name)


if __name__ == "__main__":
    main()
