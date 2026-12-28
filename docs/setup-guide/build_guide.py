"""Builds the picture-by-picture guide for people setting NovaFlix up on their own stick, twice from the same steps:
README.md in the project root (what GitHub shows) and NovaFlix-Setup-Guide.pdf (to send or print).

Usage (from the project root):  python docs/setup-guide/build_guide.py
Needs Pillow and Microsoft Edge or Chrome (makes the PDF and the README's pictures in readme/). The pictures in img/ are
real Kodi 21.3 and NovaFlix 0.5.2 screens, 1280x720, from a new Kodi with made-up keys. The Fire TV screens and the
pages behind a login are drawings made here in HTML. A ring is (x, y, width, height) in the picture's own pixels.
"""

import glob
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PDF = os.path.join(HERE, "NovaFlix-Setup-Guide.pdf")
README = os.path.join(ROOT, "README.md")
PICTURES = os.path.join(HERE, "readme")  # the README's pictures: GitHub drops styles, so the rings are drawn in
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
KEYS = {"UP": "&#9650; Up", "DOWN": "&#9660; Down", "LEFT": "&#9664; Left", "RIGHT": "&#9654; Right", "OK": "OK",
        "BACK": "&#8617; Back", "HOME": "&#8962; Home", "MENU": "&#9776; Menu", "MIC": "Microphone"}

_count = 0
_md = []        # README.md, piece by piece
_pictures = []  # (file name, HTML) of every picture in README.md


def rich(text):
    """**bold** and `typed text` in otherwise plain text."""
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", text)


def plain(text):
    """The same text for README.md, which already reads **bold** and `typed text`. The two sign-up sites become links;
    addresses that are typed on the TV stay text."""
    text = re.sub(r"`((?:torbox\.app|themoviedb\.org)[^`]*)`", r"[\1](https://www.\1)", text).replace("//www.torbox", "//torbox")
    return text.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>\n")


def picture_md(name, picture, alt, width=560):
    _pictures.append((name, picture))
    alt = html.escape(re.sub(r"[*`]", "", alt).replace("\n", " "))
    return f'<img src="docs/setup-guide/readme/{name}.jpg" width="{width}" alt="{alt}">'


def keys_md(spec):
    out = []
    for part in spec.split():
        name, _, times = part.partition("*")
        times = f" &times;{times}" if times.isdigit() else (f" {times.replace('_', ' ')}" if times else "")
        out.append(f"<kbd>{name if name == 'OK' else name.capitalize()}</kbd>{times}")
    return "Press " + ", then ".join(out)


def keys(spec):
    """"DOWN*2 RIGHT*3 OK" as remote buttons."""
    out = []
    for part in spec.split():
        name, _, times = part.partition("*")
        times = f"<i>&times;{times}</i>" if times.isdigit() else (f"<i>{times.replace('_', ' ')}</i>" if times else "")
        out.append(f'<span class="key k-{name.lower()}">{KEYS[name]}{times}</span>')
    return f'<div class="keys">{"<span class=then>then</span>".join(out)}</div>'


def shot(name, *rings, size=(1280, 720)):
    """A real picture with orange rings around what to press."""
    w, h = size
    marks = "".join(f'<span class="ring" style="left:{100 * x / w:.2f}%;top:{100 * y / h:.2f}%;'
                    f'width:{100 * rw / w:.2f}%;height:{100 * rh / h:.2f}%"></span>' for x, y, rw, rh in rings)
    return f'<div class="shot"><img src="img/{name}.jpg">{marks}</div>'


def step(text, press=None, picture="", note=None):
    global _count
    _count += 1
    _md.append(f"**Step {_count}.** {plain(text)}")
    if press:
        _md.append(keys_md(press))
    if picture:
        _md.append(picture_md(f"step-{_count:02d}", picture, f"Step {_count}: {text}"))
    if note:
        _md.append(f"_Note:_ {plain(note)}")
    return (f'<section class="step"><div class="line"><span class="num">{_count}</span><div>'
            f'<p>{rich(text)}</p>{keys(press) if press else ""}</div></div>{picture}'
            f'{f"<p class=note>{rich(note)}</p>" if note else ""}</section>')


def part(number, title, where, intro):
    _md.append(f"---\n\n## Part {number}: {title}\n\n**{where}** {plain(intro)}")
    return (f'<header class="part"><span>Part {number}</span><h2>{html.escape(title)}</h2>'
            f'<p><b>{html.escape(where)}</b> {rich(intro)}</p></header>')


def sub(title, lead=""):
    _md.append(f"### {title}" + (f"\n\n{lead}" if lead else ""))
    return f'<h3 class="sub">{title}</h3>' + (f'<p class="lead">{lead}</p>' if lead else "")


def bullets(kind, level, title, *lines):
    _md.append(f"{level} {title}\n\n" + "\n".join(f"- {plain(x)}" for x in lines))
    items = "".join(f"<li>{rich(x)}</li>" for x in lines)
    return f'<section class="{kind}"><h3>{title}</h3><ul>{items}</ul></section>'


def fix(title, text, *pictures):
    """One problem and its answer."""
    number = sum(1 for name, _ in _pictures if name.startswith("help-"))
    _md.append(f"### {title}\n\n{plain(text)}")
    if pictures:
        _md.append(" ".join(picture_md(f"help-{number + i}", x, title, 560 if len(pictures) == 1 else 400)
                            for i, x in enumerate(pictures, 1)))
    shots = f'<div class="{"two" if len(pictures) > 1 else "one"}">{"".join(pictures)}</div>' if pictures else ""
    return f'<section class="fix"><h3>{title}</h3><p>{rich(text)}</p>{shots}</section>'


