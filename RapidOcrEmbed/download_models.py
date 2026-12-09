"""Download the pinned ONNX models used by the small/medium CI builds."""
import argparse
from pathlib import Path
import time
from urllib.request import urlretrieve

from build import MODEL_VERSIONS, CLS_MODEL, IMG_ORI_MODEL, TABLE_MODEL, TABLE_CONFIG


REVISIONS = {
    "PP-OCRv6_small_det_onnx": "28fe5895c24fd108c19eb3e8479f4ab385fbfc62",
    "PP-OCRv6_small_rec_onnx": "b8f84f0b80c529de40b4fbb3544b84fa7233a513",
    "PP-OCRv6_medium_det_onnx": "61323801669c338b7891481ec7bac61ce31b576a",
    "PP-OCRv6_medium_rec_onnx": "50c7eacafc52fa7bcf4194e8cd08e46f8558504b",
    "PP-LCNet_x1_0_textline_ori_onnx": "7fdcf3cf7061163eda7183b224aa334bd33068f7",
    "SLANet_plus_onnx": "7dbe640e127602bf506815e822c09758de73c482",
}


def download(url, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    for attempt in range(3):
        try:
            print(f"Downloading {destination.name}", flush=True)
            urlretrieve(url, partial)
            if partial.stat().st_size == 0:
                raise ValueError(f"Empty model download: {url}")
            partial.replace(destination)
            return
        except Exception:
            partial.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("small", "medium"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent / "模型转二进制" / "models"
    config = MODEL_VERSIONS[args.variant]
    files = [(Path(config[k]).parent.name, "inference.onnx", config[k]) for k in ("det", "rec")]
    files += [
        (Path(config["rec"]).parent.name, "inference.yml", config["rec_config"]),
        ("PP-LCNet_x1_0_textline_ori_onnx", "inference.onnx", CLS_MODEL),
        ("SLANet_plus_onnx", "inference.onnx", TABLE_MODEL),
        ("SLANet_plus_onnx", "inference.yml", TABLE_CONFIG),
    ]
    for model, filename, relative_path in files:
        url = f"https://huggingface.co/PaddlePaddle/{model}/resolve/{REVISIONS[model]}/{filename}"
        download(url, root / relative_path)
    download(
        "https://huggingface.co/SWHL/RapidOCR/resolve/1cfba2e90fc938db55889873735088de210cc173/"
        "PP-OCRv3/ch_ppocr_mobile_v2.0_cls_train.onnx",
        root / IMG_ORI_MODEL,
    )


if __name__ == "__main__":
    main()
