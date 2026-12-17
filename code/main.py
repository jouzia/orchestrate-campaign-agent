from pathlib import Path
from agent import run

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    rows = run(root)
    print(f'Wrote {len(rows)} plans to {root / "output.csv"}')