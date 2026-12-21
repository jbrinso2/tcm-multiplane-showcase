# Nano Banana 3 High-Definition Layer Showcase

Interactive multi-scene showcase built natively inside Antigravity (zero separate paid `GEMINI_API_KEY` required) highlighting the layer-splitting, 3D exploded deck, live editable typography, and adaptive lighting effects showcased in the Nano Banana 3 launch announcement.

## Live High-Definition Scenes (All Native RGBA + 3D Normal Maps)

1. **`assets/scene_01_noir_hd/` (Default Hero, `1344x756`, `16:9` HD, 5 layers + normals):** Rain-streaked nocturnal Art Deco penthouse staircase (`NOCTURNE`). Layers: atrium & skyline plate, curved veined marble staircase & wrought-iron balustrade, gentleman in white-tie tuxedo, woman in flowing satin evening gown, foreground fluted column & crystal chandelier edge.
2. **`assets/scene_02_toast_of_ny/` (`1152x864`, `4:3`, 4 layers + normals):** *The Toast of New York* (1937, public-domain RKO still). Layers: theater box velvet curtains & sconce plate, Cary Grant / Edward Arnold / Jack Oakie, carved Baroque balcony ledge, Thelma Leeds in plumed hat & feathered gown.
3. **`assets/scene_03_swing_time/` (`864x1152`, `3:4` portrait, 4 layers + normals):** *Swing Time* (1936, public-domain RKO still). Layers: ballroom curtains & glossy floor plate, Art Deco pillar & diagonal border stripe, Fred Astaire mid-leap, Ginger Rogers in ruffled white satin gown.
4. **`assets/nb3_live/` (`1152x864`, `4:3`, 4 layers + normals):** *Indiscreet* (1958, public-domain still). Layers: inpainted drawing room plate, Cary Grant, Ingrid Bergman, foreground plush sofa cushions.
5. **`assets/demo/` (`1280x960`, `4:3`, 5 SVG layers + analytical PNG normals):** Offline Art Deco diorama baseline.

## Run & Controls

```bash
PYTHONDONTWRITEBYTECODE=1 python3 server.py
```

Open **http://localhost:8766**:

- **Scroll** (or drag the `t` scrubber) to smoothly transform between exact `1:1` flat registration (`t = 0.000`) and exploded layer separation.
- **Keys `1`-`4`:** Switch motion modes:
  - `1` **NB3 3D Deck** (default): Explodes layers along Z-axis inside tilted 3D perspective with brass perimeters and floating `L0..L4` / `TITLE` badges.
  - `2` **Multi-Axis:** Opposing horizontal/vertical drift vectors.
  - `3` **Vertical:** Classic multiplane animation camera stack.
  - `4` **Pointer 3D:** Cursor-driven tilt depth.
- **`Space`:** Snap cleanly to `t = 0.000` (`1:1` lock).
- **`A`:** Toggle `A/B Original` comparison.
- **`H`:** Collapse/expand Inspection HUD (expands viewport up to `1260px` wide).
- **Live Editable Title Sandwich:** Type custom Headline/Credit text inside the HUD and slide its depth slot between any two layers.
- **Adaptive Noir Spotlight:** WebGL 3D normal-map lighting with Venetian-blind gobo slats and dynamic cast shadows that shift opposite your pointer.
