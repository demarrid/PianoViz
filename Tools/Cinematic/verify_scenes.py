"""Check each baked key and, with --shots, the UE diagnostic captures."""
from pathlib import Path
import argparse
import struct
import zlib
import numpy as np
from PIL import Image

parser = argparse.ArgumentParser(description=__doc__)
root = Path(__file__).resolve().parents[2]
parser.add_argument('--assets', type=Path, default=root/'Content/RecitalScenes')
parser.add_argument('--shots', type=Path)
args = parser.parse_args()
for i, name in enumerate(('StageGrand', 'HomeGrand', 'HomeUpright', 'GrandLibrary'), 1):
    data = (args.assets / (name + '.pvrender')).read_bytes()
    magic, n = struct.unpack_from('<4sI', data)
    raw = zlib.decompress(data[8:])
    assert magic == b'PV01' and len(raw) == n
    w, h = struct.unpack_from('<II', raw)
    cursor = 8 + 4*w*h
    assert w*9 == h*16
    with Image.open(args.assets / (name + '.png')) as thumb:
        assert thumb.size == (320, 180)
    rects = {}
    for pitch in range(21, 109):
        x,y,a,b = struct.unpack_from('<4i', raw, cursor)
        assert a>0 and b>0 and 0<=x<=w-a and 0<=y<=h-b
        rects[pitch] = (x,y,x+a,y+b)
        cursor += 16
        poses = np.frombuffer(raw, '<i2', a*b*6, cursor).reshape(2,b,a,3)
        cursor += a*b*12
        assert abs(poses).max()<=255
        assert all(np.count_nonzero(abs(pose)>35)>20 for pose in poses), (name, pitch)
        assert np.count_nonzero(poses[0]-poses[1])>20
    assert cursor == n
    print(name, '88 pitches, two moving poses each')
    if not args.shots:
        continue
    rest, held, released = [np.asarray(Image.open(args.shots / f'Recital_{i}_{frame}.png').convert('RGB'), dtype=int)
                            for frame in (45,118,240)]
    diff = abs(rest-held).max(axis=2)
    assert np.array_equal(rest, released), (name, 'stuck key or unstable background')
    sy,sx = diff.shape
    unexpected = diff.copy()
    for note in (39,55,60,61,76):
        x,y,r,d = rects[note]
        assert diff[y*sy//h:d*sy//h,x*sx//w:r*sx//w].max()>30, (name,note)
        unexpected[max(0,y*sy//h-2):d*sy//h+2, max(0,x*sx//w-2):r*sx//w+2]=0
    assert not unexpected.any(), (name, 'unexpected changes outside sounding keys')
    print(name, 'press and release passed')

