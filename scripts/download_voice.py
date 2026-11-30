"""Download the en_US-lessac-medium Piper voice model into models/."""

import urllib.request
from pathlib import Path

BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium"
FILES = ("en_US-lessac-medium.onnx", "en_US-lessac-medium.onnx.json")


def main() -> None:
    models_dir = Path(__file__).resolve().parent.parent / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    for name in FILES:
        dest = models_dir / name
        print(f"Downloading {name}...")
        urllib.request.urlretrieve(f"{BASE_URL}/{name}", dest)
        print(f"Saved {dest}")


if __name__ == "__main__":
    main()
