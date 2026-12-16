# How the Pokémon Red Agent Works

*A short design paper for this project. Sections marked **[built]** exist in the code today;
sections marked **[planned]** describe how a later step will work and may change when we build it.*

---

## Abstract

This project builds an agent that plays *Pokémon Red* on a local PC. A small vision-language model
(Qwen3.5, 9B or 4B parameters) runs through Ollama on an 8 GB RTX 3060 and decides what to do.
The game runs in the PyBoy emulator. The model never learns or changes. All improvement comes from
what the surrounding program gives it:
- exact game state read from memory;
- tools that do precise work (walking a path, fighting by rules);
- a goal list and a short notes file that stand in for long-term memory.

The core design idea is to split the work: **code handles facts and precise actions, and the model
handles judgment.**

---

## 1. The problem

Finishing Pokémon Red takes tens of thousands of button presses across dozens of maps, menus,
dialogues and battles. A small local model has four weaknesses here:

| Weakness | Why it matters |
|---|---|
| Misreads small pixel-art screens | It may think it's in a menu when it isn't, or misjudge where walls are |
| No memory between calls | Each request starts from zero; it forgets what it tried a minute ago |
| Small context window (8 GB VRAM) | We can't paste in long histories or the whole map |
| Weak at long, precise action sequences | Walking 30 tiles around obstacles one press at a time fails often |

The design answers each of these with code rather than hoping the model copes.

---

## 2. System overview

```
              ┌───────────────────────── your PC ─────────────────────────┐
              │                                                            │
  ROM ──────► │  PyBoy emulator  ◄── buttons ───┐                          │
              │      │                          │                          │
              │      ├── RAM ──► state.py ──┐   │                          │
              │      └── screenshot ────────┤   │                          │
              │                             ▼   │                          │
              │                         agent.py (loop, tools, safety)     │
              │                             │   ▲                          │
              │                   prompt +  │   │  JSON reply              │
              │                   image     ▼   │                          │
              │                         llm.py ──► Ollama ──► GPU (model)  │
              └────────────────────────────────────────────────────────────┘
```

| File | Role | Status |
|---|---|---|
| `emulator.py` | Start PyBoy, press buttons, take screenshots, save and load states | built |
| `llm.py` | The **only** file that knows about Ollama. One function: `ask_model(prompt, schema, image, model)` | built |
| `state.py` | Reads game facts from RAM, and decodes the text on screen | built |
| `game_data.py` | Name tables (maps, Pokémon, characters) generated from the pret/pokered disassembly | built |
| `agent.py` | The main loop, save states, pause/stop | built |
| `check_setup.py` | Verifies Python, packages, ROM, emulator, GPU, Ollama and the model | built |
| logging, pathfinding, goals, notes, battle, stuck detection | Steps 3–8 | planned |

Nothing leaves the PC. The Python program talks to Ollama at `http://localhost:11434`.

---

## 3. The decision loop **[built]**

Each step of the agent does six things:

1. **Read state.** `state.py` reads exact values from the game's memory.
2. **Build the prompt.** It holds a few lines of state text, the result of the last action and
   (later) the current goal and notes. The screenshot goes with it as an image.
3. **Ask the model.** Ollama is told to reply in a fixed JSON format (a *JSON schema*), so the
   reply is always machine-readable:
   ```json
   {"reason": "Oak is talking, advance the text", "buttons": ["a"]}
   ```
4. **Validate.** Unknown buttons are dropped and at most 5 presses are allowed. The model is never trusted blindly.
5. **Act.** Each button is held for 8 frames, then the game gets 24 frames to react (60 frames = 1 second).
6. **Check.** Did the screen or the game state change? This result goes into the next prompt
   ("the screen did NOT change, try something else").

**Why "reason" comes first:** the model writes its short explanation before choosing buttons, which
tends to give better choices. The reason also helps us debug.

**Typical speed:** 2–5 seconds per step. Almost all of that is waiting for the model.

---

## 4. Reading the game state **[built]**

### 4.1 Why memory instead of vision
The screenshot is useful context, but a small model misreads it often. The game's memory holds exact
answers: map number, coordinates, HP. The prompt labels this state as "always correct", so the model
can lean on it.

### 4.2 Where the addresses come from
Every address comes from `pokered.sym`, the symbols file built from the community disassembly
**pret/pokered**. That project rebuilds a byte-identical ROM, so its addresses match the real
cartridge. We checked each address in `state.py` against the symbols file.

