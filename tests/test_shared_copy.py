"""The files copied from the sister add-on (tools/sync_shared.py) are exactly what was copied, and the script does what it
says. What the copies need of NovaFlix is checked by the copied tests/test_shared_files.py."""

import json
import os
import subprocess

import pytest

from tools import sync_shared

ONE, TWO = "{addon}/resources/lib/one.py", "tools/two.py"


def test_no_copy_was_changed_here():
    """Change it in AniVerse and run tools/sync_shared.py."""
    note = sync_shared.noted(sync_shared.ROOT)
    assert len(note["commit"]) == 40 and sync_shared.changed_here(sync_shared.ROOT) == []
    with open(os.path.join(sync_shared.ROOT, sync_shared.LIST), encoding="utf-8") as f:
        assert sorted(note["files"]) == sorted(n.replace("{addon}", sync_shared.ADDON) for n in sync_shared.names(f.read()))


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "AniVerse"
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)

    def commit(files, listed):
        for name, text in {**files, "tools/shared_files.txt": "# a list\n" + "".join(n + "\n" for n in listed)}.items():
            path = folder / name.replace("{addon}", sync_shared.SOURCE_ADDON)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\r\n")
        subprocess.run(["git", "-C", str(folder), "add", "-A"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"], check=True)
    commit.folder = str(folder)
    return commit


@pytest.fixture
def target(tmp_path):
    folder = tmp_path / "NovaFlix"
    folder.mkdir()
    return folder


def here(target, name):
    return target / name.replace("{addon}", sync_shared.ADDON)


def test_it_copies_the_listed_files_of_a_commit(source, target):
    source({ONE: "one = 1\n", TWO: "two = 2\n", "tools/own.py": "own = 1\n"}, [ONE, TWO])
    (target.parent / "AniVerse" / "tools" / "two.py").write_text("half done")   # not committed: not copied
    commit, new, gone = sync_shared.sync(source.folder, "HEAD", str(target))
    assert here(target, ONE).read_bytes() == b"one = 1\n" and here(target, TWO).read_bytes() == b"two = 2\n"
    assert not (target / "tools" / "own.py").exists() and len(new) == 2 and gone == []
    note = json.loads((target / "shared.json").read_text(encoding="utf-8"))
    assert note["commit"] == commit and sync_shared.changed_here(str(target)) == []


def test_a_second_run_brings_only_what_changed(source, target):
    source({ONE: "one = 1\n", TWO: "two = 2\n"}, [ONE, TWO])
    sync_shared.sync(source.folder, "HEAD", str(target))
    assert sync_shared.sync(source.folder, "HEAD", str(target))[1:] == ([], [])
    source({ONE: "one = 11\n"}, [ONE])
    _, new, gone = sync_shared.sync(source.folder, "HEAD", str(target))
    assert new == [ONE.replace("{addon}", sync_shared.ADDON)] and gone == [TWO] and not here(target, TWO).exists()


def test_a_copy_changed_here_stops_it(source, target):
    source({ONE: "one = 1\n"}, [ONE])
    sync_shared.sync(source.folder, "HEAD", str(target))
    here(target, ONE).write_text("one = 5\n", encoding="utf-8")
    source({ONE: "one = 2\n"}, [ONE])
    with pytest.raises(sync_shared.SyncError, match="one.py"):
        sync_shared.sync(source.folder, "HEAD", str(target))
    assert here(target, ONE).read_text(encoding="utf-8") == "one = 5\n"
    here(target, ONE).unlink()   # a lost one simply comes back
    assert len(sync_shared.sync(source.folder, "HEAD", str(target))[1]) == 1


def test_an_unknown_commit_or_folder_changes_nothing(source, target):
    source({ONE: "one = 1\n"}, [ONE])
    for folder, ref in ((source.folder, "no-such-branch"), (str(target), "HEAD")):
        with pytest.raises(sync_shared.SyncError):
            sync_shared.sync(folder, ref, str(target))
    assert os.listdir(target) == []
