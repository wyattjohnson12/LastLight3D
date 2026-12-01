"""
test_coopversion.py - co-op only lets players with the same version (major.minor) play together.

A real host on this computer, and three joiners:
  1. the same version     -> gets the world
  2. a different version  -> gets told the host's version, and is hung up on
  3. an old game (sends no version at all) -> hung up on (it can't read the note, so it sees "lost connection")
Plus: the game list shows each game's version.

    python3 test_coopversion.py
"""
import socket
import time

import arcade

import main
import net
from test_petpath import fresh


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def join(port, hello):
    j = net.Joiner("127.0.0.1", port)
    for _ in range(100):
        if j.done:
            break
        time.sleep(0.05)
    assert j.done and not j.error, j.error
    j.conn.send(hello)
    return j.conn


def pump(g, conn, seconds):
    """Run the host for a while and collect what the joiner received."""
    got = []
    end = time.time() + seconds
    while time.time() < end:
        g.flame_t += 0.05
        g.host_network()
        got += conn.receive()
        time.sleep(0.05)
    return got


def main_test():
    g = fresh(main.LastLight())
    port = free_port()
    g.server = net.Server("Tester", port=port)
    g.net = "host"
    before = len(g.players)

    # 1. same version: in
    c1 = join(port, {"t": "hello", "name": "Same", "v": net.VERSION})
    got = pump(g, c1, 1.0)
    assert any(m.get("t") == "world" for m in got), got
    assert len(g.players) == before + 1
    print(f"1. same version ({net.VERSION}) joins")

    # 2. a different version: told why, then hung up on
    major, minor = net.VERSION.split(".")[:2]
    other = f"{major}.{int(minor) + 1}.0"
    c2 = join(port, {"t": "hello", "name": "Newer", "v": other})
    got = pump(g, c2, 3.0)
    note = next((m for m in got if m.get("t") == "version"), None)
    assert note and note["host"] == net.VERSION, got
    assert not any(m.get("t") == "world" for m in got)
    assert len(g.players) == before + 1, "the wrong version didn't get a player"
    assert not c2.alive or not g.rejected_conn, "hung up after the note"
    print(f"2. version {other} is told the host has {note['host']} and is turned away")

    # 3. an old game with no version in its hello: hung up on, no player
    c3 = join(port, {"t": "hello", "name": "Old"})
    got = pump(g, c3, 3.0)
    assert not any(m.get("t") == "world" for m in got)
    assert len(g.players) == before + 1
    print("3. an old game (no version) is turned away")

    # 4. the joiner's side: the note becomes a clear message (and leaves the game)
    assert net.same_version("2.3.0", "2.3.5") and not net.same_version("2.3.0", "2.4.0")
    assert not net.same_version(None, net.VERSION)
    print("4. 2.3.x plays with 2.3.x; 2.3 doesn't play with 2.4")

    # 5. the game list shows versions (the Finder keeps the announced one)
    f = net.Finder()
    for _ in range(40):
        if any(len(v) > 3 and v[3] == net.VERSION for _, v in f.list()):
            break
        time.sleep(0.1)
    found = [v for _, v in f.list()]
    f.close()
    if found:
        assert any(v[3] == net.VERSION for v in found), found
        g.finder = type("F", (), {"list": lambda self: [(("127.0.0.1", port), ("Tester", 1, time.time(), "9.9.9"))]})()
        g.menu = "join"
        rows = g.menu_items()
        assert any("v9.9.9 - needs same version" in r for r in rows), rows
        print("5. Join list shows each game's version and marks ones you can't join")
    else:
        print("5. (skipped: this network doesn't pass broadcasts to itself)")

    g.server.close()
    print("ALL CO-OP VERSION TESTS PASSED")
    arcade.close_window()


if __name__ == "__main__":
    main_test()
