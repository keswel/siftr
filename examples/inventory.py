"""Preview the built-in Inventory plugin with the adjacent CSV file."""

from pathlib import Path

from siftr.example import main

if __name__ == "__main__":
    main([str(Path(__file__).with_suffix(".csv"))])