def box(kind, title, *lines):
    text = "\n> ".join(plain(x) for x in lines)
    _md.append(f"> [!{'WARNING' if kind == 'warn' else 'TIP'}]\n> **{title}.** {text}")
    return f'<aside class="box {kind}"><h3>{html.escape(title)}</h3>{"".join(f"<p>{rich(x)}</p>" for x in lines)}</aside>'


# -- drawings: Fire TV screens and pages behind a login ----------------------------------------------------------------

def tv(body, kind=""):
    return f'<div class="shot draw {kind}">{body}<span class="tag">Drawing: yours may look a little different</span></div>'


def tv_home():
    apps = "".join(f'<i class="app">{a}</i>' for a in ("", "", "", ""))
    return tv(f'<div class="nav"><i class="face"></i><b>Home</b><b>Find</b>{apps}<i class="gear hit">&#9881;</i></div>'
              '<div class="hero"></div><div class="row"><i></i><i></i><i></i><i></i><i></i></div>', "fire")


def tv_tiles(names, hit):
    tiles = "".join(f'<i class="{"hit" if n == hit else ""}">{n}</i>' for n in names)
    return tv(f'<h4>Settings</h4><div class="tiles">{tiles}</div>', "fire")


def tv_list(title, rows, hit=None, side=""):
    out = "".join(f'<li class="{"hit" if r[0] == hit else ""}"><span>{r[0]}</span><em>{r[1]}</em></li>' for r in rows)
    return tv(f'<h4>{title}</h4><div class="cols"><ul>{out}</ul><div class="side">{side}</div></div>', "fire")


def about(version, good):
    mark = '<b class="yes">&#10003; Good to go</b>' if good else '<b class="no">&#10007; Will not work</b>'
    return (f'<div class="about {"ok" if good else "bad"}"><small>About &rsaquo; Fire TV Stick</small>'
            f'<span>Software Version</span><strong>{version}</strong>{mark}</div>')


def popup(title, body, buttons, hit, kind="fire"):
    out = "".join(f'<i class="{"hit" if b == hit else ""}">{b}</i>' for b in buttons)
    return tv(f'<div class="pop"><h5>{title}</h5><p>{body}</p><div class="btns">{out}</div></div>', kind)


def web(address, body):
    return tv(f'<div class="bar"><i></i><i></i><i></i><span>{address}</span></div><div class="page">{body}</div>', "web")


REMOTE = """<svg viewBox="0 0 120 300" class="remote"><rect x="18" y="4" width="84" height="292" rx="30" fill="#15191f"/>
<circle cx="60" cy="38" r="11" fill="#2b3440"/><rect x="57" y="31" width="6" height="10" rx="3" fill="#8fd6ea"/>
<circle cx="60" cy="98" r="35" fill="none" stroke="#3a4552" stroke-width="13"/><circle cx="60" cy="98" r="21" fill="#2b3440"/>
<g fill="#fff" font-family="Segoe UI Symbol,Segoe UI" font-size="9" text-anchor="middle"><text x="60" y="66">&#9650;</text>
<text x="60" y="137">&#9660;</text><text x="25" y="101">&#9664;</text><text x="95" y="101">&#9654;</text></g>
<g fill="#2b3440"><circle cx="35" cy="156" r="10"/><circle cx="60" cy="156" r="10"/><circle cx="85" cy="156" r="10"/></g>
<g fill="#fff" font-family="Segoe UI Symbol,Segoe UI" font-size="11" text-anchor="middle"><text x="35" y="160">&#8617;</text>
<text x="60" y="160">&#8962;</text><text x="85" y="160">&#9776;</text></g>
<g fill="#2b3440"><circle cx="35" cy="184" r="8"/><circle cx="60" cy="184" r="8"/><circle cx="85" cy="184" r="8"/>
<rect x="50" y="202" width="20" height="46" rx="10"/></g></svg>"""

ADDRESS = "https://chiefabs6-ops.github.io/novaflix-repo/"


