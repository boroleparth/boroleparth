"""Thin wrapper around PyBoy: start the game, press buttons, take screenshots,
save and load states. Nothing here knows about the LLM."""

import os
import tempfile

from pyboy import PyBoy

BUTTONS = ["a", "b", "start", "select", "up", "down", "left", "right"]

# How long a button is held, and how long we wait afterwards, in frames
# (the Game Boy runs at ~60 frames per second).
HOLD_FRAMES = 8
SETTLE_FRAMES = 24


class Emulator:
    def __init__(self, rom_path, headless=False, speed=1):
        if not os.path.isfile(rom_path):
            raise FileNotFoundError(f"ROM not found: {rom_path}")
        check_rom(rom_path)
        # window="null" runs with no window at all (headless).
        self.pyboy = PyBoy(rom_path, window="null" if headless else "SDL2")
        # 0 = as fast as possible, 1 = real time, 2 = double speed, ...
        self.pyboy.set_emulation_speed(speed)

    def tick(self, frames=1):
        # Returns False when the user closes the emulator window.
        return self.pyboy.tick(frames, True)

    def press(self, button):
        """Press and release one button, then let the game react."""
        if button not in BUTTONS:
            raise ValueError(f"Unknown button: {button}")
        self.pyboy.button(button, HOLD_FRAMES)
        return self.tick(HOLD_FRAMES + SETTLE_FRAMES)

    def screenshot(self):
        """Current screen as a PIL image (160x144)."""
        return self.pyboy.screen.image.copy()

    def screen_bytes(self):
        """Raw screen pixels, used to check whether anything changed."""
        return self.pyboy.screen.ndarray.tobytes()

    def save_state(self, path):
        """Write a save state atomically: a crash mid-write can't leave a
        half-written file in place of a good one."""
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                self.pyboy.save_state(f)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise

    def load_state(self, path):
        with open(path, "rb") as f:
            self.pyboy.load_state(f)

    def close(self):
        # save=False: don't write a battery-save (.ram) file next to the ROM.
        # Our save states are the only thing we persist.
        self.pyboy.stop(save=False)


def check_rom(rom_path):
    """Fail early if the file isn't Pokémon Red (title is stored in the
    cartridge header at 0x134)."""
    with open(rom_path, "rb") as f:
        f.seek(0x134)
        title = f.read(16).split(b"\x00")[0].decode("ascii", errors="replace")
    if not title.startswith("POKEMON RED"):
        raise ValueError(f"ROM header title is {title!r}, expected 'POKEMON RED'")
