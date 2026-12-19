# Pokémon Red LLM agent

A local model (through Ollama) plays Pokémon Red in the PyBoy emulator.
Each step: screenshot → prompt → model returns JSON → buttons pressed → check whether the screen changed.

## Files
- `agent.py` – main loop, save states, pause/stop.
- `emulator.py` – PyBoy wrapper (buttons, screenshots, save states).
- `llm.py` – the only file that talks to Ollama. Swap models/providers here.
- `state.py` – reads position, map, battle, party, badges and on-screen text from RAM.
- `game_data.py` – map/Pokémon/character tables from the pret/pokered disassembly.
- `WORKING.md` – how the whole project works (design paper).
- `check_setup.py` – checks that everything is installed and working.

## How it runs on your PC
Two programs run side by side:
- **Ollama** (a background app) holds the model in GPU memory and answers on `http://localhost:11434`.
- **`python agent.py`** runs the emulator on the CPU and sends each screenshot to Ollama over that local address.

Nothing leaves your machine.

## Setup (once)
1. **NVIDIA driver.** `nvidia-smi` should list the RTX 3060.
2. **Python 3.10 or newer.** On Windows, install it from python.org and tick "Add python.exe to PATH".
3. **Ollama.** Windows: run the installer from ollama.com (it starts in the tray).
   Linux: `curl -fsSL https://ollama.com/install.sh | sh` (it runs as a service).
   Then download the model: `ollama pull qwen3.5:9b`
4. **Get this folder, make a virtual environment and install the packages:**
   ```
   git clone https://github.com/boroleparth/boroleparth.git
   cd boroleparth/pokemon-agent
   python -m venv .venv
   .venv\Scripts\activate        (Windows)
   source .venv/bin/activate     (Linux)
   pip install -r requirements.txt
   ```
   Activate the venv again in every new terminal before running anything.
5. **Copy your own `PokemonRed.gb`** into `pokemon-agent/`. Git ignores it, so it is never uploaded.
6. **Check everything:** `python check_setup.py`. Every line should say OK.
   It checks Python, packages, the ROM, the emulator, the GPU, Ollama, the model,
   image support, JSON replies, and whether the model fits fully in GPU memory.
   If the last check fails, use the smaller model: `ollama pull qwen3.5:4b`, then add `--model qwen3.5:4b`.

## Windows shortcut (no typing)
Double-click these in the `pokemon-agent` folder:
- `setup.bat` – creates the virtual environment, installs the packages and runs `check_setup.py` (run once, or again any time).
- `check_state.bat` – opens the game so you can play by hand and watch the state printout.
- `run_agent.bat` – runs the agent until you press Ctrl+C.

## Run
```
python check_setup.py         # check the whole setup
python llm.py                 # check only the model
python agent.py               # play, with a window, real-time speed
python agent.py --headless    # no window, max speed
python agent.py --steps 10    # stop after 10 steps
python agent.py --resume      # continue from the last autosave
python agent.py --model qwen3.5:4b
```
Options: `--speed N` (0 = unlimited, 1 = real time), `--autosave-every N`, `--rom PATH`.

## Check the state reader
```
python state.py            # from states/start.state
python state.py --resume   # from states/autosave.state
```
You play in the window (arrows, A = A, S = B, Enter = Start, Backspace = Select).
The terminal prints the state each time it changes. Compare it with the screen.

## Pause and stop
- **Pause:** create an empty file named `PAUSE` in this folder (Windows: `type nul > PAUSE`, Linux: `touch PAUSE`). Delete it to continue.
- **Stop:** press Ctrl+C once. The agent finishes the current step, saves and exits.
  Press it twice to quit immediately. Closing the emulator window also stops it.

## Save states (`states/`)
- `start.state` – made on the first run, right after power-on. Every normal run starts from it.
  It is never overwritten; delete it to make a new one.
- `autosave.state` – written every 20 steps and on exit. Use `--resume` to continue from it.