def content():
    out = []
    add = out.append

    # -- cover ---------------------------------------------------------------------------------------------------------
    add('<div class="cover"><img src="img/logo.png"><h1>NovaFlix on your Fire TV Stick</h1>'
        '<p>A step-by-step guide with pictures. You do not need to know anything about computers.</p></div>')
    add(bullets("need", "##", "What you need",
                "A Fire TV Stick that is already working on your TV and Wi-Fi. Part 1 checks it is the right kind.",
                "A computer or phone, to make two accounts.",
                "A **paid TorBox plan**. The cheapest was $3 a month in December 2026. The free plan does not work with NovaFlix.",
                "A free TMDB account. This gives NovaFlix its posters and film details."))
    remote = (f'<div class="remotebox">{REMOTE}<dl>'
              '<dt>&#9650; &#9660; &#9664; &#9654;</dt><dd>The ring. Moves around the screen.</dd>'
              '<dt>OK</dt><dd>The round button in the middle of the ring. Chooses what is lit up.</dd>'
              '<dt>&#8617;</dt><dd>Back. Goes back one screen.</dd>'
              '<dt>&#8962;</dt><dd>Home. Goes to the Fire TV home screen.</dd>'
              '<dt>&#9776;</dt><dd>Menu. Shows more choices.</dd></dl></div>')
    how = ("An **orange ring** on a picture shows what to choose. The buttons under each step show what to press. "
           "**\u00d73** means press it 3 times.")
    _md.append("## How to follow the pictures")
    _md.append(picture_md("remote", remote, "The buttons on the Fire TV remote", 480))
    _md.append(how)
    add(f'<section class="how"><h3>How to follow the pictures</h3>{remote}<p><span class="demo"></span> {rich(how)}</p></section>')
    add(box("tip", "One rule", "Look at your TV before you press OK. If the right thing is not lit up yet, keep moving until it is. "
            "If you get lost, press Back."))

    # -- part 1 --------------------------------------------------------------------------------------------------------
    add(part(1, "Check your Fire TV Stick", "On your TV.", "Some newer sticks cannot run Kodi, the app NovaFlix lives in. "
             "Check this first, before you pay for anything."))
    add(step("On the Fire TV home screen, go to the **gear** (Settings) and press OK. It is usually at the far right.", None, tv_home(),
             "Can't find it? Hold the microphone button on the remote and say “open settings”."))
    add(step("Choose **My Fire TV**.", None,
             tv_tiles(["Network", "Display &amp; Sounds", "Applications", "Remotes", "Alexa", "Preferences", "My Fire TV", "Help"],
                      "My Fire TV"), "On a TV with Fire TV built in, it is called **Device & Software**."))
    add(step("Choose **About**. Then look for **Software Version**.", None,
             f'<div class="pair">{about("Fire OS 8.1", True)}{about("OS 1.1", False)}</div>',
             "The words matter, not the exact number. **Fire OS** is good. If it only says **OS** and a number starting with 1, "
             "stop here: this stick cannot run Kodi."))
    add(box("warn", "Sticks that do not work", "Fire TV Stick 4K Select (2025), the Fire TV Stick HD that came out in 2026, and the "
            "newest plain Fire TV Stick 4K (3rd generation). Nothing in this guide can change that. A Fire TV Stick 4K Plus or "
            "4K Max does work."))

    # -- part 2 --------------------------------------------------------------------------------------------------------
    add(part(2, "Get your two keys", "On a computer or phone.", "A key is a long code, like a password, that lets NovaFlix use your "
             "account. You need one from TorBox and one from TMDB. A computer is easier than a phone for this part."))
    add(box("warn", "Keep both keys to yourself", "Anyone who has your TorBox key can use your account. Do not send it to other people or "
            "show it in a photo. Everyone needs their own two keys."))
    add(sub("Key 1: TorBox"))
    add(step("Go to `torbox.app` and press **LOGIN**. Then press **Sign up** and make an account with your email, or use the Google "
             "or Apple button.", None,
             web("torbox.app/login", '<h5 class="c">LOG IN TO TORBOX!</h5><div class="field">Email</div><div class="field">Password</div>'
                 '<div class="btn green">Log in</div><p class="c">Don\'t have a TorBox account yet? <b class="hit in">SIGN UP</b></p>')))
    add(step("Open `torbox.app/pricing` and buy the **Essential** plan or a bigger one. Do not pick Free: it has no key for apps.", None,
             shot("web_torbox_pricing", (280, 482, 254, 276), size=(1100, 760)), "Prices are from December 2026 and may change."))
    add(step("Open `torbox.app/settings`. Scroll down to **API Key** and press **Copy API Key**.", None,
             web("torbox.app/settings", '<h5>Settings</h5><div class="card"><b>API Key</b><div class="field">&bull;&bull;&bull;&bull;&bull;'
                 '&bull;&bull;&bull;-&bull;&bull;&bull;&bull;-&bull;&bull;&bull;&bull;-&bull;&bull;&bull;&bull;-&bull;&bull;&bull;&bull;</div>'
                 '<span class="btn green hit">Copy API Key</span> <span class="btn">Get New API Key</span></div>')))
    add(step("Save the key somewhere you can read it next to your TV, and call it **TorBox**. A note on your phone is best. It has "
             "36 characters: numbers, the letters a to f, and 4 dashes.", None, "",
             "Are you on a computer? Send the key to yourself in an email, or write it down on paper."))
    add(sub("Key 2: TMDB"))
    add(step("Go to `themoviedb.org/signup`. Make a free account with Google, Apple or your email.", None,
             shot("web_tmdb_signup", (340, 168, 410, 157), size=(1100, 760)),
             "If you use your email, TMDB sends you a message. Open it and press the link inside before you go on."))
    add(step("When you are logged in, open `themoviedb.org/settings/api`. Ask for a new key. If it gives you a choice, pick **Developer**.",
             None, web("themoviedb.org/settings/api", '<div class="split"><ul><li>Edit Profile</li><li>Account Settings</li><li class="on">API</li>'
                       '</ul><div><h5>API</h5><p>Request an API Key</p><p>To generate a new API key, <b class="hit in">click here</b>.</p></div></div>')))
    add(step("Read and accept the terms, then fill in the short form. Say it is for **personal use**. For the name write `NovaFlix`. If it asks "
             "for a website, use `chiefabs6-ops.github.io/novaflix-repo`.", None, "",
             "TMDB can change this form, so the questions may be in a different order."))
    add(step("Copy the one called **API Key**. Do not copy the very long **API Read Access Token**. Save it in the same note and call it **TMDB**.",
             None, web("themoviedb.org/settings/api", '<div class="card"><b>API Read Access Token</b><div class="field long">'
                       + "&bull;" * 58 + '</div></div><div class="card hit"><b>API Key</b><div class="field">' + "&bull;" * 32 + '</div></div>'),
             "The right one has 32 characters: only numbers and the letters a to f."))

    # -- part 3 --------------------------------------------------------------------------------------------------------
    add(part(3, "Get your Fire TV Stick ready", "On your TV.", "You will add a free app called Downloader and let it install Kodi."))
    add(step("On the Fire TV home screen, choose **Find** and search for `Downloader`. Choose the orange app and press **Get** or **Download**.",
             None, tv('<div class="appcard"><i class="dl">&#11015;</i><div><h5>Downloader</h5><p>by AFTVnews</p><span class="btn hit">Get</span>'
                      '</div></div>', "fire"), "Or hold the microphone button and say “Downloader app”. Check it says **AFTVnews**."))
    add(step("Go back to **Settings**, then **My Fire TV**. Look for **Developer Options**. If you can see it, skip the next step."))
    add(step("If it is missing: choose **About**, stay on the top line (the name of your stick) and press **OK 7 times**. Then press Back.",
             "OK*7 BACK", tv_list("My Fire TV &rsaquo; About", [("Fire TV Stick 4K", ""), ("Storage", ""), ("Network", ""),
                                                          ("Check for Updates", "")], "Fire TV Stick 4K", "A small message tells you that you are a developer")))
    add(step("Open **Developer Options**, then **Install unknown apps**.", None,
             tv_list("My Fire TV &rsaquo; Developer Options", [("ADB debugging", "OFF"), ("Install unknown apps", "")], "Install unknown apps")))
    add(step("Choose **Downloader** and press OK so it says **ON**. Leave everything else OFF.", "OK",
             tv_list("Install unknown apps", [("Downloader", "ON"), ("Silk Browser", "OFF")], "Downloader"),
             "Older sticks show one switch called **Apps from Unknown Sources**. Turn that on. If Downloader is not in the list, open "
             "Downloader once, then restart your stick and look again."))

    # -- part 4 --------------------------------------------------------------------------------------------------------
    add(part(4, "Install Kodi", "On your TV.", "Kodi is a free media player. NovaFlix runs inside it."))
    add(step("Open **Downloader**. If it asks to use your files, choose **Allow**.", None,
             popup("Allow Downloader to access photos, media and files on your device?", "", ["Deny", "Allow"], "Allow")))
    add(step("Press OK on the address box. Type `kodi.tv/download/android` and choose **Go**.", None,
             tv('<div class="dlr"><ul><li class="on">Home</li><li>Browser</li><li>Files</li><li>Favorites</li><li>Settings</li></ul><div>'
                '<p>Enter a URL or Search Term:</p><div class="field w">kodi.tv/download/android</div><span class="btn orange hit">Go</span></div></div>', "fire")))
    add(step("The Kodi page opens. Move the pointer down to **ARMV7A (32BIT)** and press OK. The download starts.", None,
             shot("web_kodi_download", (501, 375, 153, 41), size=(912, 630)),
             "This is the right one for Fire TV Sticks, even new ones."))
    add(step("When it asks, choose **Install**. Wait until it says the app is installed, then choose **Done**.", None,
             popup("Kodi", "Do you want to install this app?", ["Cancel", "Install"], "Install")))
    add(step("Downloader asks what to do with the file. Choose **Delete**, then **Delete** again. This frees up space and does not remove Kodi.", None,
             popup("Status", "Download complete", ["Install", "Delete", "Done"], "Delete")))
    add(step("Press Home. Open your list of apps and choose **Kodi**. If it asks to use your files, choose **Allow**.", "HOME",
             popup("Allow Kodi to access photos, media and files on your device?", "", ["Deny", "Allow"], "Allow"),
             "The first start is slow. Wait until you see the Kodi menu."))

    # -- part 5 --------------------------------------------------------------------------------------------------------
    add(part(5, "Add NovaFlix to Kodi", "On your TV, in Kodi.", "From here the pictures are real. Blue on the screen means “this is lit up”."))
    add(sub("Let Kodi install NovaFlix"))
    add(step("On the Kodi menu, go to the **gear** at the top left.", "UP RIGHT OK", shot("01_home_gear", (120, 72, 68, 68))))
    add(step("Go to **System**, at the bottom right.", "DOWN*2 RIGHT*3 OK", shot("02_settings_system", (904, 492, 272, 168))))
    add(step("Move down to **Add-ons**. Do not press OK. Press Right.", "DOWN*until_Add-ons RIGHT", shot("03_system_addons", (2, 370, 310, 56))))
    add(step("Move down to **Unknown sources** and press OK.", "DOWN*2 OK", shot("04_unknown_off", (314, 214, 962, 46))))
    add(step("Kodi shows a warning. Move to **Yes** and press OK. The little switch moves to the right.", "LEFT OK", shot("05_unknown_warning", (454, 434, 172, 40)),
             "Kodi shows this to everyone who turns this on. Only add things from people you trust."))
    add(sub("Tell Kodi where NovaFlix is"))
    add(step("Press Back once. Go to **File manager**, at the top left.", "BACK UP*2 LEFT*3 OK", shot("10_filemanager_tile", (104, 85, 272, 168))))
    add(step("Go to **Add source**, on the left side.", "DOWN OK", shot("11_add_source", (2, 316, 538, 50))))
    add(step("The line **<None>** is already lit up. Press OK.", "OK", shot("12_add_source_box", (270, 220, 546, 46))))
    add(step("Type `https` with the letters on the screen. For the **:** sign, choose the **arrow** at the bottom first. Then **:** is where "
             "**;** was.", None, shot("13b_kb_shift", (350, 658, 50, 44), (772, 538, 46, 44)),
             "If the letters stay big after that, choose the arrow again."))
    add(step(f"Type the rest. The whole address must look exactly like this:\n`{ADDRESS}`\nThen go to **OK** on the right.", None,
             shot("14_keyboard_typed", (1022, 426, 208, 40), (126, 120, 1028, 70)),
             "Check every letter. There are no spaces and no capital letters."))
    add(step("Kodi fills in the name `novaflix-repo` for you. Move down to **OK** and press it.", "DOWN*until_OK OK", shot("16_source_ok", (454, 530, 172, 40))))
    add(sub("Install the NovaFlix Repository", "The repository is the place Kodi gets NovaFlix and its updates from."))
    add(step("Press Back once. Go to **Add-ons**.", "BACK RIGHT OK", shot("20_addons_tile", (372, 84, 270, 170))))
    add(step("Go to **Install from zip file**.", "DOWN*3 OK", shot("22_install_zip", (400, 366, 876, 50))))
    add(step("Go to **novaflix-repo**.", "DOWN*until_novaflix-repo OK", shot("23_zip_pick_source", (220, 284, 626, 46)),
             "The other names in your list may be different. That is fine."))
    add(step("Go to **repository.novaflix**. Be careful: three names look alike.", "DOWN*2 OK", shot("24_zip_folder", (220, 236, 626, 48))))
    add(step("Choose the file with the **highest number** at the end.", "DOWN*2 OK", shot("25_zip_file", (220, 236, 626, 48))))
    add(step("Wait for the message **NovaFlix Repository, Add-on installed** at the top right.", None, shot("26_repo_toast", (866, 72, 400, 76))))
    add(sub("Close Kodi and open it again"))
    add(box("warn", "Do not skip this", "On a new Kodi, the next part can get stuck on a turning circle if you do not close Kodi first."))
    add(step("Press Back until you see the Kodi menu. Go to the **power button** at the top left and press OK. Then choose **Exit**.",
             "BACK*until_the_menu LEFT OK OK", shot("28_power", (14, 72, 68, 68)), "**Exit** is the first choice, so you can press OK again."))
    add(step("Open **Kodi** again from your Fire TV apps. Wait 10 seconds."))
    add(sub("Install NovaFlix"))
    add(step("Go to the **gear**, then **Add-ons**.", "UP RIGHT OK RIGHT OK", shot("20_addons_tile", (372, 84, 270, 170))))
    add(step("Go to **Install from repository**.", "DOWN*2 OK", shot("27_install_from_repo", (400, 316, 876, 50))))
    add(step("Go to **NovaFlix Repository**.", "DOWN*3 OK", shot("30_repo_list", (400, 416, 876, 50))))
    add(step("Go to **Video add-ons**.", "DOWN*2 OK", shot("31_repo_open", (400, 366, 876, 50))))
    add(step("Go to **NovaFlix**.", "DOWN OK", shot("32_novaflix_row", (400, 366, 876, 50))))
    add(step("**Install** is already lit up. Press OK.", "OK", shot("33_novaflix_info", (974, 574, 150, 68))))
    add(step("Wait for the message **NovaFlix, Add-on installed**.", None, shot("35_install2", (866, 72, 400, 76))))

    # -- part 6 --------------------------------------------------------------------------------------------------------
    add(part(6, "Open NovaFlix and put in your keys", "On your TV, in Kodi.", "Have your note with the two keys ready."))
    add(step("Press Back until you see the Kodi menu. Move down to **Add-ons**.", "BACK*until_the_menu DOWN*until_Add-ons",
             shot("70_home_addons", (2, 350, 306, 62))))
    add(step("Go to the **NovaFlix** picture and press OK.", "RIGHT DOWN OK", shot("72_tile", (352, 256, 212, 264)),
             "This is how you open NovaFlix every time from now on."))
    add(step("The first time only, Kodi asks to download the rest of NovaFlix. Choose **Yes** and wait.", "LEFT OK", shot("36_addon_required", (454, 434, 172, 40))))
    add(step("NovaFlix opens and asks for your TMDB key. Choose **Yes**.", "OK", shot("39_ask_tmdb", (380, 440, 142, 58))))
    add(step("The settings open. Go to **TorBox** on the left.", "LEFT DOWN*3", shot("51_torbox_tab", (66, 316, 234, 54))))
    add(step("Go to **API key** and press OK.", "RIGHT OK", shot("52_torbox_field", (320, 126, 706, 46))))
    add(step("First choose **Show password**, so you can see what you type. Then type your **TorBox** key, with the dashes. Check it, then choose **OK**.",
             None, shot("54_torbox_shown", (1022, 534, 208, 40), (126, 120, 1028, 70)),
             "The button says **Hide password** once it is on. The key in this picture is made up. Yours is different."))
    add(step("Now press **Right** until **OK** on the right is lit up. Do not press OK yet.", "RIGHT*until_OK", shot("55b_right_ok", (1054, 134, 172, 40)),
             "Do not use Left here. It only moves inside the key you typed."))
    add(step("Press Right once more. You are back on the left side. Go down to **TMDB**.", "RIGHT DOWN", shot("56_tmdb_tab", (66, 380, 234, 54))))
    add(step("Press Right, then OK. Type your **TMDB** key the same way: **Show password**, type, check, **OK**.", "RIGHT OK"))
    add(step("Press **Right** until **OK** is lit up. This time press OK. Your keys are saved.", "RIGHT*until_OK OK", shot("57_tmdb_done", (1054, 134, 172, 40))))
    add(step("NovaFlix now fills with films and shows. **You are done!**", None, shot("90_novaflix_home")))
    add(box("tip", "Make it a bit safer", "You can turn **Downloader** back OFF now: Settings, My Fire TV, Developer Options, Install unknown apps. "
            "Kodi and NovaFlix keep working."))

    # -- every day -----------------------------------------------------------------------------------------------------
    _md.append("---")
    add(bullets("daily", "##", "Every day", "**Open it:** Kodi, then Add-ons, then the NovaFlix picture.",
                "**Menu:** press Left until the menu opens. You will find Search, Continue Watching, My List and Explore there.",
                "**Updates:** Kodi installs new versions of NovaFlix by itself.",
                "**Fair use:** only watch what you have the right to watch where you live."))

    # -- help ----------------------------------------------------------------------------------------------------------
    _md.append("---\n\n## If something goes wrong")
    add('<header class="part help"><span>Help</span><h2>If something goes wrong</h2></header>')
    add(fix("NovaFlix says \u201cCouldn\u2019t load. No connection\u201d",
            "If your Wi-Fi works, your TMDB key most likely has a typing mistake. Press **Left** to open the menu, go down to "
            "**Settings**, choose **NovaFlix settings**, then **TMDB**, and open the key. Choose **Show password** and compare it with "
            "your note. Your old key is still in the box: take out the wrong letters with the arrow that has an **x** in it, at the "
            "end of the row with the space bar. Choose **OK**, press Right until **OK** is lit up and press it. Then choose **Retry**.",
            shot("58_after_save"), shot("61_menu_settings", (4, 656, 160, 48))))
    add(fix("The NovaFlix Repository only shows a turning circle",
            "Pull the power out of your Fire TV Stick, wait 10 seconds and plug it back in. Open Kodi and go on from "
            "\u201cInstall NovaFlix\u201d."))
    add(fix("novaflix-repo does not open, or gives an error",
            "The address has a typing mistake. In Kodi go to the gear, then **File manager**. Go to **novaflix-repo**, press the "
            "**Menu** button (three lines), choose **Edit source** and check every letter.", shot("80_edit_source", (120, 280, 300, 44))))
    add(fix("Films show up, but nothing plays",
            "Check that your TorBox plan is a paid one and still running. Then check your TorBox key: menu, **Settings**, "
            "**NovaFlix settings**, **TorBox**. Choose **Show password** and correct it the same way as the TMDB key above."))
    add(fix("I cannot find Developer Options, or Downloader is not in the list",
            "Restart the stick: Settings, My Fire TV, Restart. Then look again. If your stick is one of the kinds listed in Part 1, "
            "it cannot run Kodi."))
    foot = ("Made for NovaFlix 0.5.2 and Kodi 21.3, December 2026. NovaFlix uses the TMDB API but is not endorsed or certified by "
            "TMDB. It is not made by or linked to Amazon, Kodi or TorBox.")
    _md.append(f"---\n\n{foot}\n\nFor people who already know Kodi, and for publishing updates: [INSTALL.md](INSTALL.md).")
    add(f'<p class="foot">{foot}</p>')
    return "\n".join(out)