| Fact | Symbol | Address |
|---|---|---|
| Map number | `wCurMap` | `D35E` |
| Position | `wXCoord`, `wYCoord` | `D362`, `D361` |
| Facing direction | `wSpritePlayerStateData1FacingDirection` | `C109` |
| Battle type (0 none, 1 wild, 2 trainer) | `wIsInBattle` | `D057` |
| Party size | `wPartyCount` | `D163` |
| Party Pokémon data (44 bytes each) | `wPartyMon1` … | `D16B` + 44·n |
| Badges (one bit each) | `wObtainedBadges` | `D356` |
| Tiles currently on screen (20×18) | `wTileMap` | `C3A0` |
| Menu cursor position | `wCurrentMenuItem` | `CC26` |

### 4.3 Reading text from the screen
The game draws dialogue and menus as tiles in its own character set (`A` = tile `0x80`, `a` = `0xA0`,
and so on). Map graphics use low tile numbers and text uses high ones. So by reading the 20×18 tile
grid at `wTileMap` and translating the character tiles, we get the **actual text on screen**. That
includes dialogue, menu options and battle text, delivered to the model as plain text instead of
pixels. Three signals come out of it:
- **Dialogue box:** box-corner tiles at the bottom of the screen.
- **Waiting for A:** the `▼` arrow is visible.
- **Menu open:** the `▶` cursor is visible.

### 4.4 What the model sees (example)
```
Location: Oaks Lab (map 40), x=5 y=3, facing up
Party: Charmander Lv5 19/20HP
Badges: none
Dialogue box open, press A to continue
Text on screen:
 OAK: Hey! Wait!
 Don't go out!    ▼
```
This is about 150 tokens; the screenshot is added on top.

---

## 5. The model interface **[built]**

- **Model:** `qwen3.5:9b` by default, `qwen3.5:4b` as the fallback. Both can read images.
- **Fitting in 8 GB:** the context window is set to 4096 tokens. A larger context needs more GPU
  memory. `check_setup.py` asks Ollama how much of the model is on the GPU and fails if any of it
  has spilled to the CPU, which makes it several times slower.
- **Thinking mode off:** Qwen3.5 can "think" at length before answering. We turn that off
  (`think: false`) because it is slow and the JSON format already keeps answers focused.
- **Kept loaded:** `keep_alive` is 30 minutes, so the model isn't reloaded between steps.
- **Swappable:** only `llm.py` knows about Ollama. Changing the model is a command-line option
  (`--model`); changing the provider means rewriting one function.

---

## 6. Safety and recovery **[built]**

| Mechanism | How it works |
|---|---|
| Start state | `states/start.state` is made once, right after power-on, and never overwritten |
| Autosave | `states/autosave.state` is written every 20 steps and on exit; `--resume` continues from it |
| Safe writes | States are written to a temporary file, then renamed, so a crash can't leave a broken file |
| Pause | Create a file named `PAUSE`; delete it to continue |
| Stop | Ctrl+C once: finish the step, save, exit. Twice: quit immediately |
| Model failures | 3 failed model calls in a row stop the run cleanly |

---

## 7. Planned components (steps 3–8)

Each step removes one job the model is bad at, or makes failures visible.

### 7.1 Logging (step 3) **[planned]**
Every step is written as one line of JSON to a log file: state, prompt, model reply, buttons and
result. Screenshots are saved periodically. When the agent gets stuck, the log shows exactly
what it saw and why it chose what it did. This is our main debugging tool, and it is where the
numbers in Section 9 come from.

### 7.2 Pathfinding (step 4) **[planned]**
The model will be able to answer `{"action": "walk_to", "x": 3, "y": 7}` instead of a list of
buttons. The code then:
1. reads the current map's layout and the tileset's list of walkable tiles from RAM and ROM
   (exact addresses will be looked up in `pokered.sym` when we build it);
2. finds a route with **A\*** (a standard shortest-path search over the tile grid);
3. walks it one tile at a time, checking after each step that the position really changed;
4. if blocked (by an NPC, say), retries or reports "blocked" back to the model;
5. treats doors and warps as destinations: arriving on one changes `wCurMap`, which the code detects.

The model decides *where* to go; the code handles *how* to get there.

### 7.3 Goal list (step 5) **[planned]**
An ordered file of milestones, each with a check the code can verify from memory:

| Goal | Done when (from RAM) |
|---|---|
| Leave the house | `wCurMap` is Pallet Town |
| Get a starter | party count ≥ 1 |
| Deliver Oak's parcel | the game's event flag for it is set |
| Beat Brock | Boulder Badge bit set |
| … | … |

