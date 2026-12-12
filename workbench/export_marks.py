"""Shows how many marks you have and the failure types you found.  python -m workbench.export_marks"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from workbench import marks_io

if __name__ == "__main__":
    rows = marks_io.load()
    marks = marks_io.latest_marks(rows)
    print(f"{len(marks)} cases marked, {sum(marks.values())} good, {len(marks) - sum(marks.values())} bad (goal: 100)")
    for k, v in marks_io.tag_counts(rows).items():
        print(f"  {k}: {v}")