CSS = """
@page{size:148mm 210mm;margin:10mm 10mm 13mm;@bottom-center{content:counter(page);font:9pt 'Segoe UI';color:#7a858f}}
*{box-sizing:border-box}html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;font:11.5pt/1.42 'Segoe UI',Arial,sans-serif;color:#15202b}
p{margin:0}h1,h2,h3,h4,h5{margin:0;line-height:1.15}code{font:600 .95em Consolas,monospace;background:#e8f6fb;color:#005a75;padding:0 3px;border-radius:3px;overflow-wrap:anywhere}
.cover{background:#05070a;color:#fff;border-radius:6mm;padding:9mm 8mm;text-align:center;margin-bottom:6mm}.cover img{width:34mm}
.cover h1{font-size:23pt;margin:4mm 0 2mm}.cover p{color:#c3ccd4}
.need h3,.how h3{font-size:14pt;margin-bottom:2mm}.need ul,.daily ul{margin:0;padding-left:5mm}.need li,.daily li{margin-bottom:1.6mm}
.how{break-before:page;margin-bottom:5mm}.remotebox{display:flex;gap:6mm;align-items:center;margin:3mm 0 4mm}.remote{width:36mm;flex:none}
dl{display:grid;grid-template-columns:auto 1fr;gap:3mm 4mm;margin:0}dt{font-weight:700;font-family:'Segoe UI','Segoe UI Symbol';white-space:nowrap}dd{margin:0}
.demo{display:inline-block;width:9mm;height:5mm;border:1mm solid #ff7a00;border-radius:2mm;vertical-align:middle}
.part{break-before:page;background:#05070a;color:#fff;border-radius:4mm;padding:5mm 6mm;margin-bottom:5mm;break-after:avoid}
.part span{color:#2cc4f0;font-weight:700}.part h2{font-size:19pt;margin:.5mm 0 1.5mm}.part p{color:#d5dce2;font-size:11pt}
.sub{font-size:14pt;color:#006a8a;margin:2mm 0 3mm;break-after:avoid}.lead{margin-bottom:3mm;break-after:avoid}
.step{break-inside:avoid;margin-bottom:6mm}.line{display:flex;gap:3mm;margin-bottom:2mm}.line>div{flex:1;min-width:0}.line p{white-space:pre-line}
.num{flex:none;min-width:8.5mm;height:8.5mm;padding:0 1mm;border-radius:4.3mm;background:#006a8a;color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center}
.keys{display:flex;flex-wrap:wrap;gap:1.2mm;align-items:center;margin-top:1.4mm}.key{background:#15191f;color:#fff;border-radius:1.6mm;padding:.5mm 2.2mm;font:600 9.5pt 'Segoe UI','Segoe UI Symbol'}
.key i{font-style:normal;color:#8fe0f7;margin-left:1.2mm}.k-ok{background:#c65300}.k-ok i{color:#fff}.then{font-size:9pt;color:#5d6871}
.shot{position:relative;border-radius:2mm;overflow:hidden;width:118mm;margin:0 auto;box-shadow:0 0 0 .3mm #c9d1d8}.shot img{display:block;width:100%}
.ring,.hit{outline:.9mm solid #ff7a00;outline-offset:.4mm;border-radius:1.4mm}.ring{position:absolute}
.note{margin:1.6mm auto 0;width:118mm;font-size:10pt;color:#4a5660}
.box{break-inside:avoid;border-radius:3mm;padding:3.5mm 5mm;margin-bottom:6mm}.box h3{font-size:12pt;margin-bottom:.8mm}
.warn{background:#fff1e3;border:.3mm solid #ffb876}.tip{background:#e5f7fd;border:.3mm solid #8dd8ef}
.draw{height:58mm;background:#10161d;color:#e9eef2;font-size:9.5pt;padding:4mm 5mm 6mm}.tag{position:absolute;right:2mm;bottom:1.2mm;font-size:7pt;color:#9aa6b0}
.draw h4{font-size:12pt;font-weight:600;margin-bottom:3mm}.draw i{font-style:normal}
.nav{display:flex;align-items:center;gap:3mm;height:9mm}.face{width:7mm;height:7mm;border-radius:50%;background:#52718c}.app{width:11mm;height:7mm;border-radius:1mm;background:#2a3641}
.gear{margin-left:auto;width:9mm;height:8mm;background:#2a3641;display:flex;align-items:center;justify-content:center;font:13pt 'Segoe UI Symbol'}
.hero{height:21mm;border-radius:2mm;background:linear-gradient(100deg,#234054,#17222c);margin:2mm 0 3mm}.row{display:flex;gap:2mm}.row i{flex:1;height:11mm;border-radius:1mm;background:#2a3641}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:3mm}.tiles i{height:16mm;background:#24303b;border-radius:1.4mm;display:flex;align-items:center;justify-content:center;text-align:center;padding:1mm}
.cols{display:flex;gap:6mm}.cols ul,.dlr ul,.split ul{list-style:none;margin:0;padding:0}.cols ul{flex:1.5}.cols li{display:flex;justify-content:space-between;background:#24303b;border-radius:1mm;padding:1.7mm 3mm;margin-bottom:1.8mm}
.cols em{font-style:normal;color:#8fe0f7;font-weight:600}.side{flex:1;color:#b9c4cd;align-self:center}.tiles .hit,.cols .hit{background:#e9eef2;color:#10161d}.cols .hit em{color:#006a8a}
.pair{display:flex;gap:4mm;width:118mm;margin:0 auto}.about{flex:1;background:#10161d;color:#e9eef2;border-radius:2mm;padding:4mm;display:flex;flex-direction:column}
.about small,.about span{color:#aab5be}.about span{margin-top:3mm}.about strong{font-size:15pt}.about b{margin-top:3mm}.yes{color:#5fe08d}.no{color:#ff9a8d}
.pop{background:#26313c;border-radius:2mm;padding:6mm;width:86mm;margin:4mm auto 0;text-align:center}.pop h5{font-size:12pt}.pop p{margin-top:2mm}.btns{display:flex;gap:4mm;justify-content:center;margin-top:5mm}
.btns i,.btn{background:#3a4753;border-radius:1.2mm;padding:1.3mm 5mm;font-weight:600;display:inline-block}.btns .hit{background:#e9eef2;color:#10161d}
.appcard{display:flex;gap:7mm;align-items:center;height:42mm;padding-left:8mm}.dl{width:26mm;height:26mm;border-radius:4mm;background:#f26c1f;font:34pt 'Segoe UI Symbol';display:flex;align-items:center;justify-content:center;color:#fff}
.appcard h5{font-size:16pt}.appcard p{margin:1mm 0 3mm;color:#b9c4cd}
.dlr{display:flex;gap:6mm;padding-top:3mm}.dlr li{padding:1.4mm 4mm;border-radius:1mm}.dlr .on{background:#f26c1f;color:#fff}.dlr>div{flex:1;padding-top:4mm}
.field{border:.3mm solid #4a5865;border-radius:1.2mm;padding:1.4mm 3mm;margin:1.6mm 0;color:#aab5be;overflow:hidden;white-space:nowrap}.field.w{background:#fff;color:#15202b}.orange{background:#f26c1f;color:#fff;margin-top:2mm}
.web{padding:0}.bar{background:#2b343d;height:7mm;display:flex;align-items:center;gap:1.4mm;padding:0 3mm}.bar i{width:2.2mm;height:2.2mm;border-radius:50%;background:#65727e}
.bar span{background:#161c22;border-radius:2mm;padding:.4mm 4mm;margin-left:3mm;font-size:9pt}.page{padding:3mm 9mm}.page h5{font-size:12.5pt;margin-bottom:1.6mm}.c{text-align:center}.page .c{margin-top:1.4mm}
.green{background:#0c7a58;color:#fff}.page>.green{display:block;text-align:center}.in{padding:0 1.4mm;color:#7fdcf7}.card{background:#1a222a;border-radius:1.6mm;padding:1.6mm 4mm;margin-bottom:2.4mm}
.split{display:flex;gap:8mm;padding-top:2mm}.split li{padding:1.4mm 4mm;border-radius:1mm;color:#b9c4cd}.split .on{background:#01b4e4;color:#04222c;font-weight:700}.split p{margin-bottom:2.4mm}
.daily{break-inside:avoid;margin-bottom:6mm}.daily h3{font-size:17pt;margin-bottom:2.5mm}
.fix{break-inside:avoid;margin-bottom:5mm}.fix h3{font-size:12.5pt;margin-bottom:1mm}.two{display:flex;gap:4mm;margin-top:2.5mm}.two .shot{width:auto;flex:1}.one{margin-top:2.5mm}.one .shot{width:80mm}
.foot{font-size:8.5pt;color:#5d6871;border-top:.3mm solid #c9d1d8;padding-top:2.5mm}
"""


