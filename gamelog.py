"""
gamelog.py - a local activity log for each world. Mixed into the game window.

What happened in a game, one JSON object per line, in a file next to its save:
    saves/game-20261130-101500.json      <- the save
    saves/game-20261130-101500.log.jsonl <- its log
It never leaves this computer (nothing is sent anywhere, and saves/ isn't in git). It's there so you -
or Claude - can read how a run went and tune progression: `python3 tools/summarize_log.py` prints a
short day-by-day summary of the newest log.

Only the person running the world (solo player or co-op host) writes it. Lines are kept in memory and
written every 30 seconds, whenever the game saves, and when the window closes - never every frame.
Before a brand-new game's first save there's no file name yet, so lines wait in memory until then.

Every line: {"d": day, "t": time of day 0-1, "ev": event, ...}. Events:
    kill      who, what, weapon            (zombies and animals)
    boss      who?, what, how: woke / back / killed
    down      who, cause, near?            (a survivor went down)
    craft     who, item, n
    built     who, item     |  destroyed  item
    tamed     who, what
    search    who, place, loot {item: n}, learned [recipes]
    biome     who, biome                   (walked into a new one)
    day       difficulty, survivors {name: stats, inventory, gear}   (each morning, and at the first save)
"""
import json
import os
import time

from world import dist

FLUSH_EVERY = 30.0       # seconds between writes
BIOME_EVERY = 2.0        # seconds between "which biome am I in?" checks
MAX_PENDING = 20000      # never keep more than this many unwritten lines


def log_path(save_path):
    return os.path.splitext(save_path)[0] + ".log.jsonl" if save_path else None


class GameLog:
    _glog = None            # unwritten lines
    _glog_t = 0.0           # last write (time.time())
    _glog_biome_t = 0.0
    _glog_biomes = None     # {survivor name: last biome}
    _glog_snap = False      # wrote this game's first snapshot yet?

    # ------------------------------------------------------------------ writing
    def glog(self, ev, **kw):
        """Note one thing that happened. Host / solo only; cheap (just a dict in a list)."""
        if self.net == "client" or self.state not in ("playing", "intro"):
            return
        if self._glog is None:
            self._glog = []
        if len(self._glog) >= MAX_PENDING:
            return
        line = {"d": int(getattr(self, "day", 0)), "t": round(self.phase, 3), "ev": ev}
        line.update(kw)
        self._glog.append(line)

    def glog_flush(self):
        path = log_path(getattr(self, "save_path", None))
        if not self._glog or not path:
            return
        try:
            with open(path, "a") as f:
                f.write("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in self._glog))
            self._glog = []
        except OSError:
            pass                 # a log isn't worth an error message; try again next time
        self._glog_t = time.time()

    def glog_reset(self):
        """A new game (or a different save) starts: forget the last one's state."""
        self.glog_flush()
        self._glog = []
        self._glog_biomes = {}
        self._glog_snap = False
        self._glog_t = time.time()

    def glog_tick(self, dt):
        """Called once a frame from on_update; does nothing most frames."""
        if self.net == "client":
            return
        self._glog_biome_t -= dt
        if self._glog_biome_t <= 0:
            self._glog_biome_t = BIOME_EVERY
            seen = self._glog_biomes if self._glog_biomes is not None else {}
            self._glog_biomes = seen
            for p in self.players.values():
                if not p.alive:
                    continue
                try:
                    b = self.biome_at(p.pos, p.layer)
                except Exception:          # noqa: BLE001 - a log must never break the game
                    continue
                if b and seen.get(p.name) != b:
                    if p.name in seen:     # the first look is just where they are, not "entered"
                        self.glog("biome", who=p.name, biome=b)
                    seen[p.name] = b
        if time.time() - self._glog_t > FLUSH_EVERY:
            self.glog_flush()

    # ------------------------------------------------------------------ helpers for the hooks
    def glog_snapshot(self):
        surv = {}
        for p in self.players.values():
            surv[p.name] = {
                "alive": p.alive,
                "stats": {k: int(getattr(p, k)) for k in ("health", "hunger", "thirst", "energy", "warmth")},
                "inv": {k: v for k, v in p.inv.items() if v},
                "gear": {s: i for s, i in p.equip.items() if i},
                "hotbar": [i for i in p.hotbar if i],
                "run": dict(getattr(p, "stats", None) or {}),
                "pets": sum(1 for a in self.over.animals if a.owner == p.id),
            }
        diff = list(getattr(self, "difficulty", ()) or ())
        self.glog("day", difficulty=diff, survivors=surv,
                  structures=len(self.structs), bosses_beaten=int(getattr(self, "boss_num", 0) or 0))
        self._glog_snap = True

    def glog_down(self, p):
        """Best guess at what took a survivor down (hurt_player doesn't know who hit)."""
        cause = None
        for k, why in (("hunger", "starving"), ("thirst", "thirst"), ("warmth", "cold")):
            if getattr(p, k, 1) <= 0:
                cause = why
        near = None
        L = self.layers[p.layer]
        best = 320.0
        for group, name in ((L.bosses, lambda b: b.info.get("name", b.kind)), (L.zombies, lambda z: z.kind),
                            (getattr(L, "animals", []), lambda a: a.kind)):
            for e in group:
                if group is not L.bosses and group is not L.zombies and getattr(e, "aggro", None) != p.id:
                    continue
                d = dist(e.position, p.pos)
                if d < best:
                    best, near = d, name(e)
        self.glog("down", who=p.name, cause=near or cause or "unknown", near=near, hunger=int(p.hunger),
                  thirst=int(p.thirst), warmth=int(p.warmth), biome=self.biome_at(p.pos, p.layer))

    def glog_weapon(self, p):
        if p is None:
            return None
        w = p.weapon()
        return w[0] if w and w[0] else "hands"

    # ------------------------------------------------------------------ hooks on other mixins
    def on_new_day(self):
        super().on_new_day()
        self.glog_snapshot()

    def on_built(self, p, item):
        super().on_built(p, item)
        self.glog("built", who=p.name if p else None, item=item)

    def on_boss_killed(self, b, by=None):
        super().on_boss_killed(b, by)
        self.glog("boss", how="killed", what=b.kind, who=by.name if by else None)

    def save_game(self, manual=False):
        ok = super().save_game(manual)
        if ok:
            if not self._glog_snap:
                self.glog_snapshot()
            self.glog_flush()
        return ok

    def on_close(self):
        self.glog_flush()
        super().on_close()
