# Vision interface redesign â€” checkpoint 1: Lacquer

**Approved scope:** stages 0â€“2 of the 1 January interface brief. The maintainer approved Stage 2 after the revised Stage 1 gallery. The real Lacquer bar is enabled by default, and `-OldInterface` restores the legacy bar and overrides the development kit probes. No saved properties have been renamed, removed or repurposed.

## Stage 0 â€” audit

Base was main `8213a3f`. Unmodified Windows UE 5.9 build failed on an MSVC shadowing warning treated as an error in Engraver.cpp. The isolated rename to MeanPitch was committed separately (`fe52c1e`); it changes no engraving logic. The corrected baseline compiled.

Read the existing HUD/transport (`MainMenuWidget`), action table, toasts and empty state, `RecitalSettings`, `RecitalInterpretation`, `RecitalSound`, `RecitalSections`, `PdfReaderCard`, preset browser, `RollNumbersWidget`, sheet widget, rendered scene and cinematic controls, the launch/update workflow, and the sound host. The brief's ownership table maps controls to later UI surfaces; no production control was removed to make the kit. The code confirms full widget rebuilds on Refresh, the existing size-box/scale-box combinations, focus-disabled legacy controls and PlayerController input polling, default scroll behavior and separate HUD panels.

Nine baseline screenshots generated offscreen with the existing probes, without a user's actual library in view: empty, playback, settings, import/section, interpretation, sound, presets, Watch, and toasts. Captures are in ignored `Saved/Tests/InterfaceBaseline` (not published). A local read-only copy of two available saved metadata files is in ignored `Saved/Tests/InterfaceBaselineData`; no take was present in that source folder and no personal metadata was committed. `Instrument/Tests/marks.musicxml` is the local diagnostic playback fixture. The original checkout, running game, and Private remain untouched.

## Stage 1 â€” kit and approval gallery

- `UI/Kit/Tokens.h`: dark lacquer surfaces, copper string, accessible edge/foreground colors, high contrast, font/space/size/motion tokens. Hanken Grotesk regular/semibold instantiated from the pinned Google Fonts origin; fixed-width digits verified in make_fonts.py; headings/score names use the already shipped Source Serif 4; existing Fluent icons remain. License and packaging manifest updated. Old fonts stay while the old UI uses them.
- `Kit.h/.cpp`: persistent Slate component primitives, focusable button, state swatches, toggle, segment, editable field, numeric/string sliders (reset, keyboard and focus-wheel), chip, card, message, popover, tooltip, animated scroll container and interruptible reveal. String tracks and focus/selection marks are drawn in Slate. Pointer changes flow through bound value attributes and callbacks, not content rebuilds. Reduced/off movement are supported by the toolkit. Slider and room diagram allow keyboard interaction.
- `Gallery.cpp`: opt-in gallery with existing 3D keyboard beneath it; native list/tile virtualization, component states, original code-drawn room/listener drawing, synthetic thumbnail sample, bar/timeline concept. The bar is intentionally a prototype with example title/position and placeholder commands: wiring actual engine state, global input routing and responsive production layout are stage 2 work, not present in this checkpoint.
- `Instrument/InterfaceSound.h` / Host.cpp: five short shaped-noise feedback gestures plus quieter detent, no tones or sample assets; original `click` command remains compatible. `U n` selects or cancels sound. Master volume still applies. The game suppresses feedback during playback/recording and Quiet suppresses it while held and for two seconds after notes. Host suppresses feedback if a note starts in its audio block. The new gallery offers Off/Quiet/Full; persistence of new interface choices and full routing will be integrated in the later Settings stage. Private-data code and score/music engines are unchanged.
- Development gallery flags `-ProbeKit`, `-ProbeKitBottom`, `-ProbeKitContrast`, `-ProbeKitBar` operate on the real Slate widgets and actual game viewport. They do not select new UI in ordinary playing. `-ProbeKitBar` shows the visual concept over actual ribbons with the old bar removed only from that probe instance.

### Review commands

From the isolated project, with a Windows UnrealEditor Development build, run the diagnostic renders in the background (existing game unchanged):

