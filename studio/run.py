"""Entry point for the Godot desktop interface, independent of its working directory."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from axiom.__main__ import ERRORS, main

if __name__ == "__main__":
    try:
        main()
    except ERRORS as exc:
        sys.exit(f"axiom: {exc}")
