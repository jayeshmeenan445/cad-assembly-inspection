#!/usr/bin/env python3
"""Run the CAD/photo check from a folder of input files."""
from pathlib import Path
import argparse
import subprocess
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Create one annotated PNG from a real photo and CAD mask.")
    parser.add_argument("--data-dir", default="/home/user/uploads", help="Folder containing this case's input files")
    parser.add_argument("--real", default="BG_00.png", help="Real photo filename")
    parser.add_argument("--reference", help="Optional complete reference photo filename")
    parser.add_argument("--cad", default="FG_00.png", help="CAD render filename")
    parser.add_argument("--mask", default="Mask_00_00.bmp", help="Matching instance-label mask filename")
    parser.add_argument("--parts", default="0000.json", help="Part-name JSON filename")
    parser.add_argument("--output", default="outputs/inspection_result.png", help="Output PNG path")
    args = parser.parse_args()

    data_folder = Path(args.data_dir).expanduser()
    project_folder = Path(__file__).resolve().parent
    required_files = [args.real, args.cad, args.mask, args.parts]
    if args.reference:
        required_files.append(args.reference)
    missing = [name for name in required_files if not (data_folder / name).is_file()]
    if missing:
        parser.error(f"Missing from {data_folder}: {', '.join(missing)}")

    command = [
        sys.executable,
        str(project_folder / "check_assembly.py"),
        "--real", str(data_folder / args.real),
        "--cad", str(data_folder / args.cad),
        "--mask", str(data_folder / args.mask),
        "--parts", str(data_folder / args.parts),
        "--out", str(project_folder / args.output),
    ]
    if args.reference:
        command.extend(["--reference", str(data_folder / args.reference)])

    subprocess.run(command, check=True)
    print(f"\nOpen the PNG here: {project_folder / args.output}")


if __name__ == "__main__":
    main()
