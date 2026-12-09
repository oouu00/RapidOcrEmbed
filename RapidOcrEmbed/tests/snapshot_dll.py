"""Record deterministic OCR outputs for comparison on the same machine.

Run each DLL in its own process: python snapshot_dll.py library.dll output.json.
Compare JSON files; timing fields are deliberately excluded.
"""
import ctypes as c
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[1]
from smoke_dll import OcrParam

d = c.CDLL(str(Path(sys.argv[1]).resolve()))
def bind(name, result, *args):
    f = getattr(d, name)
    f.restype, f.argtypes = result, args
    return f

destroy = bind('OcrDestroy', None, c.c_void_p)
init = bind('OcrInitEmbedded', c.c_void_p, c.c_int)

detect = bind('OcrDetectMemEx', c.c_int, c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam))
table = bind('OcrDetectTableMem', c.c_byte, c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam))
bind('OcrSetTableMode', None, c.c_void_p, c.c_int)
bind('OcrGetBlockText', c.c_int, c.c_void_p, c.c_int, c.c_char_p, c.c_int)
bind('OcrGetBlockBox', c.c_int, c.c_void_p, c.c_int, c.POINTER(c.c_int))
bind('OcrGetBlockCharScores', c.c_int, c.c_void_p, c.c_int, c.POINTER(c.c_float), c.c_int)
bind('OcrGetTableStructureScore', c.c_float, c.c_void_p)
bind('OcrGetTableCellCount', c.c_int, c.c_void_p)
bind('OcrGetTableCell', c.c_int, c.c_void_p, c.c_int, *([c.POINTER(c.c_int)] * 4))
for name in ('OcrGetBlockScore', 'OcrGetBlockAngleScore'):
    bind(name, c.c_float, c.c_void_p, c.c_int)
bind('OcrGetBlockAngle', c.c_int, c.c_void_p, c.c_int)
for name in ('OcrGetResult', 'OcrGetTableResult', 'OcrGetTableOcrText'):
    bind(name, c.c_int, c.c_void_p, c.c_char_p, c.c_int)
h = init(2)
assert h
def text(name, *extra):
    f = getattr(d, name)
    n = f(h, *extra, None, 0)
    b = c.create_string_buffer(n + 1)
    assert f(h, *extra, b, len(b)) == n
    return b.value.decode('utf-8')
result = {}
try:
    for fixture in ('1.jpg', '333.jpg', '444.jpg', '正常.jpg', '而.jpg'):
        data = (root / '测试' / fixture).read_bytes()
        for angle in (0, 1):
            p = OcrParam(50, 1024, 0.6, 0.3, 2.0, angle)
            count = detect(h, data, len(data), c.byref(p))
            assert count > 0, f"No text blocks for {fixture}, angle={angle}"
            blocks = []
            for i in range(count):
                box = (c.c_int * 8)()
                assert d.OcrGetBlockBox(h, i, box) == 8
                scores = (c.c_float * 4096)()
                n = d.OcrGetBlockCharScores(h, i, scores, len(scores))
                blocks.append([text('OcrGetBlockText', i), list(box), d.OcrGetBlockScore(h, i),
                               d.OcrGetBlockAngle(h, i), d.OcrGetBlockAngleScore(h, i), list(scores[:n])])
            result[f'{fixture}/{angle}'] = [text('OcrGetResult'), blocks]
    for fixture in ('333.jpg', '444.jpg'):
        data = (root / '测试' / fixture).read_bytes()
        for mode in (0, 1):
            d.OcrSetTableMode(h, mode)
            assert table(h, data, len(data), c.byref(p))
            cells = []
            for i in range(d.OcrGetTableCellCount(h)):
                coords = [c.c_int() for _ in range(4)]
                assert d.OcrGetTableCell(h, i, *[c.byref(x) for x in coords])
                cells.append([x.value for x in coords])
            result[f'{fixture}/table/{mode}'] = [text('OcrGetTableResult'), text('OcrGetTableOcrText'),
                                                d.OcrGetTableStructureScore(h), cells]
finally:
    destroy(h)
Path(sys.argv[2]).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
