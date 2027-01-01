# Keyboard shortcuts

[Player guide](guide.md)

Press **F1** in Vision for the same list.

Every key lives in one table, `Source/Vision/UI/VisionActions.cpp`. The Shortcuts page (F1) and every tooltip are written from it, and a check at startup reports two commands on one key or a command on a letter of the computer piano. With a panel open, only Esc, Space, F1, the panel keys, Ctrl+S and that panel's own keys act, and the computer piano is silent.

| Key | Action | Where |
| --- | --- | --- |
| Space | Play or pause | Also with a panel open, not while recording |
| Left arrow, Right arrow | Back or forward 5 seconds | During playback |
| Home | Go to the beginning | During playback |
| Down arrow, Up arrow | Slower or faster (speed in playback, grid tempo live) | |
| B | Switch between As written and Expressive | |
| P | Change guided practice: Off, Both hands, Left, Right | |
| Backspace | Return to live playing | |
| [ and ] | Mark where the loop starts and ends. Setting the end turns the loop on | |
| R, \ | Turn the loop on or off, clear the loop | |
| N | Show or hide the sheet music | Outside cinematic mode |
| N | Show or hide the moving line | In cinematic mode |
| M | Change how notes are shown: Always shown, Appear when played, Faded, then lit | |
| Z, X | Computer piano: octave down or up | |
| 1 to 6 | Apply a built-in preset, with Undo | With no panel open |
| Ctrl+Z | Undo the last preset or reset | Also in Settings |
| Shift+H | Cycle the eight music theory combinations (numerals, chord symbols, rhythm) | While the sheet music is shown, not while recording |
| F1 | Keyboard shortcuts | Also with a panel open |
| F2 or Ctrl+O | Open a file | |
| F3 | Score library: saved scores and passages | Also with a panel open |
| F4 | Record a take, or finish it | |
| Ctrl+S | Save the take as MIDI and save settings | Also with a panel open |
| F5 | Presets | Also with a panel open |
| F6, F7 | Change the lighting, perspective sky view | |
| F8 | Settings | Also with a panel open |
| F9 | Cinematic mode | |
| I, V | Interpretation panel, Sound panel | Also with a panel open |
| Q | Compare the sound: yours, Neutral, the recording | Also in the Sound panel |
| C | Swap the two interpretations being compared | Also in the Interpretation panel |
| Page Up, Page Down | Previous or next piece of a collection | Also in the Interpretation panel |
| Esc | Close the panel, or leave cinematic mode, or dismiss a message | |

The computer piano plays A S D F G H J K L (white keys) and W E T Y U O (black keys) while **Play with computer keys** is on and no panel is open. A letter held with Ctrl, Alt or Shift is a command, never a note.

Click the play icon to start and the pause icon to hold the current position. Hover over a control for its shortcut. Drag the timeline to any point, or click a place in the sheet music to play from there: the cursor turns into a hand and a faint line shows where you would land. In playback the transport shows the speed as a share of the written tempo, in steps of 5% from 25% to 200%, with the resulting tempo under it; the round arrow beside it goes back to 100%. In live mode the same buttons set the grid tempo of the measure lines. Every key and button says what it did in a short message under the transport.

Choose **As written** or **Expressive** in the top bar. The first time you use Vision, scores open in Expressive, and MIDI files and recordings open as written. Clicking either option saves your preference for future imports and sessions. You can switch while paused or playing. The transport stays on the same musical beat at the same speed. Recording and matching to a video lock the choice until you finish recording or clear the match.

* **As written** sends original MIDI or recorded timings, velocities and pedals to Felt. A printed score follows its written rhythm and explicit tempo changes, plays its repeats, and sounds trills, turns, mordents and tremolos in even note values.
* **Expressive** plays the way you choose under **Interpretation**, shaped by rules about the score and not by recordings of pianists. The falling notes and sheet highlights follow that performance, including individual attacks in trills and tremolos. The staff rounds rhythms for readability.
* Live playing and recording always use direct input. Switching playback leaves the original take intact.

Hand colors come from the staves of a MusicXML or PDF score. In a MIDI file they come from track names such as "Left hand", or from two keyboard tracks. When a note has no hand assignment, the keyboard split determines its hand. Choose Pitch for a separate colour per note name.

The music font is [Bravura](https://github.com/steinbergmedia/bravura), under the SIL Open Font License in `Content/Fonts/Bravura-OFL.txt`.