README_TOP = """<!-- Made by docs/setup-guide/build_guide.py. Change the steps there, not here. -->

<p align="center"><img src="docs/setup-guide/img/logo.png" width="160" alt="NovaFlix"></p>

# NovaFlix on your Fire TV Stick

NovaFlix is an add-on for Kodi. You browse films and TV shows and play them through your own TorBox account.

This guide shows every step with a picture. You do not need to know anything about computers.
To print it or send it to someone, use the [PDF version](docs/setup-guide/NovaFlix-Setup-Guide.pdf).
"""


def page(body, css=""):
    base = Path(HERE).as_uri() + "/"
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>NovaFlix setup guide</title><base href="{base}">'
            f'<style>{CSS}{css}</style></head><body>{body}</body></html>')


def browse(tmp, body, *options):
    """Runs the browser once, without a window, on a page with this HTML."""
    browser = next((b for b in BROWSERS if os.path.exists(b)), None)
    if browser is None:
        sys.exit("Edge or Chrome not found")
    source = os.path.join(tmp, "guide.html")
    with open(source, "w", encoding="utf-8") as f:
        f.write(body)
    subprocess.run([browser, "--headless", "--disable-gpu", f"--user-data-dir={os.path.join(tmp, 'profile')}",
                    "--allow-file-access-from-files", *options, Path(source).as_uri()],
                   check=True, capture_output=True, timeout=60)


