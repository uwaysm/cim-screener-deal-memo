"""Offline checks for the walkthrough, independent of Chromium and Piper."""

import json
from pathlib import Path
from types import ModuleType
import wave

import pytest

from cim_screener.export import pdf, workbook
from cim_screener.memo import Screen


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import record_demo

    monkeypatch.setattr(record_demo, "WORK", tmp_path)
    return record_demo


def test_walkthrough_matches_dental_sample(demo: ModuleType, deals: dict[str, Screen]) -> None:
    scenes = json.loads((demo.ROOT / "scripts/demo_narration.json").read_text())
    assert 7 <= len(scenes) <= 10
    assert [scenes[i]["action"] for i in (0, -1)] == ["title", "credits"]
    assert len({s["id"] for s in scenes}) == len(scenes)
    for scene in scenes:
        assert callable(getattr(demo.Walkthrough, scene["action"]))
        assert scene["narration"] and len(scene["caption"]) <= 65
    assert all(s["caption"] for s in scenes[1:-1])

    sample = deals["cim_dental_group"]
    assert sample.deal.number("revenue") == 9_900_000
    assert sample.deal.number("revenue_growth") == pytest.approx(-0.1)
    assert list(sample.deal.facts)[8] == "customer_concentration"
    customer = sample.deal.facts["customer_concentration"]
    assert (customer.value, customer.page) == (0.38, 1)
    assert len(sample.checks) == 6 and sum(c.status == "Pass" for c in sample.checks) == 2
    assert "25.0%" in sample.checks[4].reason
    assert len(sample.flags) == 7 and sample.recommendation == "Pass"
    assert any("sole licence holder" in f.evidence for f in sample.flags)


def test_download_preview(demo: ModuleType, deals: dict[str, Screen]) -> None:
    sample = deals["cim_dental_group"]
    memo = demo.WORK / "memo.pdf"
    sheet = demo.WORK / "screen.xlsx"
    memo.write_bytes(pdf(sample, "Check the contract renewal date."))
    sheet.write_bytes(workbook([sample]))
    card = demo.downloads_card(memo, sheet)
    assert "data:image/png;base64," in card
    assert "<td>2025</td><td>A$9,900,000</td><td>A$530,000</td>" in card


def test_frame_marker_and_caption_clock(demo: ModuleType) -> None:
    assert demo.marker_end(bytes([255, 80, 255, 78, 80, 81, 240])) == 6
    with pytest.raises(RuntimeError, match="marker"):
        demo.marker_end(bytes([80, 80, 230]))
    assert demo.ass_time(59.999) == "0:01:00.00"
    assert demo.ass_time(72.34) == "0:01:12.34"


def test_audio_matches_video_frames(demo: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand in for the two external programs with known-length audio."""
    def synthesise(command: list, **kwargs: object) -> None:
        folder = Path(command[command.index("-d") + 1])
        for index, _ in enumerate(str(kwargs["input"]).splitlines()):
            (folder / f"{index}.wav").touch()

    def convert(*args: object) -> None:
        with wave.open(str(args[-1]), "wb") as clip:
            clip.setparams((1, 2, 48000, 0, "NONE", ""))
            clip.writeframes(bytes(7 * 48000 * 2))

    monkeypatch.setattr(demo.subprocess, "run", synthesise)
    monkeypatch.setattr(demo, "duration", lambda _: 7)
    monkeypatch.setattr(demo, "ffmpeg", convert)
    scenes = demo.narrate("test")
    assert scenes[0]["start"] == 0 and scenes[0]["end"] == 7.8
    assert all(a["end"] == b["start"] for a, b in zip(scenes, scenes[1:]))
    with wave.open(str(demo.WORK / "voice.wav")) as track:
        assert track.getnframes() == round(scenes[-1]["end"] * 48000)
        assert track.getnframes() % (48000 // demo.FPS) == 0
