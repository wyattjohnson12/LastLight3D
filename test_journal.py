"""
test_journal.py - the Survivor Journal (journal.py, written by explore.open_near).

    python3 test_journal.py

  1. Searching a place writes an entry: day, place, area, who, what they got and learned. Newest first.
  2. Saves keep the journal; a save from before the journal lists what was searched (without loot).
  3. Co-op: the journal travels with the explore state, so a client sees the same entries.
  4. Text fits: long loot lists wrap to the panel; the journal and the pause button draw without errors.
  5. Bad data from a file / the network is dropped, and the list never grows past MAX_ENTRIES.
"""
import json
import random

import arcade

import explore
import journal as JR
import main


class FakeConn:
    alive = True

    def __init__(self):
        self.sent = []

    def send(self, msg, droppable=False):
        self.sent.append(json.loads(json.dumps(msg)))

    def receive(self):
        return []


def search(g, me, pl):
    g.set_layer(me, pl.layer, (pl.box.position[0] + 40, pl.box.position[1]))
    me.alive, me.health = True, 100
    g.interact(me)
    assert pl.opened


def main_test():
    g = main.LastLight()
    random.seed(5)
    g.net = None
    g.start()
    g.difficulty = ("Hard", 90, 90, 10)          # after start(), which picks the title-screen difficulty
    g.state, g.intro = "playing", None
    me = g.me
    st = explore._st(g)
    assert explore.journal(g) == [], "a new world has an empty journal"

    # ---- 1. entries
    a = next(p for p in st.places if p.layer == "over" and p.notes)
    b = next(p for p in st.places if p.layer == "over" and p is not a and p.type.key != "tower")
    g.day = 2
    search(g, me, a)
    g.day = 4
    search(g, me, b)
    j = explore.journal(g)
    assert len(j) == 2 and j[0]["day"] == 4 and j[1]["day"] == 2, "newest first"
    e = j[1]
    assert e["place"] == JR.place_name(a.type.title) and e["who"] == me.name
    assert e["place"][:1].isupper() and not e["place"].lower().startswith(("a ", "an "))
    assert e["loot"] and all(n > 0 for _, n in e["loot"]), "the entry says what was got"
    assert e["learned"] == [r for r in a.notes if r in st.locked], "...and what was learned"
    assert e["area"], "...and where it is"
    head, body = JR.entry_lines(e)
    assert "Day 2" in head and e["place"] in head and body[0].startswith("Got: ")
    assert any(s.startswith("Learned: ") for s in body)
    g.interact(me)                               # searching an empty container again adds nothing
    assert len(explore.journal(g)) == 2
    print("1. searching writes an entry (day, place, area, who, loot, learned), newest first")

    # ---- 2. saves
    data = json.loads(json.dumps(g.save_data()))
    want = json.loads(json.dumps(explore.journal(g)))
    g.players.clear()
    g.start(save=data)
    assert explore.journal(g) == want, "the journal survives save / load"
    old = json.loads(json.dumps(data))
    old["biomes"]["explore"].pop("journal")
    g.players.clear()
    g.start(save=old)
    oj = explore.journal(g)
    assert len(oj) == 2 and all(e["loot"] is None and e["day"] is None for e in oj), "old save: searched, no loot"
    assert "before" in JR.entry_lines(oj[0])[1][0].lower()
    print("2. saves keep the journal; older saves list what was searched")

    # ---- 3. co-op
    g.players.clear()
    g.start(save=data)
    g.net = "host"
    friend = g.add_player("Friend", conn=FakeConn())
    explore.update(g, 1.0)
    evs = [ev for ev in friend.events if ev[:3] == ["bio", "explore", "st"]]
    assert evs, "a joining player is sent the state"
    ev = json.loads(json.dumps(evs[-1]))
    g.net = None
    g.players.clear()
    g.setup(g.seed, g.worldgen)
    assert explore.journal(g) == []
    g.apply_event(ev)
    assert explore.journal(g) == want, "a client sees the host's journal"
    old_ev = ev[:6]                              # a host from before the journal: the client keeps going
    g.apply_event(old_ev)
    assert explore.journal(g) == want
    print("3. co-op: clients get the same journal")

    # ---- 4. text fits
    g.me = g.add_player("Viewer")
    g.state = "playing"
    long = JR.make_entry(9, "Ruined Watchtower", "Stone Highlands", "Viewer",
                         [(i, 3) for i in list(main.ITEMS)[:14]], [])
    JR.add(explore._st(g).journal, long)
    l, b_, pw, ph = g.journal_layout()
    width = pw - 60
    rows = g.journal_rows(width)
    mb = g._measure(g.JOURNAL_BODY)
    mh = g._measure(g.JOURNAL_HEAD, True)
    assert all((mh if k == "head" else mb)(t) <= width + 1 for t, k in rows), "every line fits the panel"
    assert sum(1 for t, k in rows if k == "body") > 3, "a long loot list wraps"
    g.open_journal()
    assert g.ui_open == "journal"
    g.on_draw()
    for _ in range(50):
        g.scroll_journal(1)
    g.on_draw()
    g.on_key_press(arcade.key.J, 0)
    assert g.ui_open is None, "J closes it"
    g.on_key_press(arcade.key.J, 0)
    assert g.ui_open == "journal", "J opens it"
    g.on_key_press(arcade.key.ESCAPE, 0)
    assert g.ui_open is None, "ESC closes it"
    g.paused = True
    g.on_draw()                                  # the pause screen with its JOURNAL button
    l, r, bb, t = g.pause_journal_button()
    g.click((l + r) / 2, (bb + t) / 2, arcade.MOUSE_BUTTON_LEFT)
    assert g.ui_open == "journal" and not g.paused, "the pause screen's button opens it"
    g.ui_open = None
    print("4. long lines wrap to fit; J / ESC / the pause button open and close it")

    # ---- 5. bad data, size cap
    assert JR.clean([None, {"x": 1}, {"place": "Camp", "day": "x"}, {"place": "Camp", "loot": [["nope", 2]]}]) == \
        [{"day": None, "place": "Camp", "area": "", "who": "", "loot": [], "learned": []}]
    big = []
    for i in range(JR.MAX_ENTRIES + 20):
        JR.add(big, JR.make_entry(i, "Camp", "", "", [], []))
    assert len(big) == JR.MAX_ENTRIES and big[0]["day"] == JR.MAX_ENTRIES + 19
    print("5. bad entries are dropped; the journal keeps the newest", JR.MAX_ENTRIES)
    print("ALL JOURNAL TESTS PASSED")


if __name__ == "__main__":
    main_test()
