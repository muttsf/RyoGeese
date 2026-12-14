"""CLI for the same local benchmark used by the Evoker window."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from augmentation.solo import main

if __name__ == "__main__":
    main()
