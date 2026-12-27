# tests/test_shared_files.py
"""The files both add-ons use (tools/shared_files.txt) fit any add-on: no name and no subject of one of them, and of their
add-on they use only what is allowed here and really is there. This test is one of them: it runs in both repositories."""

import ast
import glob
import importlib
import os
import re
import sys
import xml.etree.ElementTree as ET

import pytest

from resources.lib import brand
from resources.lib.gui import motion

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
[ADDON] = [os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "plugin.video.*"))]
LIST = os.path.join(ROOT, "tools", "shared_files.txt")
FILES = [line.strip().replace("{addon}", ADDON) for line in open(LIST, encoding="utf-8")
         if line.strip() and not line.startswith("#")]
CODE = [f for f in FILES if f.endswith(".py") and not f.startswith("tests/")]
IN_ADDON = [f for f in CODE if f.startswith(ADDON)]
SUBJECTS = r"aniverse|novaflix|anime|anilist|myanimelist|tmdb"
ALLOWED = {"resources.lib.brand", "resources.lib.kodi.ui", "resources.lib.kodi.log", "resources.lib.gui.ids"}
KODI = {"xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"}
SKINS = os.path.join(ROOT, ADDON, "resources", "skins", "Default")


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def modules(name):
    """{the name a file gives it: the add-on's module it imports}"""
    found, others = {}, set()
    for node in ast.walk(ast.parse(read(name))):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{name}: a relative import"
            if node.module.startswith("resources"):
                found.update({a.asname or a.name: f"{node.module}.{a.name}" for a in node.names})
            else:
                others.add(node.module)
        elif isinstance(node, ast.Import):
            others |= {a.name for a in node.names}
    layouts = {os.path.basename(f)[:-3] for f in CODE if f.startswith("tools/")}   # as a package and as a script
    own = {f"tools.{n}" for n in layouts} | layouts if name.startswith("tools/") else KODI
    assert {m for m in others if m not in own and m.split(".")[0] not in sys.stdlib_module_names} == set(), name
    return found


def test_the_files_of_the_list_are_there_once():
    assert len(FILES) == len(set(FILES)) and all(os.path.isfile(os.path.join(ROOT, f)) for f in FILES)
    assert len(IN_ADDON) >= 7


@pytest.mark.parametrize("name", CODE)
def test_no_name_and_no_subject_of_an_add_on(name):
    assert re.findall(SUBJECTS, read(name), re.I) == []


@pytest.mark.parametrize("name", CODE)
def test_they_use_only_each_other_and_what_every_add_on_has(name):
    shared = {f[len(ADDON) + 1:-3].replace("/", ".") for f in IN_ADDON}
    for alias, module in modules(name).items():
        assert module in shared | ALLOWED, f"{name} imports {module}"
        there = importlib.import_module(module)
        used = {node.attr for node in ast.walk(ast.parse(read(name)))
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == alias}
        assert {attr for attr in used if not hasattr(there, attr)} == set(), f"{name}: not in {module}"


def test_their_windows_and_pictures_are_there():
    windows = {w for name in IN_ADDON for w in re.findall(r"\{brand\.PREFIX\}(-\w+\.xml)", read(name))}
    assert windows and all(os.path.isfile(os.path.join(SKINS, "1080i", brand.PREFIX + w)) for w in windows)
    pictures = {p for name in CODE for p in re.findall(r"av-[\w-]+\.(?:png|jpg)", read(name))}
    assert {p for p in pictures if not os.path.isfile(os.path.join(SKINS, "media", p))} == set()


def test_the_setting_is_there():
    settings = ET.parse(os.path.join(ROOT, ADDON, "resources", "settings.xml")).getroot()
    [setting] = [s for s in settings.iter("setting") if s.get("id") == motion.SETTING]
    assert setting.get("type") == "integer" and str(motion.FULL_VALUE) in [o.text for o in setting.iter("option")]


def test_the_layouts_ask_for_the_mark_that_moves_set():
    """With another name every card would simply stay where it is."""
    asked = {m for name in glob.glob(os.path.join(SKINS, "1080i", "*.xml"))
             for m in re.findall(r"Window\(home\)\.Property\(([\w.]+\.moves)\)", open(name, encoding="utf-8").read())}
    assert asked == {motion.MOVES_PROPERTY}
