# Contestant models

![lineup](renders/lineup.png)

There are 15 playable contestants. Each one is built from Blender primitives, rigged with a Mixamo-compatible humanoid skeleton and skinned by `build_characters.py`. Nothing is hand-modelled, so the whole set can be rebuilt or changed by editing the script.

| Character | Gimmick |
|---|---|
| Beanbo | Jellybean with a propeller beanie, cross-eyed googly eyes |
| Toastin | Slice of toast with a butter pat and noodle arms |
| Eggward | Nervous egg on chicken legs, with a bandaid and a sweat drop |
| Conehead Carl | Angry traffic cone with sneakers poking out under the base |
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
| Spike | Grumpy potted cactus |

## Files
| Path | What it is |
|---|---|
| `fbx/<name>.fbx` | **Upload these to Mixamo.** One mesh in T-pose, a standard 25-bone `mixamorig:` skeleton, skin weights, and an embedded palette texture (also saved as `<name>_palette.png`). |
| `glb/<name>.glb` | Rigged and skinned for engines (Unity, Godot, Unreal, three.js). The same skeleton plus two extra `Pupil_L` / `Pupil_R` bones for googly-eye wobble, and the original glossy and jelly materials. |
| `characters.blend` | All the rigs, posed on the bleacher stage. |
| `renders/` | The lineup, a portrait of each character, and `contact_sheet.png`. Every pose in these renders is done by rotating bones. |

## Skeleton
The bones use Mixamo's names: `Hips → Spine → Spine1 → Spine2 → Neck → Head → HeadTop_End`, `Left/RightShoulder → Arm → ForeArm → Hand`, `Left/RightUpLeg → Leg → Foot → ToeBase → Toe_End`. Characters face -Y in Blender (forward in Mixamo), and L is the character's own left.

These are mascots, not humans, so a few things behave differently:
- **The head is the body.** Skin weights blend smoothly from the hips up to eye level, so a head turn or a spine bend squishes the whole blob. Face pieces such as mouths, brows and blush follow the surface under them.
- **Some characters have no visible legs:** Beanbo, Shroomie, Conehead Carl, Wobbles and Spike. Their leg bones are hidden inside the body and only move the shoes, so walk cycles look like little scurrying feet.
- **Hats, lids, crowns and caps** are weighted to `Head`.
- **Spike's arms** are straight in the T-pose. His classic cactus pose is the forearms bent 90° upward.

## Getting animations from Mixamo
1. Upload `fbx/<name>.fbx` at mixamo.com. Mixamo should detect the existing `mixamorig` skeleton and skip auto-rigging. (This was not tested on Mixamo itself, because that needs an Adobe login.)
2. Choose animations and download them as **FBX, Without Skin**. Download the character once **With Skin**.
3. If Mixamo rejects the upload, the fallback is to download any Mixamo animation for a stock character and retarget it onto the `glb/` rig in your engine (Unity Humanoid avatar, Godot's retarget, or Unreal's IK Retargeter). It's the same humanoid layout, so the bones map one to one.

Expect proportions to exaggerate motion: arms are short and noodly, and hips sit very low. That's intended for goofy movement, but some animations (sitting, crawling) will clip.

## Rebuild
```
pip install bpy        # Blender as a Python module
python3 build_characters.py           # full quality, about 5 minutes on 4 CPU cores
python3 build_characters.py --quick   # fast preview renders
python3 build_characters.py --no-render
```
