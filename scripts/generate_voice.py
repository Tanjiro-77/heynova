"""Batch-generate HeyNova voice clips (.wav) and manifest.json using Piper TTS."""

import argparse
import json
import wave
from pathlib import Path

from piper import PiperVoice


def get_wav_duration_ms(wav_path: Path) -> int:
    """Return the duration of a WAV file in milliseconds."""
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return round((frames / rate) * 1000)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate HeyNova voice clips with Piper TTS.")
    parser.add_argument(
        "--model",
        required=True,
        help="Path to the Piper .onnx voice model (e.g. en_US-lessac-medium.onnx).",
    )
    parser.add_argument(
        "--phrases",
        default=str(Path(__file__).parent / "phrases.json"),
        help="Path to phrases.json.",
    )
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parent.parent / "assets" / "voice"),
        help="Output directory for clips/ and manifest.json.",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    clips_dir = out_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    phrases: dict[str, dict[str, str]] = json.loads(Path(args.phrases).read_text(encoding="utf-8"))
    voice = PiperVoice.load(args.model)

    manifest: dict[str, dict[str, object]] = {"clips": {}}
    for clip_id, entry in phrases.items():
        wav_path = clips_dir / f"{clip_id}.wav"
        with wave.open(str(wav_path), "wb") as wf:
            voice.synthesize_wav(entry["text"], wf)

        manifest["clips"][clip_id] = {
            "cue": entry["cue"],
            "file": f"clips/{clip_id}.wav",
            "ms": get_wav_duration_ms(wav_path),
            "text": entry["text"],
        }
        print(f"Generated {wav_path.name} ({manifest['clips'][clip_id]['ms']} ms)")

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nDone! Wrote {len(manifest['clips'])} clips and {manifest_path}")


if __name__ == "__main__":
    main()
