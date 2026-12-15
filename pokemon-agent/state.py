"""Read the game state from RAM.

All addresses come from pokered.sym (the symbols file built from the
pret/pokered disassembly, `symbols` branch). The name next to each address
is the symbol name, so you can look it up yourself.

Debug command (play with the keyboard and watch the state print):
    python state.py                  # start from states/start.state
    python state.py --resume         # start from states/autosave.state
Keys in the window: arrows, A = A button, S = B button, Enter = Start, Backspace = Select.
"""

from game_data import BADGE_NAMES, CHARS, MAP_NAMES, SPECIES_NAMES

# --- addresses (from pokered.sym) --------------------------------------------
W_TILE_MAP = 0xC3A0         # wTileMap: the 20x18 tiles currently on screen
W_CURRENT_MENU_ITEM = 0xCC26  # wCurrentMenuItem
W_MAX_MENU_ITEM = 0xCC28    # wMaxMenuItem
W_IS_IN_BATTLE = 0xD057     # wIsInBattle: 0 none, 1 wild, 2 trainer, 0xFF lost
W_PARTY_COUNT = 0xD163      # wPartyCount
W_PARTY_SPECIES = 0xD164    # wPartySpecies
W_PARTY_MON1 = 0xD16B       # wPartyMon1 (start of the first party_struct)
PARTY_STRUCT_SIZE = 0x2C    # wPartyMon2 (0xD197) - wPartyMon1 (0xD16B)
OFF_HP = 0x01               # wPartyMon1HP    0xD16C, 2 bytes, big-endian
OFF_STATUS = 0x04           # wPartyMon1Status 0xD16F
OFF_LEVEL = 0x21            # wPartyMon1Level 0xD18C
OFF_MAX_HP = 0x22           # wPartyMon1MaxHP 0xD18D, 2 bytes, big-endian
W_OBTAINED_BADGES = 0xD356  # wObtainedBadges: bit 0 Boulder ... bit 7 Earth
W_CUR_MAP = 0xD35E          # wCurMap
W_Y_COORD = 0xD361          # wYCoord
W_X_COORD = 0xD362          # wXCoord
W_SPRITE_PLAYER_FACING = 0xC109  # wSpritePlayerStateData1FacingDirection

FACING = {0x00: "down", 0x04: "up", 0x08: "left", 0x0C: "right"}

SCREEN_W, SCREEN_H = 20, 18  # in tiles
TEXT_TERMINATOR = 0x50
CURSOR = 0xED          # ▶ menu cursor
MORE_TEXT_ARROW = 0xEE  # ▼ "press A to continue"
TEXTBOX_CORNER = 0x79   # ┌
TEXTBOX_BOTTOM = 0x7D   # └


def read_state(pyboy):
    """Return the game state as a plain dict."""
    mem = pyboy.memory
    screen = _screen_tiles(mem)

    party = []
    count = min(mem[W_PARTY_COUNT], 6)  # clamp: RAM is garbage before a game starts
    for i in range(count):
        base = W_PARTY_MON1 + i * PARTY_STRUCT_SIZE
        species = mem[W_PARTY_SPECIES + i]
        party.append({
            "species": SPECIES_NAMES.get(species, f"#{species}"),
            "level": mem[base + OFF_LEVEL],
            "hp": _word(mem, base + OFF_HP),
            "max_hp": _word(mem, base + OFF_MAX_HP),
            "status": mem[base + OFF_STATUS],  # 0 = healthy
        })

    badge_bits = mem[W_OBTAINED_BADGES]
    map_id = mem[W_CUR_MAP]
    battle = mem[W_IS_IN_BATTLE]
    return {
        "map_id": map_id,
        "map_name": MAP_NAMES.get(map_id, f"Unknown {map_id:#04x}"),
        "x": mem[W_X_COORD],
        "y": mem[W_Y_COORD],
        "facing": FACING.get(mem[W_SPRITE_PLAYER_FACING], "?"),
        "battle": {0: "none", 1: "wild", 2: "trainer", 0xFF: "lost"}.get(battle, str(battle)),
        "party": party,
        "badges": [name for bit, name in enumerate(BADGE_NAMES) if badge_bits & (1 << bit)],
        **_text_and_menu(mem, screen),
    }


