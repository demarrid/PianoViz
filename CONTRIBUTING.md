# Helping with Vision

Thank you. Reports of what went wrong are as useful as code.

## Report a problem

Open an [issue](https://github.com/demarrid/Vision/issues/new/choose). The form asks for what is needed. Please do not attach sheet music, recordings or videos that you have no right to share. The name of the piece and the page is enough.

## Change the code

1. [Build Vision](docs/building.md) on Windows.
2. Keep a change small, and put the tests and the text on the screen in the same change. [UI_TEXT.md](Source/Vision/UI/UI_TEXT.md) has the words Vision uses.
3. Run `python Tools/Release/run_tests.py`, and the checks in [docs/testing.md](docs/testing.md) that fit your change.
4. Open a pull request that says what a player will notice.

## What cannot go in

* Anything learned from recordings of performers, or cut from them. Vision ships nothing of the kind.
* Sheet music in a modern edition, commercial recordings, cover art, and fonts or samples that may not be given away.
* Anything without a known origin and licence. New parts need a row in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and in `Tools/Release/shipped.txt`.

Code you contribute is under the [MIT licence](LICENSE), and in `Instrument/` under the [GNU AGPL 3](Instrument/LICENSE).