Only the current goal goes into the prompt. **Goals are checked off by the code from game state,
never because the model says it finished.** That keeps the model from fooling itself.

### 7.4 Notes / memory (step 6) **[planned]**
A small text file the agent adds to, e.g. "Viridian: old man blocks the north exit until the parcel
is delivered", or "door at x=12 y=5 in Pewter doesn't open". The most relevant recent notes go into
each prompt, with a hard size cap so the prompt stays within the 4096-token context.
This is the agent's only long-term memory.

### 7.5 Battle and team strategy (step 7) **[planned]**
Battles, catching, move choices and party order are handled mostly by code, following a plan
written in advance. Section 8 gives the full strategy. It is built in four small parts (7a–7d),
each tested on its own.

### 7.6 Stuck detection (step 8) **[planned]**
The agent counts as stuck if position, map and screen haven't changed for N steps, or if the same
actions keep repeating. It responds in stages:
1. tell the model plainly that it is stuck and what it tried;
2. force a different kind of action (e.g. press B to close menus, or walk elsewhere);
3. reload the last good save state.

---

## 8. Game strategy **[planned]**

A 9B model knows Pokémon only roughly and is unreliable on Gen 1 details. So the strategy lives in
**code and files that we write**, not in the model's head. The model can still override in strange
situations, but the defaults come from the plan.

### 8.1 Who decides what

| Decision | Decided by | Why |
|---|---|---|
| Where to go next (door, building, route) | **Model** picks a destination; code walks there | Needs judgment; walking needs precision |
| Talking to NPCs, signs, unexpected menus or dialogue | **Model** | Open-ended |
| Whether the current goal is done | **Code**, from RAM | The model can't judge itself reliably |
| Which move to use in a normal battle | **Code** (damage calculation) | Pure arithmetic |
| Heal, switch or run | **Code** (rules) | Clear thresholds |
| Which wild Pokémon to catch | **Code**, from the team-plan file | A long-term plan decided in advance |
| How to catch (weaken, put to sleep, throw a ball) | **Code** (rules) | Known formula |
| Which old move to forget for a new one | **Code** (move scoring) | Comparable numbers |
| Lead Pokémon before a gym | **Code** (matchup score) | Type chart + levels |
| Unusual cases (a move does nothing, a puzzle, being lost) | **Model** | Code can't foresee everything |

**Rule of thumb:** anything that can be written down as a formula or a plan goes in code. The
model handles what is left.

### 8.2 Gen 1 rules the code must get right
Gen 1 differs from later games, and a model (or a guide written for later games) often gets these wrong:
- **Physical vs special is decided by the move's type.** Fire, Water, Grass, Electric, Ice,
  Psychic and Dragon moves use the Special stat; all other types use Attack.
- **Type chart quirks:** Ghost moves do **nothing** to Psychic types; Bug and Poison are
  super-effective against each other; Ice is neutral against Fire.
- **Same-type bonus:** a move matching the user's type does 1.5× damage.
- **HM moves can't be forgotten.** Once a Pokémon learns Cut, Surf and so on, it keeps it. That is
  why HMs go on "HM slaves" rather than main fighters.
- **Using HMs outside battle needs badges:** Flash needs Boulder, Cut needs Cascade, Fly needs
  Thunder, Strength needs Rainbow, and Surf needs Soul.
- **Catch chance** improves with a better ball, lower target HP, and a status condition. Sleep and
  freeze help most, paralysis, burn and poison less.
- **Pressing B during evolution cancels it.** The code never presses B on that screen.

**No hand-typed tables.** The code will read the game's own data from the ROM: every move's
power, type and accuracy, the type chart, and Pokémon base stats and types. The locations come from
`pokered.sym`, the same way as the RAM addresses in Section 4. That way the numbers are exactly
what the game uses.

### 8.3 Starter and team plan
- **Starter: Bulbasaur.** Grass beats or resists the first two gyms (Brock is Rock/Ground,
  Misty is Water), which are the hardest early walls. Charmander is the hard mode for this reason.
- **Team-plan file.** A file we write lists target species, where to catch them, by which goal,
  and which Pokémon carries which HM. An example plan:

  | Role | Candidate | Where |
  |---|---|---|
  | Main fighter | Bulbasaur line | Starter |
  | Coverage | Nidoran♂ line, or a Pidgey line | Route 22 / Route 1 |
  | HM slave (Cut, Flash) | an early Pokémon that can learn them, e.g. Oddish or Paras | Routes 24–25 / Mt. Moon |
  | Surf | Lapras | Gift in Silph Co. |

  The goal list (7.3) then includes entries like "catch Nidoran♂ on Route 22", checked from the party in RAM.
