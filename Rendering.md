# PianoViz rendering on Unreal Engine 5.9

Run `./Play-PianoViz.ps1` in PowerShell with the editor closed. It builds the local Development Editor target, then starts the fullscreen game. The project targets Windows DX12 and SM6.

**F6** cycles the lighting paths without respawning the keyboard or interrupting held notes. **F7** toggles between the dark orthographic practice view with beat lines and a perspective sky view with the horizon behind the keys. Launch options also work together, for example `./Play-PianoViz.ps1 -RenderMode ReSTIR -Sky`.

| -RenderMode | Indirect light and occlusion | Reflections |
| --- | --- | --- |
| Lumen (default) | Screen probes with hardware short-range AO on DXR | Lumen hit lighting |
| ReSTIR | Experimental Lumen reservoir gather, spatial and temporal reuse, hardware short-range AO | Lumen hit lighting |
| SSGI | Screen-space GI with integrated occlusion | SSR |
| SSAO | Standalone screen-space ambient occlusion | SSR |

The RT modes request ray-traced shadows on the main light. The fill uses virtual shadow maps. Screen-space modes use virtual maps for both. `-Cascades` selects four conventional cascades and forces the fallback meshes on the keys at startup. This applies to every F6 mode. ReSTIR needs hardware ray tracing and falls back to SSGI when RT is unavailable. Scalability settings and hardware support can affect the passes UE executes.

## Scene and materials

The deferred renderer uses Nanite's GPU culling, visibility buffer and hardware mesh shader path where available. The generated meshes preserve the actor scale convention, with beveled corners, a full-detail fallback and physical dimensions controlled by the keyboard layout. The key materials use a streamed virtual grain map, a subsurface profile on the naturals and clear coat on the accidentals. Eight projected inlays mark the C keys. The level supplies sky atmosphere, volumetric clouds, height fog and skylight. The keyboard's main light doubles as the atmosphere sun.

Translucent ribbons use per-pixel order-independent transparency in the separate translucency pass. Additive lighting renders before depth of field to avoid coverage artifacts where several glows overlap. `-NoRibbonBounce` disables this lighting for comparison.

## Neural lighting scope

The ribbon shader uses a frozen neural radiance transfer cache and a learned two-sample residual denoiser. The cache approximates diffuse lighting from a thin vertical emitter onto a parallel surface. A second network uses the cached prediction, the mean and contrast of two stratified samples, and the integration interval. Color, intensity, emitter size and fade are applied at runtime. It assumes a 50 cm separation and ignores occluders in that transfer. The scene's general indirect lighting and ray tracing denoisers remain Unreal's own.

The game runs the exported weights inside a material. Python is only used to retrain. To reproduce the shader, run `python Tools/PianoRender/TrainRibbon.py` with PyTorch installed. The script checks a held-out set and writes `RibbonLighting.hlsl`. After building the module, run the following commandlet in the background to bake that file into the material.

```powershell
$exe = "$HOME\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
$line = '"{0}\PianoViz.uproject" -run=PianoAssets -BounceOnly -nullrhi -unattended -nosound -log=PianoAssets.log' -f $PWD
Start-Process -WindowStyle Hidden -FilePath $exe -ArgumentList $line -Wait
```

Omit `-BounceOnly` to regenerate the entire generated asset directory under `Content/PianoRender`. Back up any edits made directly to those generated assets first.

## Regression checks

After building, run `./Tools/PianoRender/Test-Rendering.ps1` to capture all four paths offscreen. The test expects the local DXR machine and high scalability. It uses synthetic note events with sound and device scanning disabled. Each run records a GPU profile and saves frames 45 (idle), 118 (overlap) and 240 (sky) in `Saved/Screenshots/WindowsEditor`. The script checks the profile, actor counts, shader failures and screenshot freshness. Use `-CheckExisting` to inspect the most recent logs and images without another render.

## Piano roll

The dark practice view uses M_Roll for the C and F guides and the strike line.
M_Note shades each rounded bar using its key width and current length.
M_Strike draws the contact flare, drifting light and sparks from each note's clock.
The keyboard still uses M_LightRibbon for its own light strips.
To rebuild only these three roll materials after editing their HLSL in Tools/PianoRender,
use the commandlet above with `-RollOnly` in place of `-BounceOnly`.

