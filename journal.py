"""
journal.py - the Survivor Journal: what the team got and learned at every place it searched.

  * One shared journal for the whole team. The host writes an entry when someone searches a place
    (explore.open_near), and it travels with the rest of the explore state (explore._payload), so
    clients always see the same list. It's saved with the explore state too.
  * Newest first. Open it with J, or from the pause screen (the JOURNAL button, J or Y on a
    controller). Close with J / ESC / B / Y. Mouse wheel, UP / DOWN or the right stick scroll it.
  * Saves from before the journal: places already searched get a short "searched before the journal"
    line (no loot detail - it wasn't kept).
"""
import arcade

from settings import *

MAX_ENTRIES = 150          # oldest entries drop off after this (keeps the synced state small)
FONT = ("Avenir Next", "Helvetica Neue", "Arial")
W, H = SCREEN_WIDTH, SCREEN_HEIGHT     # the UI's layout size (ui.py scales it to the window)


# =========================================================================== entries (pure)
def place_name(title):
    """'a ruined watchtower' -> 'Ruined Watchtower'."""
    words = title.split()
    if words and words[0].lower() in ("a", "an", "the"):
        words = words[1:]
    return " ".join(w[:1].upper() + w[1:] for w in words)


def make_entry(day, place, area, who, loot, learned):
    """One journal line. loot: [(item, n)], learned: [item]. Everything is plain JSON (it's synced & saved)."""
    return {"day": int(day) if day is not None else None, "place": str(place), "area": str(area or ""),
            "who": str(who) if who else "", "loot": [[str(i), int(n)] for i, n in (loot or ())],
            "learned": [str(r) for r in (learned or ())]}


def add(entries, entry):
    """Newest first; the list never grows past MAX_ENTRIES."""
    entries.insert(0, entry)
    del entries[MAX_ENTRIES:]
    return entries


def clean(raw):
    """Entries from a save or the network: drop anything malformed (never crash on a bad file)."""
    out = []
    for e in raw or ():
        if not isinstance(e, dict) or "place" not in e:
            continue
        try:
            loot = e.get("loot")
            out.append({"day": int(e["day"]) if e.get("day") is not None else None, "place": str(e["place"]),
                        "area": str(e.get("area") or ""), "who": str(e.get("who") or ""),
                        "loot": None if loot is None else [[str(i), int(n)] for i, n in loot if i in ITEMS],
                        "learned": [str(r) for r in e.get("learned") or () if r in ITEMS]})
        except (TypeError, ValueError):
            continue
    return out[:MAX_ENTRIES]


def entry_lines(e):
    """(header, [body lines]) in plain words."""
    day = f"Day {e['day']}" if e.get("day") is not None else "Before the journal"
    head = f"{day}  -  {e['place']}" + (f"  ({e['area']})" if e.get("area") else "")
    if e.get("who"):
        head += f"   searched by {e['who']}"
    body = []
    if e.get("loot") is None:
        body.append("Searched before you kept this journal.")
    else:
        got = ", ".join(f"{n} {ITEMS[i]['name']}" for i, n in e["loot"] if i in ITEMS)
        body.append("Got: " + (got or "nothing useful"))
    if e.get("learned"):
        body.append("Learned: " + ", ".join(ITEMS[r]["name"] for r in e["learned"] if r in ITEMS))
    return head, body


def wrap(text, width, measure):
    """Split text into lines no wider than width (measure(text) -> px). Breaks at spaces / commas."""
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        trial = w if not cur else cur + " " + w
        if not cur or measure(trial) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = "    " + w            # continuation lines are indented a little
    if cur:
        lines.append(cur)
    return lines


