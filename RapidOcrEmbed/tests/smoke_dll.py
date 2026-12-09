"""Load a freshly built DLL and exercise its embedded OCR/table models."""
import ctypes as c
from pathlib import Path
import re
import sys


class OcrParam(c.Structure):
    _fields_ = [("padding", c.c_int), ("maxSideLen", c.c_int),
                ("boxScoreThresh", c.c_float), ("boxThresh", c.c_float),
                ("unClipRatio", c.c_float), ("doAngle", c.c_int)]


def main():
    root = Path(__file__).resolve().parents[1]
    dll_path = Path(sys.argv[1]).resolve()
    if len(sys.argv) > 2:
        assert dll_path.name.encode("ascii") + b"\0" in Path(sys.argv[2]).read_bytes(), \
            "Import library does not reference the packaged DLL filename"
    dll = c.CDLL(str(dll_path))
    header = (root / "include" / "OcrLiteCApi.h").read_text(encoding="utf-8")
    exports = set(re.findall(r"\b(Ocr\w+)\s*\(", header))
    for name in exports:
        getattr(dll, name)

    dll.OcrInitEmbedded.argtypes = [c.c_int]
    dll.OcrInitEmbedded.restype = c.c_void_p
    dll.OcrDestroy.argtypes = [c.c_void_p]
    dll.OcrDestroy.restype = None
    for name in ("OcrDetectMem", "OcrDetectTableMem"):
        func = getattr(dll, name)
        func.argtypes = [c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam)]
        func.restype = c.c_byte
    for name in ("OcrGetLen", "OcrGetTableLen"):
        getattr(dll, name).argtypes = [c.c_void_p]
        getattr(dll, name).restype = c.c_int
    for name in ("OcrGetResult", "OcrGetTableResult"):
        getattr(dll, name).argtypes = [c.c_void_p, c.c_char_p, c.c_int]
        getattr(dll, name).restype = c.c_int
    for name in ("OcrGetResultMem", "OcrGetTableResultMem"):
        getattr(dll, name).argtypes = [c.c_void_p, c.POINTER(c.c_void_p)]
        getattr(dll, name).restype = c.c_int
    dll.OcrFreeResult.argtypes = [c.c_void_p]
    dll.OcrFreeResult.restype = None
    dll.OcrFreeResult(None)

    retained = []

    def check_allocated(name, expected):
        getter = getattr(dll, name)
        assert getter(handle, None) == 0
        pointer = c.c_void_p(0x1234)
        assert getter(None, c.byref(pointer)) == 0
        assert pointer.value is None
        for _ in range(256):
            pointer = c.c_void_p()
            try:
                assert getter(handle, c.byref(pointer)) == len(expected)
                assert pointer.value, "Even an empty result must own a NUL terminator"
                assert c.string_at(pointer) == expected
            finally:
                dll.OcrFreeResult(pointer)
        pointer = c.c_void_p()
        length = getter(handle, c.byref(pointer))
        retained.append((pointer, expected))
        assert length == len(expected) and pointer.value

    handle = dll.OcrInitEmbedded(2)
    assert handle, "Embedded model initialization failed"
    try:
        check_allocated("OcrGetResultMem", b"")
        check_allocated("OcrGetTableResultMem", b"")
        data = (root / "测试" / "1.jpg").read_bytes()
        param = OcrParam(50, 1024, 0.6, 0.3, 2.0, 1)
        assert dll.OcrDetectMem(handle, data, len(data), c.byref(param)), "OCR failed"
        length = dll.OcrGetLen(handle)
        assert length > 1, "OCR returned no text"
        text = c.create_string_buffer(length + 1)
        assert dll.OcrGetResult(handle, text, len(text)) > 0
        assert "你好" in text.value.decode("utf-8"), "Expected Chinese fixture text was not recognized"
        print(f"OCR result: {text.value.decode('utf-8')}")
        check_allocated("OcrGetResultMem", text.value)

        data = (root / "测试" / "333.jpg").read_bytes()
        assert dll.OcrDetectTableMem(handle, data, len(data), c.byref(param)), "Table inference failed"
        length = dll.OcrGetTableLen(handle)
        assert length > 1, "Table inference returned no HTML"
        html = c.create_string_buffer(length + 1)
        assert dll.OcrGetTableResult(handle, html, len(html)) > 0
        assert "<table" in html.value.decode("utf-8").lower(), "Invalid table HTML"
        check_allocated("OcrGetTableResultMem", html.value)
    finally:
        dll.OcrDestroy(handle)
        try:
            for pointer, expected in retained:
                assert c.string_at(pointer) == expected, "Results must outlive their OCR handle"
        finally:
            for pointer, _ in retained:
                dll.OcrFreeResult(pointer)
    print(f"PASS: {dll_path.name}, {len(exports)} exports, embedded OCR and table inference")


if __name__ == "__main__":
    main()
