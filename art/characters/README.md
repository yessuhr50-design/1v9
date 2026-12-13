# Contestant models

![lineup](renders/lineup.png)

There are 15 placeholder contestants. Each one is built from Blender primitives by `build_characters.py`, so nothing is hand-modelled and the whole set can be rebuilt or changed by editing the script.

| Character | Gimmick |
|---|---|
| Beanbo | Jellybean with a propeller beanie, cross-eyed googly eyes |
| Toastin | Slice of toast with a butter pat and noodle arms |
| Eggward | Nervous egg on chicken legs, with a bandaid and a sweat drop |
| Conehead Carl | Angry traffic cone that hops on its base |
| Boxley | Kid in a cardboard-box robot costume, with dryer-hose arms |
| Gumbo | Glossy gumball with a wrapper bow and buck teeth |
| Shroomie | Sleepy mushroom wearing a tilted cap |
| Binny | Grumpy trash can, lid worn like a hat, banana peel on top |
| Frank | Standing hot dog with a mustard squiggle |
| Boo-rt | Bedsheet ghost wearing pink sneakers |
| Croakley | Frog king with a tiny crown and a huge grin |
| Spud | Posh potato with a top hat, monocle and mustache |
| Wobbles | See-through jelly cube with fruit inside |
| Moo-lissa | Milk carton with cow spots, lashes and a straw |
| Spike | Grumpy potted cactus with its arms up |

## Files
- `glb/*.glb`: one file per character, ready for Unity, Godot, Unreal or three.js. The origin is at the feet, and the model is about 0.8–1.5 units tall and faces forward.
- `characters.blend`: all 15 characters on the bleacher stage, plus a portrait camera.
- `renders/`: the lineup, a portrait of each character, and `contact_sheet.png`.

## Animation-friendly parts
Each character is a hierarchy under `<Name>_Root`. Its parts are separate objects with consistent names, so you can animate faces and limbs without rigging:
`Body`, `Eye_L/R`, `Pupil_L/R` (move these for googly looks), `Lid_L/R`, `Brow_L/R`, `Mouth`, `Tongue`, `Arm_L/R`, `Hand_L/R`, `Leg_L/R`, `Shoe_L/R`, and `Hat` (a pivot for hats, caps, lids and crowns). `L` means the character's own left side.

## Rebuild
```
pip install bpy        # Blender as a Python module
python3 build_characters.py           # full quality, about 5 minutes on 4 CPU cores
python3 build_characters.py --quick   # fast preview renders
python3 build_characters.py --no-render
```
