# Words on the screen

One name for each thing, used by the header, the transport, Settings, the panels, tooltips, toasts and the
Shortcuts page. When you add or change a label, use the word here. When you need a new word, add it here first.

Key text in tooltips and hints always comes from `VisionActions` in one format: `Open a file (F2 or Ctrl+O)`.
Never type a key into a label by hand.

## Modes

| Say | Not | Meaning |
| --- | --- | --- |
| Live | LIVE, live piano | You play; notes fall from your piano or the computer keys. |
| Playback | PLAYBACK | The open score or take plays. |
| Record, Finish take | F4 icon, RECORDING | Record a take; the same button finishes it. |
| Practice, guided practice | PRACTICE, Wait for notes (as a mode) | Playback waits until you play the marked notes. Shown as "Playback + Practice". |
| Waiting for you: C4 E4 | Play   C4   E4 | The notes guided practice waits for. |

## Playing style

| Say | Technical name, in tooltips only | Meaning |
| --- | --- | --- |
| As written | Straight | The timing and touch in the file, or the written rhythm. |
| Expressive | ML | Phrasing, timing, touch and pedal worked out from the score. Shaped in Interpretation. |

## Notes on the sheet

One order everywhere, and `M` goes round in the same order:

1. **Always shown**: every note is printed. The optional moving line marks playback. (Was "Follow line", "printed".)
2. **Appear when played**: a note appears when it is struck. (Was "Reveal on strike".)
3. **Faded, then lit**: notes wait faded and stay lit when struck, until a repeat comes back to them.

Both sheet views use the same saved `ScoreNotes` (0 appear, 1 faded, 2 always), moving line,
paper/overlay theme, staff size, layout, played-note colour, and faded note strength. The old
strip fields are migrated from studio version 1. A non-default old cinematic choice wins when
the two views disagreed; otherwise the strip choice is retained. The shared controls are visible
under Sheet music and Cinematic, while attack glow and full glow apply only to cinema.

Music theory with the sheet: independently select **Numerals**, **Chord symbols**, **Rhythm**; deselect all for Off. Shift+H cycles every combination.
Say "Music theory", not "analysis" or "harmony layer", on the screen. The saved value is `Analysis`, a bitmask (1, 2, 4).

| Say | Not |
| --- | --- |
| Sheet music, the sheet | score strip, notation |
| Moving line | position line, follow line |
| Sheet shown, Sheet hidden | a Jade or Mist icon |

## Files

| Say | Not | Meaning |
| --- | --- | --- |
| Sheets | Sections, virtual sheets, saved passages, Sheets and saved passages | A piece or passage marked off in a file and saved to open again. |
| Take | performance, Recorded performance | What you recorded. |
| Open | Import (for scores) | Open a PDF, MIDI or MusicXML file. |
| Accurate reader (Clock) | Clock | Reads a PDF with the graphics card. |
| Basic reader (Audiveris) | Audiveris | Reads a PDF without the graphics card, less accurately. |
| Follow a recording | Match performance, MATCHED | The notes follow the timing of a recording of this piece. |

## Scope

| Say | Not |
| --- | --- |
| All music | Everywhere |
| This piece | This piece only, This score, the title of the piece as a button |
| This sheet | This section |

## Going back and deleting

| Say | Not |
| --- | --- |
| Undo changes | Reset to preset, Back to the preset, Undo my changes, Back to where it was |
| Undo changes to this control | the same, per control |
| Undo (Ctrl+Z), after a preset or a reset | nothing |
| Reset all look settings, then Reset? Press again | Reset preset settings, Confirm reset |
| Delete, then Delete? Press again | Delete it?, Confirm delete, Press again to delete |

## Saved things

Presets, Interpretation styles and Sounds use the same verbs: **Apply** (choose it), **Save as**, **Rename**,
**Delete**, **Undo changes**, and the star for **Favourite** where there is one.

## Sound and input

| Say | Not |
| --- | --- |
| Sound: Felt piano | FELT / VST3 |
| Sound: recording | MEDIA SOUND |
| Sound off | AUDIO OFF |
| No piano found, Choose your piano, Piano connected, no notes yet, Piano connected | NO INPUT, MIDI IN, NOTE IN |
| Speed 100% (tempo 120) | 120 BPM 100% |
| Grid tempo 120 | 120 BPM (in live mode) |

## Interpretation from recordings (only in a build with the private experiments)

| Say | Not |
| --- | --- |
| How much of this recording to use | Share in the performance |
| Borrow this pianist's style | Borrow the manner |

## Brand

**Vision** everywhere. Not PianoViz.

## Settings pages

Playback, Sheet music, Piano roll, Keyboard, Presets, Light & effects, Cinematic, Hands & takes, Shortcuts, Updates & extras.
"Hands & takes" was "Sound & saving": the piano's sound is in the Sound panel (V).

## Updates and extras

| Say | Not |
| --- | --- |
| Vision 1.1 is ready | New version available, Update available! |
| Update and restart, Later | Install now, Remind me, Skip |
| Check for updates | Refresh, Sync |
| Extras | Plug-ins, Components, Dependencies |
| Get, Cancel, Try again, Remove | Download, Abort, Retry, Uninstall |
| Your saved work | User data, Profile |

## Units

- Times in seconds ("2.5 s"), not milliseconds, unless the value is below a second and needs precision.
- Pitches as note names ("C4"), with the MIDI number in the tooltip.
- Velocity as "of 127".

## Hover hints

Use `Recital::Tip(FText)` or `Recital::Tip(TAttribute<FText>)` for Slate (`.ToolTip` / `SetToolTip`),
and `Recital::SetTip(Widget, Text)` for UMG. Both share the same dark, rounded card, thin border,
14-point interface text, comfortable padding and 340-unit wrap limit. Long paths are allowed
to wrap within words. The standard native tooltip window controls placement and timing
(0.15 s delay), adapts to the application UI scale and never consumes pointer input.
Empty hints are suppressed. A changing HUD hint reuses its card rather than replacing the
visible popup each frame. Keep the words and shortcut formatting from `VisionActions`.

Automated coverage: `Vision.UI.Tooltips.ContentAndLifetime` checks static and bound hint
visibility, the non-interactive native popup, and UMG text updates, reuse and clearing.
