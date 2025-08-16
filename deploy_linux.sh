#!/bin/bash

# Linux Deployment Script for Parquet Flooring Detector
# This script automates the deployment process on Linux systems

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging function
log() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
check_root() {
    if [[ $EUID -eq 0 ]]; then
        error "This script should not be run as root"
        exit 1
    fi
}

# Detect Linux distribution
detect_distro() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        DISTRO=$NAME
        VERSION=$VERSION_ID
    else
        error "Could not detect Linux distribution"
        exit 1
    fi
    
    log "Detected: $DISTRO $VERSION"
}

# Install system dependencies based on distribution
install_system_deps() {
    log "Installing system dependencies..."
    
    case $DISTRO in
        "Ubuntu"|"Debian GNU/Linux")
            sudo apt-get update
            sudo apt-get install -y \
                python3 \
                python3-pip \
                python3-venv \
                python3-dev \
                build-essential \
                chromium-browser \
                libgl1-mesa-glx \
                libglib2.0-0 \
                libsm6 \
                libxext6 \
                libxrender-dev \
                libgomp1 \
                libgtk-3-0 \
                libavcodec-dev \
                libavformat-dev \
                libswscale-dev \
                libv4l-dev \
                libxvidcore-dev \
                libx264-dev \
                libjpeg-dev \
                libpng-dev \
                libtiff-dev \
                libatlas-base-dev \
                gfortran \
                wget \
                curl \
                git
            ;;
        "CentOS Linux"|"Red Hat Enterprise Linux"|"Rocky Linux"|"AlmaLinux")
            sudo yum update -y
            sudo yum groupinstall -y "Development Tools"
            sudo yum install -y \
                python3 \
                python3-pip \
                python3-devel \
                chromium \
                mesa-libGL \
                mesa-libGL-devel \
                libXext \
                libXrender \
                libXrender-devel \
                gcc \
                gcc-c++ \
                make \
                wget \
                curl \
                git
            ;;
        *)
            warn "Unsupported distribution: $DISTRO"
            warn "Please install dependencies manually"
            ;;
    esac
}

# Create virtual environment
setup_python_env() {
    log "Setting up Python virtual environment..."
    
    if [ -d "parquet_detector_env" ]; then
        warn "Virtual environment already exists, removing..."
        rm -rf parquet_detector_env
    fi
    
    python3 -m venv parquet_detector_env
    source parquet_detector_env/bin/activate
    
    # Upgrade pip
    pip install --upgrade pip setuptools wheel
    
    log "Python environment created successfully"
}

# Install Python dependencies
install_python_deps() {
    log "Installing Python dependencies..."
    
    source parquet_detector_env/bin/activate
    
    # Install dependencies with specific versions for compatibility
    pip install -r requirements.txt
    
    log "Python dependencies installed successfully"
}

# Create necessary directories
create_directories() {
    log "Creating necessary directories..."
    
    mkdir -p results
    mkdir -p parquet_images
    mkdir -p logs
    mkdir -p checkpoints
    
    log "Directories created successfully"
}

# Set up logging
setup_logging() {
    log "Setting up logging configuration..."
    
    # Create log configuration
    cat > logging.conf << EOF
[loggers]
keys=root,parquet_detector

[handlers]
keys=consoleHandler,fileHandler

[formatters]
keys=simpleFormatter

[logger_root]
level=INFO
handlers=consoleHandler

[logger_parquet_detector]
level=INFO
handlers=consoleHandler,fileHandler
qualname=parquet_detector
propagate=0

[handler_consoleHandler]
class=StreamHandler
level=INFO
formatter=simpleFormatter
args=(sys.stdout,)

[handler_fileHandler]
class=FileHandler
level=INFO
formatter=simpleFormatter
args=('logs/parquet_detector.log', 'a')

[formatter_simpleFormatter]
format=%(asctime)s - %(name)s - %(levelname)s - %(message)s
datefmt=%Y-%m-%d %H:%M:%S
EOF

    log "Logging configuration created"
}

