<p align="center">
  <img src="docs/banner.svg" alt="Asender: live pixel art texture painting between Blender and Aseprite" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Blender-4.2%2B-f08a3c" alt="Blender 4.2+">
  <img src="https://img.shields.io/badge/Aseprite-1.3%2B-7d6ef0" alt="Aseprite 1.3+">
  <img src="https://img.shields.io/badge/license-MIT-3c9a6e" alt="MIT license">
  <a href="https://youtu.be/ls4khaZbB_4"><img src="https://img.shields.io/badge/YouTube-Watch%20Demo-e62117?logo=youtube&logoColor=white" alt="Watch Demo on YouTube"></a>
</p>

<p align="center">
  English | <a href="README.tr.md">Türkçe</a>
</p>

Asender connects Blender and Aseprite so you can paint the textures of your 3D models in Aseprite and see the result on the model while you paint.

Unwrapped UV maps are hard to read: on a simple cube it is already unclear which island is which side. Asender removes the guesswork. Select a face in Blender, and Aseprite highlights exactly that part of the texture and limits painting to it.

<p align="center">
  <img src="docs/workflow.svg" alt="Select faces in Blender, paint them in Aseprite, the model updates live" width="100%">
</p>

## Demo

<p align="center">
  <a href="https://youtu.be/ls4khaZbB_4">
    <img src="https://img.youtube.com/vi/ls4khaZbB_4/maxresdefault.jpg" alt="Watch the Asender demo on YouTube" width="85%">
  </a>
</p>
<p align="center">
  <a href="https://youtu.be/ls4khaZbB_4">Watch the full walkthrough on YouTube</a>
</p>

## Screenshots

<table>
  <tr>
    <td width="45%"><img src="docs/blender.jpg" alt="Blender with the Asender panel and the front face of a cube selected"></td>
    <td width="55%"><img src="docs/aseprite.jpg" alt="Aseprite with the selected face highlighted and the rest of the texture darkened"></td>
  </tr>
  <tr>
    <td align="center">Blender: the front face is selected in Edit Mode.</td>
    <td align="center">Aseprite: the same face is selected, everything else is dimmed.</td>
  </tr>
</table>

## Features

- **One-click setup.** *Paint in Aseprite* opens the object's texture in Aseprite. If the object has none, Asender creates a 16 to 256 px texture, connects it to the material and sets it up for pixel art (Closest filtering, texture shown in Solid view).
- **Live sync.** Strokes appear on the model while you paint. Blender does not need focus.
- **Face focus.** Faces selected in Blender's Edit Mode are selected in Aseprite. Their pixels stay fully visible, the rest of the canvas is dimmed, and painting is clipped to the selection.
- **UV guide layer.** With no face selected, a faint outline of every face shows the layout. The guide lives on its own `Blender UV` layer and is never sent back to Blender.
- **New faces, no broken UVs.** Extruded faces get no UV space in Blender, so they cannot be painted. Asender counts them in the panel. *Unwrap New Faces* gives them their own spot on the texture at the same pixel size, snapped to the pixel grid, without moving the faces you already painted. If the texture is full, *Double Texture Size* grows the canvas in Blender and Aseprite and keeps every painted pixel in place.
- **Materials by color.** Every color you paint is listed in the panel. Pick Matte, Plastic, Metal, Glow, Glass or Fabric for it, and every pixel of that color becomes that material. Asender builds the roughness, metallic, glow and opacity maps and wires them into the material for you. *Advanced* shows the values behind each choice.
- **Safe saving.** When you save the `.blend` file, painted textures are packed into it, or written back to their image file if they came from disk.
- **No dependencies.** Pure Python and Lua. The two programs talk over a WebSocket on `127.0.0.1` only.

## Requirements

| | Minimum version |
|---|---|
| Blender | 4.2 |
| Aseprite | 1.3 |

Developed and tested on Windows with Blender 5.3 and Aseprite 1.3.18.

## Installation

1. Download `asender-blender.zip` and `asender.aseprite-extension` from the [latest release](../../releases/latest).
2. **Blender:** *Edit > Preferences > Get Extensions*, open the drop-down menu in the top right corner, choose *Install from Disk* and pick `asender-blender.zip`.
3. **Aseprite:** *Edit > Preferences > Extensions > Add Extension* and pick `asender.aseprite-extension`. Restart Aseprite.
4. The first time, Aseprite asks whether the script may open a network connection. Allow it (*Give full trust*). The connection never leaves your computer.

## Usage

1. Start Blender and Aseprite. In Blender, hover over the 3D view, press <kbd>N</kbd> and open the **Asender** tab. It shows *Aseprite connected*.
2. Select a mesh with a UV map and click **Paint in Aseprite**.
3. Paint in Aseprite. The model updates as you paint.
4. To focus on part of the model, press <kbd>Tab</kbd> in Blender to enter Edit Mode, press <kbd>3</kbd> for face select and click faces. Hold <kbd>Shift</kbd> to select several.
5. To give colors a material, pick one next to each color under **Materials** in the panel. The 3D view switches to *Material Preview* so you see the result right away.
6. Save the `.blend` file as usual. Painted textures and materials are saved with it.

## How it works

The Blender add-on runs a small WebSocket server on `127.0.0.1:34620`, polled from a Blender timer so it never blocks the UI. The Aseprite extension connects to it and reconnects on its own if Blender restarts.

| Message | Direction | Content |
|---|---|---|
| `OPEN` | Blender to Aseprite | Texture pixels, opens or focuses the linked sprite |
| `UV` | Blender to Aseprite | Face outlines in pixel coordinates and which faces are selected |
| `CANVAS` | Blender to Aseprite | New canvas size; content stays in the top-left corner |
| `IMAGE` | Aseprite to Blender | The flattened sprite, without the guide layer |

Aseprite checks the canvas ten times per second and sends it only when it changed. Connections from web pages are refused.

## Current limits

- Only the first frame of the Aseprite sprite is used.
- One texture per object: the active image node of the active material.
- Face focus updates are added to Aseprite's undo history.
- A color has one material everywhere. To make part of it different, use a slightly different shade.
- The link between a Blender image and an Aseprite sprite is lost when Aseprite restarts. Click *Paint in Aseprite* again to reopen it.

## Roadmap

- Keep the link across restarts by saving a `.aseprite` file next to the texture
- Keep face focus out of Aseprite's undo history
- Color-coded faces by direction (top, front, side) in the guide
- Snap UV islands to the pixel grid with uniform texel density
- Animated textures from Aseprite frames and tags
- Multiple materials and textures per object
- Sync from Blender to Aseprite when the texture changes in Blender

## Building from source

```powershell
./build.ps1
```

This writes both packages to `dist/`. Run the tests with:

```powershell
python tests/test_ws.py
blender -b --factory-startup --python tests/test_blender.py
```

## Contributing

Bug reports and pull requests are welcome. Please open an issue first for larger changes.

## License

[MIT](LICENSE)