CELL, COLUMNS, ROWS, SCALE = (520, 400), 3, 6, 2  # pictures are photographed on white sheets of 18, then cut out


def readme_pictures(tmp):
    os.makedirs(PICTURES, exist_ok=True)
    for old in glob.glob(os.path.join(PICTURES, "*.jpg")):
        os.remove(old)
    css = (f"body{{width:{CELL[0] * COLUMNS}px;display:grid;grid-template-columns:repeat({COLUMNS},{CELL[0]}px);"
           f"grid-auto-rows:{CELL[1]}px}}.cell{{padding:10px;overflow:hidden}}.cell>*{{margin:0}}")
    for start in range(0, len(_pictures), COLUMNS * ROWS):
        group = _pictures[start:start + COLUMNS * ROWS]
        sheet = os.path.join(tmp, f"sheet-{start}.png")
        browse(tmp, page("".join(f'<div class="cell">{x}</div>' for _, x in group), css), f"--screenshot={sheet}", "--hide-scrollbars",
               f"--window-size={CELL[0] * COLUMNS},{CELL[1] * ROWS}", f"--force-device-scale-factor={SCALE}")
        with Image.open(sheet) as image:
            image = image.convert("RGB")
        for i, (name, _) in enumerate(group):
            x, y = (i % COLUMNS) * CELL[0] * SCALE, (i // COLUMNS) * CELL[1] * SCALE
            cell = image.crop((x, y, x + CELL[0] * SCALE, y + CELL[1] * SCALE))
            edges = ImageChops.difference(cell, Image.new("RGB", cell.size, "white")).getbbox()
            if edges is None or edges[3] >= cell.size[1]:
                sys.exit(f"{name}: the picture is empty or taller than its cell")
            cell.crop(edges).save(os.path.join(PICTURES, f"{name}.jpg"), quality=85, optimize=True)


def main():
    body = content()
    parts = [line[3:] for piece in _md for line in piece.splitlines() if line.startswith("## ")]
    links = [f"- [{x}](#{re.sub(r'[^a-z0-9 -]', '', x.lower()).replace(' ', '-')})" for x in parts]
    with open(README, "w", encoding="utf-8", newline="\n") as f:
        f.write(README_TOP + "\n" + "\n".join(links) + "\n\n" + "\n\n".join(_md) + "\n")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        printed = os.path.join(tmp, "guide.pdf")  # printed here first: a failed print never passes for the old PDF
        browse(tmp, page(body), "--no-pdf-header-footer", f"--print-to-pdf={printed}")
        shutil.copyfile(printed, PDF)
        readme_pictures(tmp)
    print(f"{_count} steps, {len(_pictures)} pictures; PDF {os.path.getsize(PDF) // 1024} KB")


if __name__ == "__main__":
    main()