# Create systemd service (optional)
create_systemd_service() {
    if command -v systemctl &> /dev/null; then
        log "Creating systemd service..."
        
        sudo tee /etc/systemd/system/parquet-detector.service > /dev/null << EOF
[Unit]
Description=Parquet Flooring Detector
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$(pwd)
Environment=PATH=$(pwd)/parquet_detector_env/bin
ExecStart=$(pwd)/parquet_detector_env/bin/python final_optimized.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

        sudo systemctl daemon-reload
        log "Systemd service created"
    else
        warn "systemctl not found, skipping systemd service creation"
    fi
}

# Create startup script
create_startup_script() {
    log "Creating startup script..."
    
    cat > start_detector.sh << 'EOF'
#!/bin/bash

# Startup script for Parquet Detector

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Activate virtual environment
source parquet_detector_env/bin/activate

# Check if already running
if pgrep -f "final_optimized.py" > /dev/null; then
    echo "Parquet Detector is already running"
    exit 1
fi

# Start the detector
echo "Starting Parquet Detector..."
python final_optimized.py "$@"
EOF

    chmod +x start_detector.sh
    log "Startup script created"
}

# Create stop script
create_stop_script() {
    log "Creating stop script..."
    
    cat > stop_detector.sh << 'EOF'
#!/bin/bash

# Stop script for Parquet Detector

echo "Stopping Parquet Detector..."

# Find and kill the process
PIDS=$(pgrep -f "final_optimized.py")
if [ -n "$PIDS" ]; then
    echo "Found processes: $PIDS"
    kill $PIDS
    sleep 2
    
    # Force kill if still running
    PIDS=$(pgrep -f "final_optimized.py")
    if [ -n "$PIDS" ]; then
        echo "Force killing processes: $PIDS"
        kill -9 $PIDS
    fi
    
    echo "Parquet Detector stopped"
else
    echo "No running Parquet Detector processes found"
fi
EOF

    chmod +x stop_detector.sh
    log "Stop script created"
}

# Test installation
test_installation() {
    log "Testing installation..."
    
    source parquet_detector_env/bin/activate
    
    # Test basic imports
    python3 -c "
try:
    import pandas as pd
    import numpy as np
    import cv2
    from PIL import Image
    import requests
    from selenium import webdriver
    import psutil
    print('✓ All core dependencies imported successfully')
except ImportError as e:
    print(f'✗ Import error: {e}')
    exit(1)
"
    
    # Test the detector
    python3 -c "
try:
    from final_optimized import OptimizedChevronDetector
    detector = OptimizedChevronDetector()
    print('✓ Detector initialized successfully')
except Exception as e:
    print(f'✗ Detector initialization error: {e}')
    exit(1)
"
    
    log "Installation test completed successfully"
}

# Main deployment function
main() {
    echo -e "${BLUE}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║           Parquet Flooring Detector - Linux Edition         ║"
    echo "║                    Deployment Script                        ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
    
    # Check prerequisites
    check_root
    detect_distro
    
    # Installation steps
    install_system_deps
    setup_python_env
    install_python_deps
    create_directories
    setup_logging
    create_systemd_service
    create_startup_script
    create_stop_script
    
    # Test the installation
    test_installation
    
    echo -e "${GREEN}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                    DEPLOYMENT COMPLETE!                     ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
    
    echo -e "${BLUE}Next steps:${NC}"
    echo "1. Place your CSV data file in the current directory"
    echo "2. Configure settings in config.json (optional)"
    echo "3. Start the detector: ./start_detector.sh"
    echo "4. Stop the detector: ./stop_detector.sh"
    echo ""
    echo -e "${BLUE}For systemd service:${NC}"
    echo "  sudo systemctl enable parquet-detector"
    echo "  sudo systemctl start parquet-detector"
    echo "  sudo systemctl status parquet-detector"
    echo ""
    echo -e "${BLUE}Logs are available at:${NC}"
    echo "  - Console output: Real-time"
    echo "  - File logs: logs/parquet_detector.log"
    echo "  - Results: results/ directory"
    echo "  - Images: parquet_images/ directory"
}

# Run main function
main "$@"

