"""Pokémon Red agent, step 1: the basic loop.

    screenshot -> prompt -> model returns JSON -> press buttons -> did the screen change? -> repeat

Run `python agent.py --help` for options.
"""

import argparse
import os
import signal
import time

from emulator import BUTTONS, Emulator
from llm import DEFAULT_MODEL, ModelError, ask_model
from state import format_state, read_state

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(HERE, "states")
START_STATE = os.path.join(STATE_DIR, "start.state")
AUTOSAVE_STATE = os.path.join(STATE_DIR, "autosave.state")
PAUSE_FILE = os.path.join(HERE, "PAUSE")

MAX_BUTTONS_PER_STEP = 5
MAX_MODEL_ERRORS = 3  # stop after this many failed model calls in a row

# The JSON the model must return. "reason" comes first so the model says what
# it sees before it picks buttons.
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "buttons": {
            "type": "array",
            "items": {"type": "string", "enum": BUTTONS},
            "minItems": 1,
            "maxItems": MAX_BUTTONS_PER_STEP,
        },
    },
    "required": ["reason", "buttons"],
}

PROMPT = """You are playing Pokemon Red on a Game Boy. The image is the current screen.
Goal: progress through the game.
Game state (read from memory, always correct):
{state}
Buttons: a (confirm, advance text), b (cancel), start (menu), select, up, down, left, right.
Last step you pressed: {last_buttons}. The screen {changed}.
Reply in JSON: "reason" (one short sentence about what you see and want), "buttons" (1-{max} presses, in order)."""


# --- safe stop ---------------------------------------------------------------
# First Ctrl+C: finish the current step, autosave, exit cleanly.
# Second Ctrl+C: exit right away.
stop_requested = False


def on_ctrl_c(signum, frame):
    global stop_requested
    if stop_requested:
        raise KeyboardInterrupt
    stop_requested = True
    print("\n[stop] Finishing this step, then saving and exiting (Ctrl+C again to force).")


def wait_while_paused():
    if not os.path.exists(PAUSE_FILE):
        return
    print("[pause] PAUSE file found. Delete it to continue.")
    while os.path.exists(PAUSE_FILE) and not stop_requested:
        time.sleep(0.5)
    if not stop_requested:
        print("[pause] Resuming.")


# --- save states -------------------------------------------------------------
def load_starting_point(emu, args):
    """Decide where the run starts.
    - --resume: continue from the last autosave.
    - otherwise: load states/start.state. If it doesn't exist yet (first run),
      create it from the freshly booted game, so later runs reload instantly.
    The start state is never overwritten; delete the file to recreate it."""
    if args.resume:
        if not os.path.exists(AUTOSAVE_STATE):
            raise SystemExit(f"--resume given but {AUTOSAVE_STATE} does not exist yet.")
        emu.load_state(AUTOSAVE_STATE)
        print(f"[state] Resumed from {AUTOSAVE_STATE}")
    elif os.path.exists(START_STATE):
        emu.load_state(START_STATE)
        print(f"[state] Loaded {START_STATE}")
    else:
        # Run one frame so the emulator is fully initialised before saving.
        emu.tick(1)
        emu.save_state(START_STATE)
        print(f"[state] First run: created {START_STATE}")


# --- main loop ---------------------------------------------------------------
def run(args):
    speed = args.speed if args.speed is not None else (0 if args.headless else 1)
    emu = Emulator(args.rom, headless=args.headless, speed=speed)
    signal.signal(signal.SIGINT, on_ctrl_c)

    loaded = False
    try:
        load_starting_point(emu, args)
        loaded = True
        last_buttons, changed = [], True
        model_errors = 0
        step = 0

        while not stop_requested and (args.steps == 0 or step < args.steps):
            wait_while_paused()
            if stop_requested:
                break
            step += 1

            before = emu.screen_bytes()
            state = read_state(emu.pyboy)
            prompt = PROMPT.format(
                state=format_state(state),
                last_buttons=", ".join(last_buttons) or "nothing yet",
                changed="changed" if changed else "did NOT change (try something else)",
                max=MAX_BUTTONS_PER_STEP,
            )

            t0 = time.time()
            try:
                reply = ask_model(prompt, REPLY_SCHEMA, image=emu.screenshot(), model=args.model)
                model_errors = 0
            except ModelError as e:
                model_errors += 1
                print(f"[step {step}] model error ({model_errors}/{MAX_MODEL_ERRORS}): {e}")
                if model_errors >= MAX_MODEL_ERRORS:
                    print("[stop] Too many model errors in a row.")
                    break
                continue
            seconds = time.time() - t0

            # Never trust the reply blindly: keep only known buttons, cap the count.
            buttons = [b for b in reply.get("buttons", []) if b in BUTTONS][:MAX_BUTTONS_PER_STEP]
            if not buttons:
                print(f"[step {step}] model gave no valid buttons: {reply}")
                continue

            window_open = True
            for b in buttons:
                window_open = emu.press(b)
                if not window_open:
                    break

            # "Changed" = the screen or the game state moved on.
            changed = emu.screen_bytes() != before or read_state(emu.pyboy) != state
            last_buttons = buttons
            print(f"[step {step}] {seconds:.1f}s | {reply.get('reason', '')!r} -> "
                  f"{' '.join(buttons)} | screen {'changed' if changed else 'UNCHANGED'}")

            if not window_open:
                print("[stop] Emulator window closed.")
                break
            if step % args.autosave_every == 0:
                emu.save_state(AUTOSAVE_STATE)
                print(f"[state] Autosaved to {AUTOSAVE_STATE}")
    finally:
        if loaded:  # never overwrite the autosave if we failed before starting
            emu.save_state(AUTOSAVE_STATE)
            print(f"[state] Saved {AUTOSAVE_STATE}")
        emu.close()


def main():
    p = argparse.ArgumentParser(description="LLM agent that plays Pokémon Red.")
    p.add_argument("--rom", default=os.path.join(HERE, "PokemonRed.gb"), help="path to the ROM")
    p.add_argument("--model", default=DEFAULT_MODEL, help="model name (default: %(default)s)")
    p.add_argument("--headless", action="store_true", help="run without a window")
    p.add_argument("--speed", type=int, default=None,
                   help="emulation speed: 0 = unlimited, 1 = real time (default: 1, or 0 when headless)")
    p.add_argument("--steps", type=int, default=0, help="stop after N steps (0 = run until stopped)")
    p.add_argument("--resume", action="store_true", help="continue from states/autosave.state")
    p.add_argument("--autosave-every", type=int, default=20, help="autosave every N steps")
    run(p.parse_args())


if __name__ == "__main__":
    main()
