# Pre-game hub: "The Green Room"

![overview](renders/overview.png)

This is the backstage green room of the game show. Players spawn here and goof around until everyone is ready, then walk through a curtain onto the stage.

## Player flow
1. **Spawn** on one of the 8 numbered pads around the centre. Each pad's ring is one of the 8 suit colours.
2. **Customise:**
   - Step into a **paint bucket** to change your suit colour.
   - Walk up to the **wardrobe** to try on cosmetics. The head forms show what's available.
   - Check yourself out in the light-bulb **mirror**.
3. **Mess around:** bounce on the **trampoline**, sink into the **ball pit**, launch friends off the **seesaw**, punch the **bop bag**, kick beach balls and cones, throw donuts from the snack table.
4. **Vote:** stand on the 1v1, 2v2 or Free For All pad in front of its door. The pad with the most players wins. A tie goes to a random pick or the host's choice.
5. **Ready up:** slap the big red **READY?** button in the middle. Once everyone has slapped it, the big screen counts down, the winning door's curtain opens, and the match loads.

The big screen above the 2v2 door shows the microwave host ("STARTING SOON!"). It's a simple emissive texture (`screen.png`) you can swap for a live UI render target.

![floor](renders/floor.png)

## Layout
![map](renders/map.png)

The room is 26 × 18 m with an open front for a third-person camera. The back wall is 7 m tall and the side walls are 4.5 m.

## Engine import: `hub.glb`
Objects are named by role, so they can be wired up automatically:

| Prefix | Meaning |
|---|---|
| `STATIC_*` | Level geometry: floor, walls, doors, wardrobe, buckets, trampoline frame, ball pit. Give them static mesh colliders. |
| `PROP_*` | Loose physics objects: beach balls, cones, donuts, cups, pizza box, pillow, seesaw plank, bop bag, ready button. Origins are centred for rigidbodies. `hub_role` says how to treat each one (`physics_prop`, `hinge_prop` for the seesaw, `spring_prop` for the bop bag, `ready_button`). |
| `MARK_*` | Empties carrying gameplay data in glTF **extras**. |

`MARK_*` markers (read `extras.hub_role`, `extras.radius`, and so on):
| Marker | Role | Extra data |
|---|---|---|
| `MARK_Spawn_1` … `MARK_Spawn_8` | `spawn` | `slot`. Rotation faces the button. |
| `MARK_Vote_1v1` / `_2v2` / `_ffa` | `vote_zone` | `mode`, `radius` |
| `MARK_Exit_*` | `mode_door` | `mode`: where the curtain opens |
| `MARK_ReadyButton` | `ready_button` | `radius` (interact range) |
| `MARK_Paint_<Colour>` | `paint_bucket` | `color` (hex), `color_name` |
| `MARK_Wardrobe`, `MARK_Mirror` | `wardrobe`, `mirror` | `radius` |
| `MARK_Trampoline` | `trampoline` | `bounce` (suggested upward velocity) |
| `MARK_BallPit` | `ball_pit` | `radius` |

The ball pit balls are merged into five static meshes for performance. For a real ball pit, swap them for a slowed-down particle or physics layer.

## Rebuild
```
python3 ../characters/build_contestant.py --no-render   # hub renders pull contestants from characters.blend
python3 build_hub.py            # full quality
python3 build_hub.py --quick
```
