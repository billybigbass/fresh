#!/usr/bin/env python3
"""
Build script for creating a standalone Linux executable
Uses PyInstaller to package the parquet detector
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

def check_dependencies():
    """Check if required build dependencies are installed."""
    try:
        import PyInstaller
        print("✓ PyInstaller is installed")
    except ImportError:
        print("✗ PyInstaller not found. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
    
    try:
        import setuptools
        print("✓ setuptools is installed")
    except ImportError:
        print("✗ setuptools not found. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "setuptools"])

def create_spec_file():
    """Create a PyInstaller spec file for the Linux build."""
    spec_content = '''# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['final_optimized.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('requirements.txt', '.'),
        ('*.csv', '.'),
    ],
    hiddenimports=[
        'PIL._tkinter_finder',
        'cv2',
        'numpy',
        'pandas',
        'selenium',
        'psutil',
        'bs4',
        'requests',
        'lxml',
        'webdriver_manager',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='parquet_detector',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='parquet_detector',
)
'''
    
    with open('parquet_detector.spec', 'w') as f:
        f.write(spec_content)
    
    print("✓ Created PyInstaller spec file")

def build_executable():
    """Build the Linux executable using PyInstaller."""
    print("Building Linux executable...")
    
    # Clean previous builds
    if os.path.exists('build'):
        shutil.rmtree('build')
    if os.path.exists('dist'):
        shutil.rmtree('dist')
    
    # Build with PyInstaller
    cmd = [
        'pyinstaller',
        '--clean',
        '--noconfirm',
        'parquet_detector.spec'
    ]
    
    try:
        subprocess.check_call(cmd)
        print("✓ Executable built successfully")
    except subprocess.CalledProcessError as e:
        print(f"✗ Build failed: {e}")
        return False
    
    return True

def create_install_script():
    """Create a Linux installation script."""
    install_script = '''#!/bin/bash
# Linux installation script for Parquet Detector

echo "Installing Parquet Detector dependencies..."

# Update package list
sudo apt-get update

# Install system dependencies
sudo apt-get install -y \\
    python3-pip \\
    python3-venv \\
    chromium-browser \\
    libgl1-mesa-glx \\
    libglib2.0-0 \\
    libsm6 \\
    libxext6 \\
    libxrender-dev \\
    libgomp1

# Create virtual environment
python3 -m venv parquet_detector_env
source parquet_detector_env/bin/activate

# Install Python dependencies
pip install --upgrade pip
pip install -r requirements.txt

echo "Installation complete!"
echo "To run the detector:"
echo "  source parquet_detector_env/bin/activate"
echo "  python final_optimized.py"
'''
    
    with open('install_linux.sh', 'w') as f:
        f.write(install_script)
    
    # Make executable
    os.chmod('install_linux.sh', 0o755)
    print("✓ Created Linux installation script")

def create_run_script():
    """Create a run script for the executable."""
    run_script = '''#!/bin/bash
# Run script for Parquet Detector

# Check if executable exists
if [ ! -f "./dist/parquet_detector/parquet_detector" ]; then
    echo "Error: Executable not found. Please run build_linux.py first."
    exit 1
fi

# Run the detector
echo "Starting Parquet Detector..."
./dist/parquet_detector/parquet_detector "$@"
'''
    
    with open('run_detector.sh', 'w') as f:
        f.write(run_script)
    
    # Make executable
    os.chmod('run_detector.sh', 0o755)
    print("✓ Created run script")

def create_dockerfile():
    """Create a Dockerfile for containerized deployment."""
    dockerfile = '''FROM ubuntu:20.04

# Set environment variables
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

# Install system dependencies
RUN apt-get update && apt-get install -y \\
    python3 \\
    python3-pip \\
    python3-venv \\
    chromium-browser \\
    libgl1-mesa-glx \\
    libglib2.0-0 \\
    libsm6 \\
    libxext6 \\
    libxrender-dev \\
    libgomp1 \\
    wget \\
    curl \\
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# Copy application files
COPY final_optimized.py .
COPY *.csv ./

# Create non-root user
RUN useradd -m -u 1000 parquet_user && chown -R parquet_user:parquet_user /app
USER parquet_user

# Expose port (if needed for web interface)
EXPOSE 8000

# Run the detector
CMD ["python3", "final_optimized.py"]
'''
    
    with open('Dockerfile', 'w') as f:
        f.write(dockerfile)
    
    print("✓ Created Dockerfile")

def main():
    """Main build process."""
    print("🚀 Building Linux Executable for Parquet Detector")
    print("=" * 50)
    
    # Check dependencies
    check_dependencies()
    
    # Create build files
    create_spec_file()
    create_install_script()
    create_run_script()
    create_dockerfile()
    
    # Build executable
    if build_executable():
        print("\n🎉 Build completed successfully!")
        print("\nFiles created:")
        print("  - dist/parquet_detector/parquet_detector (executable)")
        print("  - install_linux.sh (installation script)")
        print("  - run_detector.sh (run script)")
        print("  - Dockerfile (container deployment)")
        print("\nTo install on a Linux system:")
        print("  chmod +x install_linux.sh")
        print("  ./install_linux.sh")
        print("\nTo run the detector:")
        print("  ./run_detector.sh")
        print("\nFor containerized deployment:")
        print("  docker build -t parquet-detector .")
        print("  docker run -v $(pwd):/app parquet-detector")
    else:
        print("\n❌ Build failed. Check the error messages above.")
        sys.exit(1)

if __name__ == "__main__":
    main()

