# 1v9 Game Show (Godot 4.8)

This is the playable Green Room lobby. You run around the pre-game hub as a contestant, dress up, vote for a mode, and smash the READY button. When everyone is ready, a 5-second countdown starts, the winning door's curtain lifts, and the screen shows "LOADING <mode>". The match itself doesn't exist yet.

## Run it
1. Install **Godot 4.8** (the standard build, not .NET).
2. Open `game/project.godot`, then press F5.
3. Three bots join automatically. Press **B** to add more, up to 8 contestants.

| Key | Action |
|---|---|
| WASD / arrows | Move |
| Shift | Run |
| Space | Jump |
| Mouse | Look (click to capture the mouse, Esc to release it; scroll to zoom) |
| E / left click | Interact: READY button, wardrobe (hats), mirror (faces). With nothing nearby, it bonks whoever is in front of you. |
| R | Flop over (dead face) |
| F | Cycle your face |
| T (hold) | Talk (the mouth flaps) |
| B | Add a bot |

Things to do in the Green Room:
- **Paint buckets** (front left): walk into one to change your suit colour.
- **Wardrobe** (left wall): press E to cycle the 15 hats.
- **Mirror** (back left): press E to cycle faces.
- **Vote pads** in front of the three doors: stand on one to vote. 2v2 needs at least 4 players. Ties are a coin flip. With no votes, the mode is free-for-all.
- **Trampoline**, **ball pit**, **seesaw**, **bop bag**, beach balls and cones (right side): all of these are for messing around.

## How it's put together
| File | What it does |
|---|---|
| `scripts/lobby.gd` | Main scene root. Holds the `players` dictionary (keyed by peer id), zones, votes, ready state, countdown, the big-screen text and lights. |
| `scripts/hub.gd` | Loads `assets/hub/hub.glb` and converts its naming convention: `STATIC_*` nodes get trimesh colliders, `PROP_*` nodes become rigid bodies (the seesaw gets a hinge, the bop bag a spring), and `MARK_*` nodes are collected by their `hub_role` glTF extra. See `art/hub/README.md`. |
| `scripts/contestant.gd` | A CharacterBody3D. Handles movement, step-up, pushing props, and procedural goofy animation applied to the Mixamo bones (waddle, arm swing, flail, tuck, squash, flop). Also handles face, suit and hat swaps. |
| `scripts/player_input.gd` | Local keyboard and mouse control plus the spring-arm camera. |
| `scripts/bot_brain.gd` | Bot plan: paint → wardrobe → toy → vote → ready → wander. Retries when a goal fails, and side-steps when stuck. |
| `scripts/hud.gd` | Controls, votes, ready count, your look, context prompts and the countdown. |
| `scripts/controls.gd` | Autoload that sets up the input map in code. |
| `sync_art.sh` | Copies the exported art (`art/characters`, `art/hub`) into `assets/`. Run it after rebuilding any art. |

Animation is fully procedural for now. Each bone is rotated in model space on top of its rest pose (`Contestant._pose`), so Mixamo clips can replace or blend with it later without changing the rig.

Everything that changes game state goes through `Lobby.interact(contestant)`, `Lobby.set_ready(...)` and the `players` dictionary keyed by id. Multiplayer can then wrap those calls in RPCs.

## Tests
```
godot --headless --fixed-fps 60 --path game -s tests/run_tests.gd    # 32 checks, exit code 0 = pass
xvfb-run -a godot --rendering-method gl_compatibility --path game -s tests/screenshot.gd   # writes art/godot_shots/*.png
```
The tests cover the hub conversion, landing, walking, posing, face and hat swaps, every lobby zone, the trampoline, ball pit and seesaw, ready/countdown/cancel, the vote rules, and four bots finishing a whole lobby on their own.
