<!-- Made by docs/setup-guide/build_guide.py. Change the steps there, not here. -->

<p align="center"><img src="docs/setup-guide/img/logo.png" width="160" alt="NovaFlix"></p>

# NovaFlix on your Fire TV Stick

NovaFlix is an add-on for Kodi. You browse films and TV shows and play them through your own TorBox account.

This guide shows every step with a picture. You do not need to know anything about computers.
To print it or send it to someone, use the [PDF version](docs/setup-guide/NovaFlix-Setup-Guide.pdf).

- [What you need](#what-you-need)
- [How to follow the pictures](#how-to-follow-the-pictures)
- [Part 1: Check your Fire TV Stick](#part-1-check-your-fire-tv-stick)
- [Part 2: Get your two keys](#part-2-get-your-two-keys)
- [Part 3: Get your Fire TV Stick ready](#part-3-get-your-fire-tv-stick-ready)
- [Part 4: Install Kodi](#part-4-install-kodi)
- [Part 5: Add NovaFlix to Kodi](#part-5-add-novaflix-to-kodi)
- [Part 6: Open NovaFlix and put in your keys](#part-6-open-novaflix-and-put-in-your-keys)
- [Every day](#every-day)
- [If something goes wrong](#if-something-goes-wrong)

## What you need

- A Fire TV Stick that is already working on your TV and Wi-Fi. Part 1 checks it is the right kind.
- A computer or phone, to make two accounts.
- A **paid TorBox plan**. The cheapest was $3 a month in December 2026. The free plan does not work with NovaFlix.
- A free TMDB account. This gives NovaFlix its posters and film details.

## How to follow the pictures

<img src="docs/setup-guide/readme/remote.jpg" width="480" alt="The buttons on the Fire TV remote">

An **orange ring** on a picture shows what to choose. The buttons under each step show what to press. **×3** means press it 3 times.

> [!TIP]
> **One rule.** Look at your TV before you press OK. If the right thing is not lit up yet, keep moving until it is. If you get lost, press Back.

---

## Part 1: Check your Fire TV Stick

**On your TV.** Some newer sticks cannot run Kodi, the app NovaFlix lives in. Check this first, before you pay for anything.

**Step 1.** On the Fire TV home screen, go to the **gear** (Settings) and press OK. It is usually at the far right.

<img src="docs/setup-guide/readme/step-01.jpg" width="560" alt="Step 1: On the Fire TV home screen, go to the gear (Settings) and press OK. It is usually at the far right.">

_Note:_ Can't find it? Hold the microphone button on the remote and say “open settings”.

**Step 2.** Choose **My Fire TV**.

<img src="docs/setup-guide/readme/step-02.jpg" width="560" alt="Step 2: Choose My Fire TV.">

_Note:_ On a TV with Fire TV built in, it is called **Device &amp; Software**.

**Step 3.** Choose **About**. Then look for **Software Version**.

<img src="docs/setup-guide/readme/step-03.jpg" width="560" alt="Step 3: Choose About. Then look for Software Version.">

_Note:_ The words matter, not the exact number. **Fire OS** is good. If it only says **OS** and a number starting with 1, stop here: this stick cannot run Kodi.

> [!WARNING]
> **Sticks that do not work.** Fire TV Stick 4K Select (2025), the Fire TV Stick HD that came out in 2026, and the newest plain Fire TV Stick 4K (3rd generation). Nothing in this guide can change that. A Fire TV Stick 4K Plus or 4K Max does work.

---

## Part 2: Get your two keys

**On a computer or phone.** A key is a long code, like a password, that lets NovaFlix use your account. You need one from TorBox and one from TMDB. A computer is easier than a phone for this part.

> [!WARNING]
> **Keep both keys to yourself.** Anyone who has your TorBox key can use your account. Do not send it to other people or show it in a photo. Everyone needs their own two keys.

### Key 1: TorBox

**Step 4.** Go to [torbox.app](https://torbox.app) and press **LOGIN**. Then press **Sign up** and make an account with your email, or use the Google or Apple button.

<img src="docs/setup-guide/readme/step-04.jpg" width="560" alt="Step 4: Go to torbox.app and press LOGIN. Then press Sign up and make an account with your email, or use the Google or Apple button.">

**Step 5.** Open [torbox.app/pricing](https://torbox.app/pricing) and buy the **Essential** plan or a bigger one. Do not pick Free: it has no key for apps.

<img src="docs/setup-guide/readme/step-05.jpg" width="560" alt="Step 5: Open torbox.app/pricing and buy the Essential plan or a bigger one. Do not pick Free: it has no key for apps.">

_Note:_ Prices are from December 2026 and may change.

**Step 6.** Open [torbox.app/settings](https://torbox.app/settings). Scroll down to **API Key** and press **Copy API Key**.

<img src="docs/setup-guide/readme/step-06.jpg" width="560" alt="Step 6: Open torbox.app/settings. Scroll down to API Key and press Copy API Key.">

**Step 7.** Save the key somewhere you can read it next to your TV, and call it **TorBox**. A note on your phone is best. It has 36 characters: numbers, the letters a to f, and 4 dashes.

_Note:_ Are you on a computer? Send the key to yourself in an email, or write it down on paper.

### Key 2: TMDB

**Step 8.** Go to [themoviedb.org/signup](https://www.themoviedb.org/signup). Make a free account with Google, Apple or your email.

<img src="docs/setup-guide/readme/step-08.jpg" width="560" alt="Step 8: Go to themoviedb.org/signup. Make a free account with Google, Apple or your email.">

_Note:_ If you use your email, TMDB sends you a message. Open it and press the link inside before you go on.

**Step 9.** When you are logged in, open [themoviedb.org/settings/api](https://www.themoviedb.org/settings/api). Ask for a new key. If it gives you a choice, pick **Developer**.

<img src="docs/setup-guide/readme/step-09.jpg" width="560" alt="Step 9: When you are logged in, open themoviedb.org/settings/api. Ask for a new key. If it gives you a choice, pick Developer.">

**Step 10.** Read and accept the terms, then fill in the short form. Say it is for **personal use**. For the name write `NovaFlix`. If it asks for a website, use `chiefabs6-ops.github.io/novaflix-repo`.

_Note:_ TMDB can change this form, so the questions may be in a different order.

**Step 11.** Copy the one called **API Key**. Do not copy the very long **API Read Access Token**. Save it in the same note and call it **TMDB**.

<img src="docs/setup-guide/readme/step-11.jpg" width="560" alt="Step 11: Copy the one called API Key. Do not copy the very long API Read Access Token. Save it in the same note and call it TMDB.">

_Note:_ The right one has 32 characters: only numbers and the letters a to f.

---

## Part 3: Get your Fire TV Stick ready

**On your TV.** You will add a free app called Downloader and let it install Kodi.

**Step 12.** On the Fire TV home screen, choose **Find** and search for `Downloader`. Choose the orange app and press **Get** or **Download**.

<img src="docs/setup-guide/readme/step-12.jpg" width="560" alt="Step 12: On the Fire TV home screen, choose Find and search for Downloader. Choose the orange app and press Get or Download.">

_Note:_ Or hold the microphone button and say “Downloader app”. Check it says **AFTVnews**.

**Step 13.** Go back to **Settings**, then **My Fire TV**. Look for **Developer Options**. If you can see it, skip the next step.

**Step 14.** If it is missing: choose **About**, stay on the top line (the name of your stick) and press **OK 7 times**. Then press Back.

Press <kbd>OK</kbd> &times;7, then <kbd>Back</kbd>

<img src="docs/setup-guide/readme/step-14.jpg" width="560" alt="Step 14: If it is missing: choose About, stay on the top line (the name of your stick) and press OK 7 times. Then press Back.">

**Step 15.** Open **Developer Options**, then **Install unknown apps**.

<img src="docs/setup-guide/readme/step-15.jpg" width="560" alt="Step 15: Open Developer Options, then Install unknown apps.">

**Step 16.** Choose **Downloader** and press OK so it says **ON**. Leave everything else OFF.

Press <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-16.jpg" width="560" alt="Step 16: Choose Downloader and press OK so it says ON. Leave everything else OFF.">

_Note:_ Older sticks show one switch called **Apps from Unknown Sources**. Turn that on. If Downloader is not in the list, open Downloader once, then restart your stick and look again.

---

## Part 4: Install Kodi

**On your TV.** Kodi is a free media player. NovaFlix runs inside it.

**Step 17.** Open **Downloader**. If it asks to use your files, choose **Allow**.

<img src="docs/setup-guide/readme/step-17.jpg" width="560" alt="Step 17: Open Downloader. If it asks to use your files, choose Allow.">

**Step 18.** Press OK on the address box. Type `kodi.tv/download/android` and choose **Go**.

<img src="docs/setup-guide/readme/step-18.jpg" width="560" alt="Step 18: Press OK on the address box. Type kodi.tv/download/android and choose Go.">

**Step 19.** The Kodi page opens. Move the pointer down to **ARMV7A (32BIT)** and press OK. The download starts.

<img src="docs/setup-guide/readme/step-19.jpg" width="560" alt="Step 19: The Kodi page opens. Move the pointer down to ARMV7A (32BIT) and press OK. The download starts.">

_Note:_ This is the right one for Fire TV Sticks, even new ones.

**Step 20.** When it asks, choose **Install**. Wait until it says the app is installed, then choose **Done**.

<img src="docs/setup-guide/readme/step-20.jpg" width="560" alt="Step 20: When it asks, choose Install. Wait until it says the app is installed, then choose Done.">

**Step 21.** Downloader asks what to do with the file. Choose **Delete**, then **Delete** again. This frees up space and does not remove Kodi.

<img src="docs/setup-guide/readme/step-21.jpg" width="560" alt="Step 21: Downloader asks what to do with the file. Choose Delete, then Delete again. This frees up space and does not remove Kodi.">

**Step 22.** Press Home. Open your list of apps and choose **Kodi**. If it asks to use your files, choose **Allow**.

Press <kbd>Home</kbd>

<img src="docs/setup-guide/readme/step-22.jpg" width="560" alt="Step 22: Press Home. Open your list of apps and choose Kodi. If it asks to use your files, choose Allow.">

_Note:_ The first start is slow. Wait until you see the Kodi menu.

---

## Part 5: Add NovaFlix to Kodi

**On your TV, in Kodi.** From here the pictures are real. Blue on the screen means “this is lit up”.

### Let Kodi install NovaFlix

**Step 23.** On the Kodi menu, go to the **gear** at the top left.

Press <kbd>Up</kbd>, then <kbd>Right</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-23.jpg" width="560" alt="Step 23: On the Kodi menu, go to the gear at the top left.">

**Step 24.** Go to **System**, at the bottom right.

Press <kbd>Down</kbd> &times;2, then <kbd>Right</kbd> &times;3, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-24.jpg" width="560" alt="Step 24: Go to System, at the bottom right.">

**Step 25.** Move down to **Add-ons**. Do not press OK. Press Right.

Press <kbd>Down</kbd> until Add-ons, then <kbd>Right</kbd>

<img src="docs/setup-guide/readme/step-25.jpg" width="560" alt="Step 25: Move down to Add-ons. Do not press OK. Press Right.">

**Step 26.** Move down to **Unknown sources** and press OK.

Press <kbd>Down</kbd> &times;2, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-26.jpg" width="560" alt="Step 26: Move down to Unknown sources and press OK.">

**Step 27.** Kodi shows a warning. Move to **Yes** and press OK. The little switch moves to the right.

Press <kbd>Left</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-27.jpg" width="560" alt="Step 27: Kodi shows a warning. Move to Yes and press OK. The little switch moves to the right.">

_Note:_ Kodi shows this to everyone who turns this on. Only add things from people you trust.

### Tell Kodi where NovaFlix is

**Step 28.** Press Back once. Go to **File manager**, at the top left.

Press <kbd>Back</kbd>, then <kbd>Up</kbd> &times;2, then <kbd>Left</kbd> &times;3, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-28.jpg" width="560" alt="Step 28: Press Back once. Go to File manager, at the top left.">

**Step 29.** Go to **Add source**, on the left side.

Press <kbd>Down</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-29.jpg" width="560" alt="Step 29: Go to Add source, on the left side.">

**Step 30.** The line **&lt;None>** is already lit up. Press OK.

Press <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-30.jpg" width="560" alt="Step 30: The line &lt;None&gt; is already lit up. Press OK.">

**Step 31.** Type `https` with the letters on the screen. For the **:** sign, choose the **arrow** at the bottom first. Then **:** is where **;** was.

<img src="docs/setup-guide/readme/step-31.jpg" width="560" alt="Step 31: Type https with the letters on the screen. For the : sign, choose the arrow at the bottom first. Then : is where ; was.">

_Note:_ If the letters stay big after that, choose the arrow again.

**Step 32.** Type the rest. The whole address must look exactly like this:<br>
`https://chiefabs6-ops.github.io/novaflix-repo/`<br>
Then go to **OK** on the right.

<img src="docs/setup-guide/readme/step-32.jpg" width="560" alt="Step 32: Type the rest. The whole address must look exactly like this: https://chiefabs6-ops.github.io/novaflix-repo/ Then go to OK on the right.">

_Note:_ Check every letter. There are no spaces and no capital letters.

**Step 33.** Kodi fills in the name `novaflix-repo` for you. Move down to **OK** and press it.

Press <kbd>Down</kbd> until OK, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-33.jpg" width="560" alt="Step 33: Kodi fills in the name novaflix-repo for you. Move down to OK and press it.">

### Install the NovaFlix Repository

The repository is the place Kodi gets NovaFlix and its updates from.

**Step 34.** Press Back once. Go to **Add-ons**.

Press <kbd>Back</kbd>, then <kbd>Right</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-34.jpg" width="560" alt="Step 34: Press Back once. Go to Add-ons.">

**Step 35.** Go to **Install from zip file**.

Press <kbd>Down</kbd> &times;3, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-35.jpg" width="560" alt="Step 35: Go to Install from zip file.">

**Step 36.** Go to **novaflix-repo**.

Press <kbd>Down</kbd> until novaflix-repo, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-36.jpg" width="560" alt="Step 36: Go to novaflix-repo.">

_Note:_ The other names in your list may be different. That is fine.

**Step 37.** Go to **repository.novaflix**. Be careful: three names look alike.

Press <kbd>Down</kbd> &times;2, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-37.jpg" width="560" alt="Step 37: Go to repository.novaflix. Be careful: three names look alike.">

**Step 38.** Choose the file with the **highest number** at the end.

Press <kbd>Down</kbd> &times;2, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-38.jpg" width="560" alt="Step 38: Choose the file with the highest number at the end.">

**Step 39.** Wait for the message **NovaFlix Repository, Add-on installed** at the top right.

<img src="docs/setup-guide/readme/step-39.jpg" width="560" alt="Step 39: Wait for the message NovaFlix Repository, Add-on installed at the top right.">

### Close Kodi and open it again

> [!WARNING]
> **Do not skip this.** On a new Kodi, the next part can get stuck on a turning circle if you do not close Kodi first.

**Step 40.** Press Back until you see the Kodi menu. Go to the **power button** at the top left and press OK. Then choose **Exit**.

Press <kbd>Back</kbd> until the menu, then <kbd>Left</kbd>, then <kbd>OK</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-40.jpg" width="560" alt="Step 40: Press Back until you see the Kodi menu. Go to the power button at the top left and press OK. Then choose Exit.">

_Note:_ **Exit** is the first choice, so you can press OK again.

**Step 41.** Open **Kodi** again from your Fire TV apps. Wait 10 seconds.

### Install NovaFlix

**Step 42.** Go to the **gear**, then **Add-ons**.

Press <kbd>Up</kbd>, then <kbd>Right</kbd>, then <kbd>OK</kbd>, then <kbd>Right</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-42.jpg" width="560" alt="Step 42: Go to the gear, then Add-ons.">

**Step 43.** Go to **Install from repository**.

Press <kbd>Down</kbd> &times;2, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-43.jpg" width="560" alt="Step 43: Go to Install from repository.">

**Step 44.** Go to **NovaFlix Repository**.

Press <kbd>Down</kbd> &times;3, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-44.jpg" width="560" alt="Step 44: Go to NovaFlix Repository.">

**Step 45.** Go to **Video add-ons**.

Press <kbd>Down</kbd> &times;2, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-45.jpg" width="560" alt="Step 45: Go to Video add-ons.">

**Step 46.** Go to **NovaFlix**.

Press <kbd>Down</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-46.jpg" width="560" alt="Step 46: Go to NovaFlix.">

**Step 47.** **Install** is already lit up. Press OK.

Press <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-47.jpg" width="560" alt="Step 47: Install is already lit up. Press OK.">

**Step 48.** Wait for the message **NovaFlix, Add-on installed**.

<img src="docs/setup-guide/readme/step-48.jpg" width="560" alt="Step 48: Wait for the message NovaFlix, Add-on installed.">

---

## Part 6: Open NovaFlix and put in your keys

**On your TV, in Kodi.** Have your note with the two keys ready.

**Step 49.** Press Back until you see the Kodi menu. Move down to **Add-ons**.

Press <kbd>Back</kbd> until the menu, then <kbd>Down</kbd> until Add-ons

<img src="docs/setup-guide/readme/step-49.jpg" width="560" alt="Step 49: Press Back until you see the Kodi menu. Move down to Add-ons.">

**Step 50.** Go to the **NovaFlix** picture and press OK.

Press <kbd>Right</kbd>, then <kbd>Down</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-50.jpg" width="560" alt="Step 50: Go to the NovaFlix picture and press OK.">

_Note:_ This is how you open NovaFlix every time from now on.

**Step 51.** The first time only, Kodi asks to download the rest of NovaFlix. Choose **Yes** and wait.

Press <kbd>Left</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-51.jpg" width="560" alt="Step 51: The first time only, Kodi asks to download the rest of NovaFlix. Choose Yes and wait.">

**Step 52.** NovaFlix opens and asks for your TMDB key. Choose **Yes**.

Press <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-52.jpg" width="560" alt="Step 52: NovaFlix opens and asks for your TMDB key. Choose Yes.">

**Step 53.** The settings open. Go to **TorBox** on the left.

Press <kbd>Left</kbd>, then <kbd>Down</kbd> &times;3

<img src="docs/setup-guide/readme/step-53.jpg" width="560" alt="Step 53: The settings open. Go to TorBox on the left.">

**Step 54.** Go to **API key** and press OK.

Press <kbd>Right</kbd>, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-54.jpg" width="560" alt="Step 54: Go to API key and press OK.">

**Step 55.** First choose **Show password**, so you can see what you type. Then type your **TorBox** key, with the dashes. Check it, then choose **OK**.

<img src="docs/setup-guide/readme/step-55.jpg" width="560" alt="Step 55: First choose Show password, so you can see what you type. Then type your TorBox key, with the dashes. Check it, then choose OK.">

_Note:_ The button says **Hide password** once it is on. The key in this picture is made up. Yours is different.

**Step 56.** Now press **Right** until **OK** on the right is lit up. Do not press OK yet.

Press <kbd>Right</kbd> until OK

<img src="docs/setup-guide/readme/step-56.jpg" width="560" alt="Step 56: Now press Right until OK on the right is lit up. Do not press OK yet.">

_Note:_ Do not use Left here. It only moves inside the key you typed.

**Step 57.** Press Right once more. You are back on the left side. Go down to **TMDB**.

Press <kbd>Right</kbd>, then <kbd>Down</kbd>

<img src="docs/setup-guide/readme/step-57.jpg" width="560" alt="Step 57: Press Right once more. You are back on the left side. Go down to TMDB.">

**Step 58.** Press Right, then OK. Type your **TMDB** key the same way: **Show password**, type, check, **OK**.

Press <kbd>Right</kbd>, then <kbd>OK</kbd>

**Step 59.** Press **Right** until **OK** is lit up. This time press OK. Your keys are saved.

Press <kbd>Right</kbd> until OK, then <kbd>OK</kbd>

<img src="docs/setup-guide/readme/step-59.jpg" width="560" alt="Step 59: Press Right until OK is lit up. This time press OK. Your keys are saved.">

**Step 60.** NovaFlix now fills with films and shows. **You are done!**

<img src="docs/setup-guide/readme/step-60.jpg" width="560" alt="Step 60: NovaFlix now fills with films and shows. You are done!">

> [!TIP]
> **Make it a bit safer.** You can turn **Downloader** back OFF now: Settings, My Fire TV, Developer Options, Install unknown apps. Kodi and NovaFlix keep working.

---

## Every day

- **Open it:** Kodi, then Add-ons, then the NovaFlix picture.
- **Menu:** press Left until the menu opens. You will find Search, Continue Watching, My List and Explore there.
- **Updates:** Kodi installs new versions of NovaFlix by itself.
- **Fair use:** only watch what you have the right to watch where you live.

---

## If something goes wrong

### NovaFlix says “Couldn’t load. No connection”

If your Wi-Fi works, your TMDB key most likely has a typing mistake. Press **Left** to open the menu, go down to **Settings**, choose **NovaFlix settings**, then **TMDB**, and open the key. Choose **Show password** and compare it with your note. Your old key is still in the box: take out the wrong letters with the arrow that has an **x** in it, at the end of the row with the space bar. Choose **OK**, press Right until **OK** is lit up and press it. Then choose **Retry**.

<img src="docs/setup-guide/readme/help-1.jpg" width="400" alt="NovaFlix says “Couldn’t load. No connection”"> <img src="docs/setup-guide/readme/help-2.jpg" width="400" alt="NovaFlix says “Couldn’t load. No connection”">

### The NovaFlix Repository only shows a turning circle

Pull the power out of your Fire TV Stick, wait 10 seconds and plug it back in. Open Kodi and go on from “Install NovaFlix”.

### novaflix-repo does not open, or gives an error

The address has a typing mistake. In Kodi go to the gear, then **File manager**. Go to **novaflix-repo**, press the **Menu** button (three lines), choose **Edit source** and check every letter.

<img src="docs/setup-guide/readme/help-3.jpg" width="560" alt="novaflix-repo does not open, or gives an error">

### Films show up, but nothing plays

Check that your TorBox plan is a paid one and still running. Then check your TorBox key: menu, **Settings**, **NovaFlix settings**, **TorBox**. Choose **Show password** and correct it the same way as the TMDB key above.

### I cannot find Developer Options, or Downloader is not in the list

Restart the stick: Settings, My Fire TV, Restart. Then look again. If your stick is one of the kinds listed in Part 1, it cannot run Kodi.

---

Made for NovaFlix 0.5.2 and Kodi 21.3, December 2026. NovaFlix uses the TMDB API but is not endorsed or certified by TMDB. It is not made by or linked to Amazon, Kodi or TorBox.

For people who already know Kodi, and for publishing updates: [INSTALL.md](INSTALL.md).