```powershell
$engine = Join-Path $HOME 'Epic Games/UE_5.9/Engine/Binaries/Win64/UnrealEditor.exe'
$project = Join-Path $PWD 'Vision.uproject'
# Gallery:
Start-Process -WindowStyle Hidden $engine -ArgumentList ('"'+$project+'" -game -RenderOffscreen -PreviewFrame -ProbeKit -nosplash -nosound -unattended -NoMIDI -windowed -ResX=1920 -ResY=1080')
# Add -ProbeKitBottom for the lower half, -ProbeKitContrast for high contrast.
# Bar: add -ProbeKitBar -ProbeScore="<authorized local fixture>" -ProbePlayback -ProbeLook="(bSheet=False)" instead.
```

The game writes screenshots under Saved/Screenshots/WindowsEditor; captured review copies are ignored under Saved/Tests/LacquerKit. Users can inspect gallery interactively with `-ProbeKit` without RenderOffscreen after explicitly choosing to run it, but it is not yet the new production HUD.

### Verification and deferred work

The kit's Unreal automation tests `Vision.Interface.Kit.Tokens` and `Vision.Interface.Kit.Widgets` check contrast, minimum sizes, feedback policy, persistent component tree construction, focusability and reveal. Sound host test `Instrument/Tests/Volume.py` measures master-gain behavior and feedback against C4 velocity 64 using the real VST and host without opening playback hardware. Existing `Vision.*` and public release checks still apply.

The early kit is deliberately a design checkpoint. The production action/keyboard processor, full focus navigation and app-wide tooltip behavior (neighbor timing and keyboard-focus display), complete library metadata/search/undo, live binding and migration, all window sizes and 80â€“200% persistence, native screen-reader testing and full performance profiling belong to stages 2â€“6. Stage 1's gallery should be reviewed now for appearance, geometry, legibility, animation and sound. A compact layout and further accessibility validation remain necessary; never interpret static stills as evidence that every future workflow is wired or validated.

### Results at the checkpoint (2027-01-01)

- Windows UE 5.9 adaptive and final unity builds succeeded. Seven Vision automation tests passed, including both new kit tests (17 total matching automation tests, zero failures and warnings). All 15 release suites passed with one standalone PDF compiler-dependent test skipped; link checker passed.
- Real Windows PianoHost compiled against JUCE 8.0.6 and existing authorized local Felt bundle; --check and extended Volume.py passed. The six procedural feedback gestures were -31.03 to -43.63 dB peak relative to C4/64, below the -18 dB ceiling. No user sound playback or recording was started.
- Five actual GPU-rendered stills: gallery and lower components at 1920x1080, bar at 1920x1080 and 1280x720, high-contrast gallery at 1280x720. Internally, the screenshot pass caught and fixed two issues: a rounded-outline array self-reference assertion and a compact layout that shrank text. The revised 720p bar keeps the piece title legible by grouping Loop under Practice and Look/Watch under Shape in its mockup; the full routing of those popovers is stage 2. The keyboard remains visible and unobstructed. Review copies are in ignored Saved/Tests/LacquerKitApprovedReview.
- The stage 1 component gallery and bar are opt-in prototypes. Full interactive play testing, screen-reader/controller verification, per-control focus tooltip timing, true library thumbnails, search/data binding, production timings and the full size matrix remain future stages. Do not infer those results from these stills.
### Design revision from maintainer feedback (2027-01-01)

The first Lacquer still felt too much like a video-player toolbar: too many rectangular text buttons, prominent playback status and elapsed/total time, heavy item names, and the Hanken Grotesk font did not fit. Keep the underlying kit but change its visual language to a score-oriented piano workstation. Source Serif 4 Regular is now the working face for both controls and musical item names (its default digits have identical 500-unit advances); semibold is reserved for section headings, and music names always remain regular regardless of the heading flag. The Hanken trial assets can be removed with the other unused faces in the final stage rather than altering the old UI.

The revised bar is not a chain of buttons: quiet library glyph and score title, a small centered play/record and BPM control group, three labeled command dropdowns (Practice, Performance, View) with actual native menu previews, and the existing full-width string with bar count rather than elapsed video time. Smaller widths use the grouped More commands menu instead of squeezing text. The menus contain representative functions without invoking production actions: Stage 2 is still held for approval. Use `-ProbeKitBar -ProbeKitMenu=Performance` for a real expanded dropdown still over the notes. Revised capture copies are in ignored `Saved/Tests/LacquerRevision`.
**Stage 1 checkpoint:** the maintainer approved Stage 2 on 1 January. Do not merge or publish. Stage 2 starts below with the real bar, timeline, popovers, shared input and messages while old panels remain accessible.

