<img src="docs/site/icon.png" alt="" width="72" align="left">

# Vision

**See, hear and practise piano music on your PC.** Plug in a digital piano, or open a score, and the notes fall onto a 3D keyboard with the sheet music above it.

> **Not ready to download yet.** The first version with an installer is being built and tested. Until then you can [build Vision yourself](docs/building.md).

<!-- Before the first release: put docs/images/playing.jpg here. See docs/images/README.md. -->
> *Picture to add: ribbons falling on the keys, with the sheet music above.*

Vision is free and is not sold.

## What you can do

* **Play live.** Connect a piano over USB. Notes rise from the keys as you play, and you can record a take and hear it back.
* **Open music.** MIDI and MusicXML files work right away, and PDF sheet music with an extra download.
* **Practise.** Slow down, repeat a passage, or let the music wait for the right notes in either hand.
* **Read along.** Real engraved notation follows the music, with chord names and Roman numerals if you like.
* **Listen.** An expressive performer shapes phrases, timing and pedal from the score. Change the piano, the room and the style.
* **Watch.** Four rendered rooms, or your own video behind the score.

## Install

There is no installer yet. When there is, it works like this:

1. Download the file that ends in `Setup.exe` from [Releases](https://github.com/demarrid/Vision/releases).
2. Open it. Windows may say **Windows protected your PC**, because Vision is free and has no paid signature. Choose **More info**, then **Run anyway**. To be sure of the file first, compare it with `SHA256SUMS.txt` on the same page.
3. Vision starts by itself, and is in the Start menu from then on. It needs no administrator.

**Update:** Vision tells you when a new version is ready. Press **Update and restart**. Your takes, sheets and settings stay.

**Remove:** uninstall it in Windows Settings. It asks whether to keep your saved work.

## What you need

| | |
| --- | --- |
| **Windows** | 10 or 11, 64-bit |
| **Processor** | Intel or AMD from about 2013 or later (with AVX2) |
| **Graphics card** | DirectX 12 with shader model 6.6. Ray tracing looks best and is not required |
| **Disk, memory** | Not measured yet |
| **Piano** | Any digital piano with USB MIDI, or the computer keyboard |

**Mac and Linux:** not yet. Nothing is offered for them until it has been installed and played on a real machine.

## First steps

1. Plug in your piano before you start Vision, and play a few notes.
2. Press **F2** and open a MIDI or MusicXML file, then press **Space**.
3. Press **P** to let the music wait for you, **I** for the style, **V** for the sound, and **F1** for every key.

The [player guide](docs/guide.md) has the rest, and [PDF sheet music](docs/pdf-import.md) its own page.

## If something goes wrong

* **No sound:** Vision plays through the device that Windows uses when it starts. Choose it in Windows, then start Vision again.
* **No piano found:** check the cable and that the piano is on, then press **Rescan**. Close other music programs, because some keep the piano to themselves.
* **Slow picture:** press **F6** for lighter lighting.
* **Anything else:** [tell us](https://github.com/demarrid/Vision/issues/new/choose). You need a free GitHub account.

## Your privacy

Vision has no accounts, no ads and no analytics. Your music stays on your PC. It asks GitHub for the list of versions once a day at most, and you can turn that off.

## Good to know

Nothing in Vision was learned from recordings of pianists. Its expressive playing comes from rules about the score.

## For developers

[Build from source](docs/building.md) · [Checks](docs/testing.md) · [Release](docs/releasing.md) · [Mac and Linux](docs/mac-linux.md) · [Rendering](Rendering.md) · [The sound program](Instrument/README.md) · [The PDF reader](Tools/PdfScores/Reader/README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [What is new](CHANGELOG.md)

## Credits and licences

Vision's own code is under the [MIT licence](LICENSE). The sound program in `Instrument/` is under the [GNU AGPL 3](Instrument/LICENSE). The packaged game also has [terms for players](PLAYER_LICENSE.txt), because it holds Unreal Engine.

The grand piano was sampled by [Versilian Studios](https://github.com/sgossner/VCSL). PDF reading builds on [Copisteria](https://github.com/kobimusic/copisteria) by KobiMusic and on [Audiveris](https://github.com/Audiveris/audiveris). Music is set in [Bravura](https://github.com/steinbergmedia/bravura). [Everything Vision is made of](THIRD_PARTY_NOTICES.md), and [where it comes from](docs/origins.md).

Vision uses Unreal® Engine. Unreal® is a trademark or registered trademark of Epic Games, Inc. in the United States of America and elsewhere.