- **Gym leaders' main types,** for matchups and grinding targets: Brock Rock, Misty Water,
  Surge Electric, Erika Grass, Koga Poison, Sabrina Psychic, Blaine Fire, Giovanni Ground.

### 8.4 In battle (code)
1. **Move choice (7a).** For each move with PP left, compute expected damage:
   power × same-type bonus × type effectiveness × accuracy, scaled by the attacker's Attack or
   Special against the defender's Defense or Special. Pick the highest.
2. **Heal, switch, run (7b).**
   - Use a Potion when HP drops below about 30% and the fight is worth continuing.
   - Switch when the active Pokémon has a bad type matchup and a party member is clearly better.
   - Run from wild battles that don't serve the current goal.
3. **Catching (7c).** If the wild Pokémon is on the team plan:
   - weaken it with weak moves, without making it faint;
   - put it to sleep or paralyze it if we have a move for that;
   - throw the best ball we own;
   - repeat until caught.

### 8.5 Outside battle (code, 7d)
- **New move offered:** keep the best-scoring set of four (strong same-type moves plus type
  coverage), never trying to replace an HM.
- **Evolution:** always let it happen.
- **Before a gym:** reorder the party so the best matchup against the leader's type leads, and
  grind until the team is near the leader's levels.
- **Healing:** go to the nearest Pokémon Center when total HP or PP is low.
- **Shopping:** keep a minimum stock of Poké Balls and Potions.

### 8.6 Build order
Strategy needs steps 3–6 first (logging, pathfinding, goals, notes). Step 7 is then built in four
parts, each tested on its own:

| Part | What | Test |
|---|---|---|
| 7a | Read moves, types and stats from the ROM; pick the best move | Compare its choice with the type chart in a few battles |
| 7b | Heal, switch and run rules | Battles from a low-HP save state |
| 7c | Catching + team-plan file | Catch a planned species from a save state in tall grass |
| 7d | Move learning, evolution, party order | Level-up and pre-gym save states |

---

## 9. How we'll measure progress

Because the model is fixed, we judge changes to prompts, tools and memory by these numbers, all
taken from the logs:

| Metric | Meaning |
|---|---|
| Goals completed | How far it gets (the main score) |
| Steps per goal | Efficiency |
| Stuck events and reloads | Robustness |
| Invalid or rejected model replies | Prompt and schema quality |
| Seconds per step | Speed (model size, prompt length) |

A change is kept only if it improves these numbers, measured from the same starting save state.

---

## 10. Limitations and risks

- **Small model:** a 9B model will make odd choices. The tools reduce how often that matters, but
  can't remove it.
- **Speed:** a few seconds per step means a full game could take days of running time. Pathfinding
  and rule-based battles cut down the number of model calls.
- **Vision quality:** we lean on RAM and decoded text; the screenshot is supporting context.
- **Puzzles and hidden mechanics:** the Rocket Hideout spinners, the Silph Co. teleporters, and
  needing HMs (Cut, Surf, Strength) will probably need extra goals and notes.
- **Text decoding:** we read `wTileMap`, the game's own copy of the screen. A few special screens
  (title, town map, Pokédex) may decode to junk text, which the model has to ignore.

---

## 11. Status and next steps

| Step | Part | Status |
|---|---|---|
| 1 | Basic loop, save states, headless mode, speed | built, needs a real run with the model |
| 2 | State reader + `python state.py` debug | built, needs checking against the screen |
| 3 | Logging | next |
| 4 | Pathfinding (`walk_to`) | planned |
| 5 | Goal list | planned |
| 6 | Notes / memory | planned |
| 7a–7d | Battle and team strategy (Section 8) | planned |
| 8 | Stuck detection | planned |

**Immediately next:**
1. Finish downloading `qwen3.5:9b`.
2. Run `python check_setup.py` and confirm the 9B fits fully on the GPU (else use `--model qwen3.5:4b`).
3. Run `python state.py` and compare the printed state with the screen.
4. Run `python agent.py --steps 10` for the first real loop.

---

### References
- pret/pokered, the *Pokémon Red/Blue* disassembly: `ram/wram.asm`, `constants/`, and the
  `symbols` branch (`pokered.sym`).
- PyBoy, a Game Boy emulator in Python.
- Ollama, a local model server; Qwen3.5 model family.