### Approved typography correction
Settings button labels use Hanken Grotesk Regular, including the feedback segments; piece and library item names remain Source Serif 4 Regular. Settings section headings use Title Case. Uniform-grid segments size to the widest label so Quiet is not clipped by Off or Full; selection and busy states retain their outline and the copper string is inset. Verified in a native 1920x1080 gallery capture and a successful Windows editor build. Stage 2 approved by the maintainer.

## Stage 2 â€” Live workstation transport

The maintainer approved Stage 2 after the revised gallery. The final typography clarification is regular Hanken Grotesk for item names (including library rows and tiles) and settings controls, Source Serif 4 for section/place titles and other editorial typography. Settings headings are Title Case. Neither case nor font choice changes engraving or saved musical names.

The real HUD now mounts a native Slate transport on its existing UMG canvas. A local DPI scaler cancels the old viewport-size text shrink; transport width tiers use effective pixels, rather than the UMG canvas's scaled width. Play and record are centered between balanced left/right groups. The empty state and toast region compensate for viewport DPI too. The previous bar is kept collapsed for compatibility and is still the normal bar when launched with `-OldInterface`; existing legacy panels remain reachable from the new bar pending stages 3â€“5. The new bar updates its real piece title, playback state, BPM, practice prompt, bar counter, loop endpoints, MIDI selection, and score position; buttons call the existing action table and handlers. Wide layouts use Practice, Performance and View; narrow layouts group commands rather than shrink text. The tempo and practice popovers have directly bound sliders and toggles for their underlying values. The string uses a scrub lifecycle (including lost capture), supports Shift-drag and existing loop mute handles, commits an ordered bar-snapped range in performed visit order, and displays the hovered bar/time.

The new Slate event processor uses the existing action table, defers focused arrows to widgets, keeps Space for playback outside an editable field, dismisses menus before panels, and pairs computer-piano note on/off even if keyboard focus changes. Legacy controller polling is retained only for the old interface and offscreen controller-injection diagnostics. MIDI hardware remains on its existing path. The empty card, messages and tooltips get the Lacquer palette; the sheet and old panels use the reduced bar height. Actual import, library, drawer and settings panels continue to use their existing implementation pending their stages.

The Stage 2 smoke probe is `-RenderOffscreen -ProbeScore="<local authorized fixture>" -ProbeLacquerTransport`. The probe calls the native Play control and checks toggle/restore, seeking, loop validity and clear. `-ProbeLacquerMenu=Performance` opens the actual menu for review. The isolated Windows worktree is the only checkout changed; no user library or private files are required.

Limitations: the full piece card/library and search (including Ctrl+K/Ctrl+F), dedicated Style/Sound/Look/Watch drawers, Settings and fully persistent preferences/undo/redo remain stages 3â€“5. The old panels still use their legacy layouts; complete focus traversal, controller, NVDA, UI scale matrix, profiling and old-code deletion remain the later verification/finish stage. The synthetic probes do not establish physical MIDI or keyboard input behavior on every platform. No feature or parity claims should exceed the checks recorded below.

### Stage 2 verification

- Windows UE 5.9 Development Editor adaptive builds succeeded, including the final DPI/toolbar placement correction. The first native captures exposed unwanted UMG viewport shrink at 720p and a right-shifted play group; the final 1920×1080 and 1280×720 stills show equal-sized text/buttons, a centered play group and an unobstructed keyboard. The old interface produced its own successful 720p frame under `-OldInterface`.
- All seven project automation tests passed with zero project test warnings or errors. The broad automation search also matched other engine test names (48 total, 46 clean + 2 unrelated engine warnings, no failures). The game's real action table reported 43 valid actions. The native transport diagnostic passed all five checks: play/pause, restoration, seek, loop range and clear. This is not a physical hardware input test.
- All 15 public release suites passed with the installed Python 3.12/OpenCV environment; rerunning pdfpages with the existing pypdfium2 dependency removed its environment skip. One compiler-dependent score PDF test remains skipped. Link checker passed. No new dependencies or sample assets were installed.
- The revised library names are regular sans serif, and the corrected equal-width feedback segments passed a desired-size regression. The 720p practice popover opens with Loop at the top, using sans-serif controls and a scrollable body above the keyboard.


Final post-DPI exact automation search ("Vision.") succeeded: 17 tests, zero warnings and failures. Final silent runtime probes and gallery capture completed with exit code 0.
