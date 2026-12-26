from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.validation.harness import run_validation


def main():
    p = argparse.ArgumentParser(description="Run local validation harness (Milestone 6). No model downloads. Real-media requires >=30GB free.")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--synthetic", action="store_true", help="Run synthetic fixture validation (no real footage).")
    g.add_argument("--source", help="Path to a user-provided local video file (real-media validation).")
    p.add_argument("--duration", type=int, default=24, help="Synthetic duration seconds (default 24).")
    p.add_argument("--preference", default="general", help="Clip preference profile.")
    p.add_argument("--label", default="", help="Optional run label.")
    p.add_argument("--confirm-real", action="store_true", help="Required for --source real-media runs.")
    args = p.parse_args()

    if args.source and not args.confirm_real:
        print("ERROR: Real-media validation requires --confirm-real. Ensure >=30GB free space and explicit approval.")
        sys.exit(2)

    report = run_validation(
        source_path=args.source,
        synthetic=bool(args.synthetic),
        synthetic_duration=args.duration,
        preference=args.preference,
        run_label=args.label,
    )
    print(json.dumps({
        "run_id": report.get("run_id"),
        "status": report.get("status"),
        "total_duration_s": report.get("total_duration_s"),
        "report": str(Path(report.get("settings", {}).get("storage_root", "")) / "validation_runs" / report.get("run_id", "") / "validation_report.md"),
        "error": report.get("error"),
    }, indent=2))
    sys.exit(0 if report.get("status") == "completed" else 1)


if __name__ == "__main__":
    main()
