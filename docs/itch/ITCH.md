# Last Light on itch.io

The itch version is the **no-Python** version: players download it, open it, and play. It's
**pay what you want ($0 minimum, suggested $0.99)**. The website and GitHub stay free for anyone happy to
install Python; the itch builds are for people who want the easy version (and want to tip).

## 1. Create the page (once, in your browser)

1. Sign in at <https://itch.io> (or make an account). Click the arrow next to your name → **Upload new project**.
2. Fill in:
   | Field | What to put |
   |---|---|
   | **Title** | `Last Light` |
   | **Project URL** | `last-light` (your page becomes `yourname.itch.io/last-light`) |
   | **Short description or tagline** | `Gather by day. Build by dusk. Survive the night — together.` |
   | **Classification** | Games |
   | **Kind of project** | Downloadable |
   | **Release status** | Released (or "In development" if you'd rather) |
   | **Pricing** | **$0 or donate** → Suggested donation: **$0.99** |
   | **Uploads** | Skip for now - butler uploads the builds (step 3). |
   | **Description** | Paste the text from section 4 below. |
   | **Genre** | Survival |
   | **Tags** | `survival`, `crafting`, `base-building`, `zombies`, `co-op`, `low-poly`, `3d`, `local-co-op`, `split-screen`, `day-night-cycle` |
   | **AI disclosure** | itch asks whether the project uses generative AI. Answer it honestly for how the game was made. |
   | **Cover image** | `docs/itch/cover.png` (630×500) |
   | **Screenshots** | the five pictures in `docs/img/` (base-night, lair, camp, tower, lake), plus any in-game ones you like |
3. **Visibility & access**: leave it on **Draft** until the builds are uploaded and you've tried them.
   Click **Save & view page**.
4. Tell me your itch username (the part before `.itch.io`).

## 2. Build the game files

* **Mac** (on your Mac): `python3 tools/build_itch.py` → `~/Library/Caches/LastLight-itch/mac/Last Light.app`.
  It builds, signs, starts the built game once by itself, and checks it made a world.
* **Windows**: GitHub builds it. On github.com open the repo → **Actions** → **itch build** →
  **Run workflow**. After ~10 minutes, download **last-light-Windows** under *Artifacts* and unzip it.
  (It builds a Mac copy too, as a backup.)

## 3. Upload with butler (itch's uploader)

Install once: download butler from <https://itch.io/docs/butler/installing.html> (or `brew install --cask butler`
if you use Homebrew), then in this chat type `! butler login` - it opens your browser to say yes.

Then each release:
```
ITCH_TARGET=yourname/last-light python3 tools/build_itch.py --push        # Mac build -> channel "mac"
butler push "path/to/unzipped/last-light-Windows" yourname/last-light:windows --userversion 2.1.0
```
butler only uploads what changed, and the **itch app** then updates players automatically.
Channel names `mac` and `windows` make itch tag the downloads with the right platform.

## 4. Store page text (paste into Description)

> **Gather by day. Build by dusk. Survive the night — together.**
>
> Chop trees, mine rocks and hunt while the sun is up. When it goes down, the dead come for you — so build
> walls, light fires and hold out until dawn.
>
> * **A big world to explore** — forests, frozen tundra, ash fields, highlands, swamps and rivers, with caves
>   and the glowing Crystal Hollows underneath.
> * **Build your base** — walls (turn them and join them into any shape), gates, bridges over rivers and
>   ponds, fires, lanterns and turrets.
> * **Bosses in their lairs** — wake them at the altar when *you* are ready.
> * **About 30 places to discover** — camps, ruins, huts, graves, shrines and sunken boats, with loot and
>   new recipes.
> * **Tame pets**, craft gear, repair it at the anvil, and fish, farm and cook.
> * **Play together** — online with friends on the same Wi-Fi, or **split-screen on one computer** with
>   controllers.
> * Keyboard + mouse or an Xbox controller. First-person view too.
>
> You will die a lot — and get a little better every time.
>
> **Free to play** — pay what you want if you'd like to support it.
>
> **How to play:** download it, open it, play. Nothing else to install.
> *Mac:* the first time, macOS says it "can't be opened" (the game isn't from the App Store). Click **Done**,
> then **System Settings → Privacy & Security → Open Anyway**. Installing through the **itch app** avoids this
> and updates the game automatically.
> *Windows:* if a blue "Windows protected your PC" box appears, click **More info → Run anyway**.
>
> Your saves live in your user folder (Mac: `~/Library/Application Support/Last Light`, Windows:
> `%APPDATA%\Last Light`), so updates never touch them.

## Notes

* The builds are not Apple-notarized (that needs the $99/year Apple Developer Program), hence the one-time
  "Open Anyway" on Mac.
* The itch builds don't self-update like the Python version: itch (and the itch app) handles updates.
  The title screen tells itch players a new version is out "on itch.io".
* Before each release, bump `version.json` so `--userversion` and the title screen show the new number.
