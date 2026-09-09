from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from analyze_firmware_corpus import analyze, sharc_boot_stream  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


def test_complete_pinned_corpus_classification() -> None:
    result = analyze(ROOT / "evidence/derived/versions")
    assert result["image_count"] == 10
    assert result["image_ids"] == list(range(10))
    assert all(not hits for hits in result["resident_literal_hits"].values())

    images = result["images"]
    assert [image["structure"]["format"] for image in images] == [
        "line6-arm-loader",
        "line6-arm-loader",
        "line6-arm-loader",
        "line6-arm-loader",
        "adsp-21489-binary-loader",
        "line6-model-descriptor-bundle",
        "line6-model-numeric-bundle",
        "line6-model-descriptor-bundle",
        "line6-model-numeric-bundle",
        "line6-factory-preset-bank",
    ]
    assert images[5]["structure"]["model_count"] == 351
    assert images[6]["structure"]["model_count"] == 351
    assert images[9]["structure"]["record_count"] == 128
    assert images[9]["structure"]["named_records"] == 104


def test_sharc_image_has_one_complete_stream_and_final_ivt() -> None:
    data = (
        ROOT / "evidence/derived/versions/2.61.00/l6ia/image-04-decoded.bin"
    ).read_bytes()
    result = sharc_boot_stream(data)
    assert [len(stream["blocks"]) for stream in result["streams"]] == [85]
    assert result["parsed_end"] == 0x290c8
    assert result["final_init_tail_bytes"] == 0x600
    assert result["final_init_tail_is_256x48"] is True
