# Pokémon Red LLM agent

A local model (through Ollama) plays Pokémon Red in the PyBoy emulator.
Each step: screenshot → prompt → model returns JSON → buttons pressed → check whether the screen changed.

## Files
- `agent.py` – main loop, save states, pause/stop.
- `emulator.py` – PyBoy wrapper (buttons, screenshots, save states).
- `llm.py` – the only file that talks to Ollama. Swap models/providers here.

## Setup
1. Python 3.10+, then `pip install -r requirements.txt`
2. Install Ollama, then `ollama pull qwen3.5:9b`
3. Put your own `PokemonRed.gb` dump in this folder.

## Run
```
python llm.py                 # check Ollama answers with JSON
python agent.py               # play, with a window, real-time speed
python agent.py --headless    # no window, max speed
python agent.py --steps 10    # stop after 10 steps
python agent.py --resume      # continue from the last autosave
python agent.py --model qwen3.5:4b
```
Options: `--speed N` (0 = unlimited, 1 = real time), `--autosave-every N`, `--rom PATH`.

## Pause and stop
- **Pause:** create an empty file named `PAUSE` in this folder. Delete it to continue.
- **Stop:** press Ctrl+C once. The agent finishes the current step, saves and exits.
  Press it twice to quit immediately. Closing the emulator window also stops it.

## Save states (`states/`)
- `start.state` – made on the first run, right after power-on. Every normal run starts from it.
  It is never overwritten; delete it to make a new one.
- `autosave.state` – written every 20 steps and on exit. Use `--resume` to continue from it.
