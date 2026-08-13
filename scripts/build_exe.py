import os
import subprocess
import sys
from pathlib import Path

def build_executable():
    """
    Automates PyInstaller build process to create a standalone executable.
    """
    project_root = Path(__file__).resolve().parent.parent
    main_script = project_root / "main.py"
    dist_dir = project_root / "dist"
    build_dir = project_root / "build"

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--windowed",
        f"--name=NSE_Stock_Screener_Technical",
        f"--distpath={dist_dir}",
        f"--workpath={build_dir}",
        "--add-data=.env.example;.",
        "--collect-all", "xgboost",
        str(main_script)
    ]

    print("Running PyInstaller Command:")
    print(" ".join(cmd))
    
    res = subprocess.run(cmd, cwd=project_root)
    if res.returncode == 0:
        print(f"\nBuild Successful! Standalone executable output directory: {dist_dir / 'NSE_Stock_Screener_Technical'}")
    else:
        print(f"\nBuild Failed with return code {res.returncode}")

if __name__ == "__main__":
    build_executable()
