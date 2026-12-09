"""Windows DLL lifecycle regression: python dll_lifetime.py path/to/library.dll."""
import ctypes as c
from pathlib import Path
import shutil
import sys
import tempfile


class MemoryCounters(c.Structure):
    _fields_ = [("cb", c.c_ulong), ("PageFaultCount", c.c_ulong)] + [
        (name, c.c_size_t) for name in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
            "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
            "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]


def main():
    dll = c.CDLL(str(Path(sys.argv[1]).resolve()))
    query = c.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query.argtypes = [c.c_void_p, c.POINTER(MemoryCounters), c.c_ulong]
    query.restype = c.c_int

    def private_bytes():
        counters = MemoryCounters()
        counters.cb = c.sizeof(counters)
        if not query(c.c_void_p(-1), c.byref(counters), counters.cb):
            raise c.WinError(c.get_last_error())
        return counters.PrivateUsage

    def check_cycles(name, cycle):
        for _ in range(3):
            cycle()
        start = private_bytes()
        for _ in range(8):
            cycle()
        growth = private_bytes() - start
        print(f"{name}: private memory growth over 8 cycles = {growth / 2**20:.2f} MiB", flush=True)
        # Allow allocator caches, but catch the old 7.4 MiB model leak on every cycle.
        assert growth < 32 * 2**20, f"{name}: sustained resource growth"

    dll.OcrDestroy.argtypes = [c.c_void_p]
    dll.OcrDestroy.restype = None
    for name in ("OcrInitEmbedded", "OcrInitTableEmbedded"):
        init = getattr(dll, name)
        init.argtypes = [c.c_int]
        init.restype = c.c_void_p

        def cycle():
            handle = init(2)
            assert handle, f"{name}: initialization failed"
            dll.OcrDestroy(handle)

        check_cycles(name, cycle)

    dll.OcrInitTable.argtypes = [c.c_char_p, c.c_char_p, c.c_int]
    dll.OcrInitTable.restype = c.c_byte
    models = Path(__file__).resolve().parents[1] / "模型转二进制" / "models"
    with tempfile.TemporaryDirectory() as temp:
        # The legacy dictionary loader uses the Windows ANSI filesystem API.
        model, dictionary = Path(temp) / "table.onnx", Path(temp) / "table.txt"
        shutil.copyfile(models / "SLANet_plus_onnx" / "SLANet_plus.onnx", model)
        shutil.copyfile(models / "slanet_keys.txt", dictionary)
        model_arg, dict_arg = str(model).encode("utf-8"), str(dictionary).encode("mbcs")

        def cycle():
            assert dll.OcrInitTable(model_arg, dict_arg, 2), "Legacy table model load failed"

        check_cycles("OcrInitTable", cycle)
        assert not dll.OcrInitTable(b"missing-table-model.onnx", dict_arg, 2)
        assert not dll.OcrInitTable(None, dict_arg, 2)
        assert not dll.OcrInitTable(model_arg, None, 2)
    print("PASS: embedded and legacy model lifetimes")


if __name__ == "__main__":
    main()
