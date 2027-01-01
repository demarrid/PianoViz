# What Vision is made of

Every part that is not Vision's own code: where it comes from and the licence it is under. `Tools/Release/shipped.txt` names each file of a package, and `Tools/Release/check_package.py` stops a release with a file that is not on that list. What was left out, and why, is in [docs/origins.md](docs/origins.md).

## In the game

Vision uses Unreal® Engine. Unreal® is a trademark or registered trademark of Epic Games, Inc. in the United States of America and elsewhere. Unreal® Engine, Copyright 1998 – 2027, Epic Games, Inc. All rights reserved.

| Part | What it is for | From | Licence |
| --- | --- | --- | --- |
| Unreal Engine 5.9 | The engine, with the libraries it brings | Epic Games | [Unreal Engine EULA](https://www.unrealengine.com/eula). Its own third-party notices: `Engine/Source/ThirdParty/Licenses` of the engine |
| Microsoft Visual C++ runtime, Microsoft Agility SDK (Direct3D 12) | Needed by the engine, copied beside the game by it | Microsoft | Microsoft's redistribution terms |
| Velopack 1.2.161 | Installing and updating | [velopack/velopack](https://github.com/velopack/velopack) | MIT |
| JUCE 8.0.6 | The sound program, `PianoHost.exe` and `Felt.vst3` | [juce-framework/JUCE](https://github.com/juce-framework/JUCE) | GNU AGPL 3.0. So is the whole sound program, whose source is in `Instrument/` |
| VST 3 SDK (inside JUCE) | How the two halves of the sound program talk | Steinberg Media Technologies | GNU GPL 3.0. VST is a trademark of Steinberg Media Technologies GmbH |
| VCSL, the Versilian Community Sample Library | Samples, CC0: the Steinway B grand in `Felt.bank` | [sgossner/VCSL](https://github.com/sgossner/VCSL/tree/7f9e4b50cf48d03092cbcb8091c77bc67cd81409) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| VSCO 2 Community Edition | Samples, CC0: strings, brass and woodwinds in `Felt.bank` | [sgossner/VSCO-2-CE](https://github.com/sgossner/VSCO-2-CE/tree/52ceb8232052f43e60090dbdccc6eff7d0252ac2) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| Bravura | Music symbols | [steinbergmedia/bravura](https://github.com/steinbergmedia/bravura) | SIL OFL 1.1, `Content/Fonts/Bravura-OFL.txt` |
| Source Serif 4 | Bar numbers, music theory, PDF titles | [adobe-fonts/source-serif](https://github.com/adobe-fonts/source-serif) | SIL OFL 1.1, `Content/Fonts/SourceSerif4-LICENSE.md` |
| Sorts Mill Goudy | Titles | Barry Schwartz, by way of [google/fonts](https://github.com/google/fonts/tree/main/ofl/sortsmillgoudy) | SIL OFL 1.1, `Content/Fonts/SortsMillGoudy-OFL.txt` |
| Hanken Grotesk (regular and semibold) | Lacquer UI kit controls | [google/fonts, pinned f799419](https://github.com/google/fonts/tree/f7994199ffbeca6b96a96d252c381ff08938dc1b/ofl/hankengrotesk) | SIL OFL 1.1, `Content/Fonts/HankenGrotesk-OFL.txt` |
| Jost* (two weights, with closer lines) | Controls | [indestructible-type/Jost](https://github.com/indestructible-type/Jost) | SIL OFL 1.1, `Content/Fonts/Jost-OFL.txt` |
| Tinos (the Latin part) | Words in the music | [googlefonts/tinos](https://github.com/googlefonts/tinos) | SIL OFL 1.1, `Content/Fonts/Tinos-OFL.txt` |
| Fluent UI System Icons (40 of them, as a font) | Icons | [microsoft/fluentui-system-icons](https://github.com/microsoft/fluentui-system-icons) | MIT, `Content/Fonts/VisionIcons-LICENSE.txt` |
| Copisteria 9d7583f, its code and two models | The accurate PDF reader finds notes with it | [kobimusic/copisteria](https://github.com/kobimusic/copisteria), Copyright 2026 KobiMusic | Apache 2.0, `Tools/PdfScores/Reader/LICENSE` and `NOTICE` |

The sound program and the recording matcher are described above and below. Made for Vision, and under [its own licence](LICENSE): the piano rooms (modelled and rendered in Blender by `Tools/Cinematic`), the piano sounds set by hand (`Content/Performance/Sounds`), the keys, materials and effects, and the icon.

## Downloaded only when a player asks

Vision fetches these from their own makers' addresses and never passes them on itself. `Launcher/Extras.txt` and `Launcher/Extras/*.lock` fix every address and checksum.

| Extra | Parts | Licence |
| --- | --- | --- |
| Basic PDF reader | [Audiveris 5.11.0](https://github.com/Audiveris/audiveris) with its Java runtime | GNU AGPL 3.0 |
| Accurate PDF reader | Python ([python-build-standalone](https://github.com/astral-sh/python-build-standalone)), [PyTorch](https://pytorch.org) with NVIDIA's CUDA libraries, NumPy, SciPy, Pillow, OpenCV, Numba, [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) with PDFium | PSF, BSD, BSD, BSD, MIT-CMU, Apache 2.0, BSD, Apache 2.0 or BSD. NVIDIA's libraries: the CUDA EULA |
| Recording matcher | Python, NumPy, SciPy, [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) with [FFmpeg](https://ffmpeg.org) | PSF, BSD, BSD, BSD. FFmpeg in that build: GNU GPL 3.0 |

## Used to make Vision, and not in it

Blender, CMake, Visual Studio, fontTools, Pillow, PyMuPDF (GNU AGPL 3.0, optional, for the maintainer's own checks) and the datasets named in [docs/origins.md](docs/origins.md).