## Rendered cinematic scenes

Each room, instrument, light and camera is built with 3D objects in `Tools/Cinematic/bake_scenes.py`. The current scene and menu bakes use no image backdrops. The earlier optional `--plates` workflow remains separate. The modeled sets use Cycles path tracing, physical materials, volume scattering, depth of field, glare and AgX tone mapping. Each beveled key rotates about its balance pin. F6 affects the practice scene only.

`Content/RecitalScenes` contains 320 × 180 menu previews and compressed 3840 × 2160 scene assets. The PV01 header precedes a little-endian uncompressed byte count and zlib stream. The stream stores the width, height, BGRA rest frame and 88 projected key rectangles in MIDI order, each followed by two signed 16-bit RGB differences from the rest pose. Rendering widely separated pitches together reduces bake time. At runtime the actor's press fraction blends the two poses with rest. Only the affected rectangle is uploaded. Overlapping key shadows are approximate. A digital spline moves the entire image including the keys. A camera move with parallax needs new projections and lighting.

The current bake uses 128 samples for the room and 18 for the menu card. Stage Grand uses 128 samples and glare for each keyboard strip to preserve the moving treble highlights. The other rooms use 24 samples per strip without glare. For a quick lighting or geometry check use 960 16 without the menu and key flags. Keep preview output separate from the final bake. Back up the active files before installing replacements.

### Rebuild the four sets

Each room is laid out from its reference photograph. The camera was solved from measured pixels, and rays cast through further pixels place the walls, furniture and instrument, so a render can be compared with the photograph at the same framing. The photographs were only measured. The builder never opens or projects them.

The builder generates the room, furniture and ornaments directly from geometry and procedural materials. Printed and woven surfaces are drawn by code. The `Cloth` class paints leaves, flowers, stripes and lines into an array in memory at bake time for the damask, curtains, carpets, book pages and canvases, and converts the gilt balcony ornament on Stage Grand from a drawn height map into displaced geometry. It reads no image files. The garden outside Home Grand is a wall of small emissive leaves in front of an emissive noise backdrop, and the daylight behind the door in Home Upright is an emissive surface. A few lights are linked to single groups of objects, such as the loveseat or the sofa, in the way a photographer would flag a lamp. Keep the linked keyboard lights and the wider pose spacing on Stage Grand when changing the cameras or lighting.

Use an isolated Python 3.11 environment with `bpy==4.5.3`, `numpy==1.26.4`, and Pillow. The game does not require these tools for scene playback. From the project root with that environment active, run the following PowerShell commands.

```powershell
$py = (Get-Command python).Source
$sets = 'StageGrand','HomeGrand','HomeUpright','GrandLibrary'
$dest = 'Saved/RecitalBake-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
foreach ($set in $sets) {
    $line = "Tools/Cinematic/bake_scenes.py $set $dest 3840 128 --previews --keys"
    $job = Start-Process -FilePath $py -ArgumentList $line -WindowStyle Hidden -PassThru -Wait
    if ($job.ExitCode) { throw "Bake failed for $set" }
    Copy-Item "$dest/$set.pvrender" -Destination "$dest/cards"
}
& $py Tools/Cinematic/verify_scenes.py --assets "$dest/cards"
if ($LASTEXITCODE) { throw 'Staged asset check failed.' }
# Inspect the full-size room PNGs in $dest and back up any files being replaced.
foreach ($set in $sets) {
    Copy-Item "$dest/cards/$set.pvrender","$dest/cards/$set.png" -Destination Content/RecitalScenes
}
& $py Tools/Cinematic/verify_scenes.py
```


After a Development Editor build, run `./Tools/Cinematic/Test-Scenes.ps1` with Unreal Editor closed. The script captures the four scenes offscreen, checks the ribbon log, compares idle, held and released frames, and checks both poses of every key. The checks use NumPy and Pillow. For individual runs use `-PianoDiagnostic -RenderOffscreen -game -ProbeScene=1` through `4`. Add `-ProbeSettings=3` to inspect the picker or `-ProbeMotion` for the moving view.