# =========================================================================== the game-side mixin
class Journal:
    """Mixed into the game window (main.LastLight). The entries live in the explore state (explore.py)."""

    JOURNAL_HEAD = 15      # font sizes
    JOURNAL_BODY = 12

    def journal_entries(self):
        import explore
        return explore.journal(self)

    def open_journal(self):
        self.paused = False
        self.ui_open = "journal"
        self.journal_scroll = 0
        self.mouse_down = False

    def toggle_journal(self):
        if self.ui_open == "journal":
            self.ui_open = None
        elif self.state == "playing" and self.me:
            self.open_journal()

    # --- layout
    def journal_layout(self):
        pw = min(820, W - 80)
        ph = min(580, H - 150)            # sits above the hotbar
        return W / 2 - pw / 2, H - ph - 50, pw, ph

    def pause_journal_button(self):
        """The JOURNAL button on the pause screen (l, r, b, t): right of the controls panel, under the title."""
        return W - 196, W - 34, H - 162, H - 130

    def _measure(self, size, bold=False):
        cache = self.__dict__.setdefault("_jr_measure", {})
        key = (size, bold)
        t = cache.get(key)
        if t is None:
            t = cache[key] = arcade.Text("", 0, 0, (0, 0, 0), size, bold=bold, font_name=FONT)
        widths = self.__dict__.setdefault("_jr_widths", {})

        def measure(s):
            k = (size, bold, s)
            if k not in widths:
                if len(widths) > 4000:
                    widths.clear()
                t.text = s
                widths[k] = t.content_width
            return widths[k]
        return measure

    def journal_rows(self, width):
        """Every line of the journal, wrapped to width: [(text, kind)] with kind 'head' / 'body' / 'gap'."""
        entries = self.journal_entries()
        key = (id(entries), len(entries), entries[0]["place"] if entries else "", width)
        cached = self.__dict__.get("_jr_rows")
        if cached and cached[0] == key:
            return cached[1]
        mh, mb = self._measure(self.JOURNAL_HEAD, True), self._measure(self.JOURNAL_BODY)
        rows = []
        for e in entries:
            head, body = entry_lines(e)
            rows += [(s, "head") for s in wrap(head, width, mh)]
            for b in body:
                rows += [(s, "body") for s in wrap(b, width, mb)]
            rows.append(("", "gap"))
        self._jr_rows = (key, rows)
        return rows

    def journal_visible(self):
        l, b, pw, ph = self.journal_layout()
        return max(1, int((ph - 110) // 20))

    def scroll_journal(self, steps):
        l, b, pw, ph = self.journal_layout()
        rows = self.journal_rows(pw - 60)
        top = max(0, len(rows) - self.journal_visible())
        self.journal_scroll = max(0, min(top, getattr(self, "journal_scroll", 0) + steps * 3))

    # --- drawing
    def draw_journal(self):
        l, b, pw, ph = self.journal_layout()
        arcade.draw_lrbt_rectangle_filled(0, W, 0, H, (0, 0, 0, 120))
        self.panel(l, l + pw, b, b + ph, 225)
        self.txt("jr_title", "SURVIVOR JOURNAL", W / 2, b + ph - 40, (255, 214, 140), 22, anchor_x="center",
                 bold=True)
        entries = self.journal_entries()
        n = sum(1 for e in entries if e.get("loot") is not None or e.get("day") is None)
        sub = (f"{n} place{'s' if n != 1 else ''} searched by the team - newest first" if entries else
               "Nothing yet. Search crates, camps, towers and graves out in the world - "
               "what you find is written here.")
        mb = self._measure(11)
        sub_lines = wrap(sub, pw - 60, mb)
        for i, s in enumerate(sub_lines[:2]):
            self.txt(f"jr_sub{i}", s, W / 2, b + ph - 62 - i * 15, (180, 190, 180), 11, anchor_x="center")
        for i in range(len(sub_lines), 2):
            self.txt(f"jr_sub{i}", "", W / 2, b + ph - 62, (180, 190, 180), 11)
        rows = self.journal_rows(pw - 60)
        vis = self.journal_visible()
        self.journal_scroll = max(0, min(getattr(self, "journal_scroll", 0), max(0, len(rows) - vis)))
        y0 = b + ph - 100
        for i in range(vis):
            k = self.journal_scroll + i
            text, kind = rows[k] if k < len(rows) else ("", "gap")
            if kind == "head":
                self.txt(f"jr_r{i}", text, l + 30, y0 - i * 20, (255, 226, 160), self.JOURNAL_HEAD - 2, bold=True)
            else:
                self.txt(f"jr_r{i}", text, l + 30, y0 - i * 20, (225, 225, 220), self.JOURNAL_BODY)
        if len(rows) > vis:              # scrollbar
            track_t, track_b = y0 + 14, b + 46
            frac = vis / len(rows)
            hh = max(24, (track_t - track_b) * frac)
            pos = self.journal_scroll / max(1, len(rows) - vis)
            top = track_t - (track_t - track_b - hh) * pos
            arcade.draw_lrbt_rectangle_filled(l + pw - 16, l + pw - 10, track_b, track_t, (255, 255, 255, 30))
            arcade.draw_lrbt_rectangle_filled(l + pw - 16, l + pw - 10, top - hh, top, (255, 214, 140, 160))
        close = ("B / Y: close     right stick: scroll" if self.use_pad else
                 "J / ESC: close     wheel / UP / DOWN: scroll")
        self.txt("jr_close", close, W / 2, b + 18, (170, 170, 170), 11, anchor_x="center")

    def draw_pause_journal_button(self, mx, my):
        l, r, b, t = self.pause_journal_button()
        hover = l < mx < r and b < my < t
        arcade.draw_lrbt_rectangle_filled(l, r, b, t, (80, 66, 40, 235) if hover else (44, 38, 30, 225))
        arcade.draw_lrbt_rectangle_outline(l, r, b, t, (255, 214, 140, 170), 1)
        label = "JOURNAL  (Y)" if self.use_pad else "JOURNAL  (J)"
        self.txt("jr_pbtn", label, (l + r) / 2, b + 10, (255, 226, 170), 13, anchor_x="center", bold=True)

    def click_pause(self, x, y):
        """A click on the pause screen. True if it was used."""
        l, r, b, t = self.pause_journal_button()
        if l < x < r and b < y < t:
            self.open_journal()
            return True
        return False