def _text_and_menu(mem, screen):
    """Work out dialogue and menus from the tiles on screen. Text uses font
    tiles (0x79 and up); map graphics use lower tile IDs."""
    flat = [t for row in screen for t in row]
    textbox = screen[12][0] == TEXTBOX_CORNER and screen[17][0] == TEXTBOX_BOTTOM
    menu_open = CURSOR in flat
    return {
        "textbox": textbox,                     # dialogue box at the bottom
        "waiting_for_a": MORE_TEXT_ARROW in flat,  # ▼ shown: press A to continue
        "menu_open": menu_open,                 # a ▶ cursor is on screen
        "menu_item": mem[W_CURRENT_MENU_ITEM] if menu_open else None,
        "menu_max": mem[W_MAX_MENU_ITEM] if menu_open else None,
        "screen_text": screen_text(screen),
    }


def screen_text(screen):
    """All readable text on screen, one line per tile row, blank rows dropped.
    Text-box borders are left out to keep it short."""
    lines = []
    for row in screen:
        line = "".join(CHARS.get(t, " ") if t >= 0x79 else " " for t in row)
        line = line.translate(str.maketrans("┌─┐│└┘", "      ")).rstrip()
        if line.strip():
            lines.append(line)
    return "\n".join(lines)


def _screen_tiles(mem):
    return [[mem[W_TILE_MAP + y * SCREEN_W + x] for x in range(SCREEN_W)] for y in range(SCREEN_H)]


def _word(mem, addr):
    return (mem[addr] << 8) | mem[addr + 1]


def format_state(s):
    """Human-readable, compact summary (also used in the prompt)."""
    lines = [f"Location: {s['map_name']} (map {s['map_id']}), x={s['x']} y={s['y']}, facing {s['facing']}"]
    if s["battle"] != "none":
        lines.append(f"In battle: {s['battle']}")
    if s["party"]:
        team = ", ".join(f"{m['species']} Lv{m['level']} {m['hp']}/{m['max_hp']}HP"
                         + ("" if m["status"] == 0 else " (status)") for m in s["party"])
        lines.append(f"Party: {team}")
    else:
        lines.append("Party: none")
    lines.append(f"Badges: {', '.join(s['badges']) or 'none'}")
    if s["menu_open"]:
        lines.append(f"Menu open, cursor on item {s['menu_item']} (0 = top)")
    if s["textbox"]:
        lines.append("Dialogue box open" + (", press A to continue" if s["waiting_for_a"] else ""))
    if s["screen_text"]:
        lines.append("Text on screen:\n" + s["screen_text"])
    return "\n".join(lines)


if __name__ == "__main__":
    # Debug: play by hand, print the state every time it changes.
    import argparse
    import os

    from emulator import Emulator

    here = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(description="Print the game state while you play.")
    p.add_argument("--rom", default=os.path.join(here, "PokemonRed.gb"))
    p.add_argument("--resume", action="store_true", help="load states/autosave.state")
    p.add_argument("--state", help="load this save state file")
    args = p.parse_args()

    path = args.state or os.path.join(here, "states", "autosave.state" if args.resume else "start.state")
    emu = Emulator(args.rom, headless=False, speed=1)
    if os.path.exists(path):
        emu.load_state(path)
        print(f"Loaded {path}")
    print("Play in the game window. The state prints whenever it changes. Close the window to quit.\n")
    last = None
    while emu.tick(10):
        text = format_state(read_state(emu.pyboy))
        if text != last:
            print(text + "\n" + "-" * 40)
            last = text
    emu.close()
