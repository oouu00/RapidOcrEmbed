"""Regression checks for build failures that must fail CI."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import download_models


class BuildTests(unittest.TestCase):
    def test_converter_failure_never_embeds_onnx_or_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"onnx")

            def fail(cmd, **kwargs):
                Path(cmd[cmd.index("--MNNModel") + 1]).write_bytes(b"incomplete")
                raise subprocess.CalledProcessError(1, cmd)

            with patch.object(build.subprocess, "run", side_effect=fail):
                with self.assertRaises(subprocess.CalledProcessError):
                    build.convert_to_mnn(str(model), "converter")
            self.assertFalse(model.with_suffix(".mnn").exists())

    def test_converter_must_produce_nonempty_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"onnx")
            with patch.object(build.subprocess, "run"):
                with self.assertRaises(RuntimeError):
                    build.convert_to_mnn(str(model), "converter")

    def test_failed_build_returns_nonzero(self):
        with patch.object(sys, "argv", ["build.py", "small"]), \
             patch.object(build.os.path, "exists", return_value=True), \
             patch.object(build.os, "listdir", return_value=[]), \
             patch.object(build, "find_mnn_converter", return_value="converter"), \
             patch.object(build, "build_version", return_value=False):
            self.assertEqual(build.main(), 1)

    def test_missing_models_do_not_delete_existing_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            headers = root / "headers"
            headers.mkdir()
            header = headers / "model_det.h"
            header.write_text("keep")
            with self.assertRaises(FileNotFoundError):
                build.generate_embedded_models("small", root / "missing", headers)
            self.assertEqual(header.read_text(), "keep")

    def test_failed_download_keeps_previous_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"previous model")
            with patch.object(download_models, "urlretrieve", side_effect=OSError("offline")), \
                 patch.object(download_models.time, "sleep"):
                with self.assertRaises(OSError):
                    download_models.download("https://example.invalid/model", model)
            self.assertEqual(model.read_bytes(), b"previous model")
            self.assertFalse(model.with_suffix(".onnx.part").exists())


if __name__ == "__main__":
    unittest.main()
