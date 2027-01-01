"""The names of the recordings that were studied. They belong to the maintainer's private files and are not in the repository.

Tools/Private/Keep-Private.ps1 keeps the last versions of sounds.py and ship.py that held the names, in Private/Tools/Performance.
The two lists are read from there as plain values. Without those files there are no recordings, and the rest of this folder still works."""
import ast, os
from pathlib import Path

PRIVATE = Path(os.environ.get('VISION_PRIVATE') or Path(__file__).resolve().parents[2]/'Private')


def table(script, name):
    """A dict(...) of strings that a kept script assigns to this name."""
    path = PRIVATE/'Tools/Performance'/script
    if not path.exists():
        return {}
    for node in ast.parse(path.read_text('utf8')).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets) and isinstance(node.value, ast.Call):
            return {k.arg: ast.literal_eval(k.value) for k in node.value.keywords}
    return {}


PIECES = table('sounds.py', 'PIECES')                  # file name without its ending: the piece, in full
SHORT = table('ship.py', 'SHORT')                      # and as it stands beside a name


def of(piece, which=0):
    """The recording of a piece, such as op10no4. With -1 the last of several."""
    found = [k for k in PIECES if k.startswith(piece) and not k[len(piece):][:1].isdigit()]
    if not found:
        raise SystemExit(f'No recording of {piece} is known here. See Tools/Performance/recordings.py.')
    return found[which]
