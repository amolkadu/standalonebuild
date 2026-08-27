"""
Build standalone Windows executable for Batch Anomaly Report Generator
Run: python build_executable.py
"""

import subprocess
import sys
import os
from pathlib import Path

def main():
    print("=" * 70)
    print("Building Batch Anomaly Report Generator - Standalone Windows Binary")
    print("=" * 70)
    
    # Ensure we're using Python 3.9+
    if sys.version_info < (3, 9):
        print(f"ERROR: Python 3.9+ required, you have {sys.version_info.major}.{sys.version_info.minor}")
        sys.exit(1)
    
    # Step 1: Install dependencies
    print("\n[1/3] Installing Python dependencies...")
    reqs = Path(__file__).parent / "requirements.txt"
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", str(reqs)],
        capture_output=False
    )
    if result.returncode != 0:
        print("ERROR: Failed to install dependencies")
        sys.exit(1)
    
    # Step 2: Install PyInstaller
    print("\n[2/3] Installing PyInstaller...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "pyinstaller>=6.0"],
        capture_output=False
    )
    if result.returncode != 0:
        print("ERROR: Failed to install PyInstaller")
        sys.exit(1)
    
    # Step 3: Build executable
    print("\n[3/3] Building executable with PyInstaller...")
    
    script = Path(__file__).parent / "batch_anomaly_report.py"
    if not script.exists():
        print(f"ERROR: {script} not found")
        sys.exit(1)
    
    # PyInstaller command with all required options
    cmd = [
        "pyinstaller",
        "--onefile",                          # Single executable
        "--console",                          # Console app (not GUI)
        "--distpath", "./dist",               # Output directory
        "--name", "batch-anomaly-report",     # Executable name
        "--icon", "NONE",                     # No icon (optional, add .ico if you have one)
        
        # Hidden imports (modules PyInstaller can't auto-detect)
        "--hidden-import=pyodbc",
        "--hidden-import=boto3",
        "--hidden-import=botocore",
        "--hidden-import=reportlab",
        "--hidden-import=reportlab.lib",
        "--hidden-import=reportlab.lib.styles",
        "--hidden-import=reportlab.lib.colors",
        "--hidden-import=reportlab.platypus",
        "--hidden-import=reportlab.pdfgen",
        "--hidden-import=email.mime",
        "--hidden-import=email.mime.multipart",
        "--hidden-import=email.mime.text",
        "--hidden-import=email.mime.application",
        
        # Collect all data files from reportlab
        "--collect-all=reportlab",
        "--collect-all=boto3",
        "--collect-all=botocore",
        
        str(script),
    ]

    # Add .env file as data only if it exists (uses OS-correct path separator:
    # ';' on Windows, ':' on POSIX). Insert before the script argument.
    env_file = Path(".env")
    if env_file.exists():
        cmd.insert(-1, f"--add-data={env_file}{os.pathsep}.")
    
    result = subprocess.run(cmd, capture_output=False)
    
    if result.returncode != 0:
        print("\nERROR: PyInstaller build failed")
        sys.exit(1)
    
    exe_path = Path("./dist/batch-anomaly-report.exe")
    if exe_path.exists():
        print("\n" + "=" * 70)
        print(f"✅ SUCCESS! Executable created at: {exe_path.absolute()}")
        print("=" * 70)
        print("\nNext steps:")
        print("  1. Copy the entire 'dist' folder to your Windows Server")
        print("  2. Create a .env file in the same directory with your config")
        print("  3. Run: batch-anomaly-report.exe --help")
        print("\nExample .env file:")
        print("-" * 70)
        print("""DB_HOST=your-mssql-server.com
DB_PORT=1433
DB_USER=your_username
DB_PASSWORD=your_password
DB_NAME=archivedb

REPORT_BUCKET=your-s3-bucket
REPORT_PREFIX=reports/batch-anomaly
SES_SENDER=your-email@example.com
EMAIL_TO=recipient@example.com,another@example.com

SMTP_HOST=email-smtp.us-west-2.amazonaws.com
SMTP_PORT=587
SMTP_USER=your-smtp-username
SMTP_PASSWORD=your-smtp-password

AWS_REGION=us-west-2
""")
        print("-" * 70)
    else:
        print("\nERROR: Executable not created")
        sys.exit(1)

if __name__ == "__main__":
    main()
