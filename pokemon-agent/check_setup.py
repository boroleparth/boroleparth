"""Check that everything the agent needs is installed and working.
Run:  python check_setup.py            (or add --model NAME)
Every line should start with OK. Fix the first FAIL and run it again."""

import argparse
import os
import platform
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def check_python():
    v = sys.version_info
    return [(v >= (3, 10), f"Python {platform.python_version()} ({sys.executable})"
             + ("" if v >= (3, 10) else " - need 3.10 or newer"))]


def check_packages():
    results = []
    for name in ["pyboy", "PIL", "numpy"]:
        try:
            module = __import__(name)
            results.append((True, f"package {name} {getattr(module, '__version__', '')}".rstrip()))
        except ImportError:
            results.append((False, f"package {name} missing. Run: pip install -r requirements.txt"))
    return results


def check_rom(rom):
    if not os.path.isfile(rom):
        return [(False, f"ROM not found at {rom}. Copy your PokemonRed.gb there.")]
    from emulator import check_rom as header_check
    try:
        header_check(rom)
    except ValueError as e:
        return [(False, str(e))]
    return [(True, f"ROM found and header says POKEMON RED ({rom})")]


def check_emulator(rom):
    from emulator import Emulator
    try:
        emu = Emulator(rom, headless=True, speed=0)
        emu.tick(600)  # 10 seconds of game time
        emu.screenshot()
        emu.close()
        return [(True, "Emulator boots the ROM (headless)")]
    except Exception as e:
        return [(False, f"Emulator failed: {e}")]


def check_gpu():
    if not shutil.which("nvidia-smi"):
        return [(False, "nvidia-smi not found: NVIDIA driver missing or not on PATH (Ollama would run on CPU)")]
    out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip()
    return [(bool(out), f"GPU: {out}  (name, total, in use)")]


def main():
    from llm import DEFAULT_MODEL, check_model

    p = argparse.ArgumentParser()
    p.add_argument("--rom", default=os.path.join(HERE, "PokemonRed.gb"))
    p.add_argument("--model", default=DEFAULT_MODEL)
    args = p.parse_args()

    print(f"System: {platform.system()} {platform.release()}\n")
    sections = [("Python", check_python), ("Packages", check_packages)]
    failed = False
    for title, fn in sections:
        failed |= report(title, fn())
    if failed:
        return 1  # the rest needs the packages
    failed |= report("ROM", rom := check_rom(args.rom))
    if all(ok for ok, _ in rom):
        failed |= report("Emulator", check_emulator(args.rom))
    failed |= report("GPU", check_gpu())
    print("\nModel (the first call can take a minute while it loads)")
    failed |= report(None, check_model(args.model))
    print("\nAll good. Run: python agent.py --steps 10" if not failed else "\nFix the FAIL lines above, then run this again.")
    return 1 if failed else 0


def report(title, results):
    if title:
        print(title)
    for ok, msg in results:
        print(("  OK   " if ok else "  FAIL ") + msg)
    return not all(ok for ok, _ in results)


if __name__ == "__main__":
    sys.exit(main())
