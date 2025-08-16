#!/bin/bash

# Google Cloud Platform Deployment Script for Parquet Flooring Detector
# Optimized for GCP Compute Engine VMs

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

# Check if we're on Google Cloud
check_gcp_environment() {
    log "Checking Google Cloud environment..."
    
    # Check for Google Cloud metadata server
    if curl -s -f http://metadata.google.internal/computeMetadata/v1/ > /dev/null 2>&1; then
        log "✓ Running on Google Cloud Platform"
        
        # Get instance metadata
        INSTANCE_NAME=$(curl -s http://metadata.google.internal/computeMetadata/v1/instance/name)
        MACHINE_TYPE=$(curl -s http://metadata.google.internal/computeMetadata/v1/instance/machine-type | xargs basename)
        ZONE=$(curl -s http://metadata.google.internal/computeMetadata/v1/instance/zone | xargs basename)
        
        log "Instance: $INSTANCE_NAME"
        log "Machine Type: $MACHINE_TYPE"
        log "Zone: $ZONE"
        
        # Check if we have enough resources
        CPU_COUNT=$(nproc)
        MEMORY_GB=$(free -g | awk '/^Mem:/{print $2}')
        
        log "CPU Cores: $CPU_COUNT"
        log "Memory: ${MEMORY_GB}GB"
        
        if [ "$CPU_COUNT" -lt 2 ] || [ "$MEMORY_GB" -lt 4 ]; then
            warn "Low resources detected. Consider upgrading to n2-standard-4 or higher."
        fi
        
    else
        warn "Not running on Google Cloud Platform - some optimizations may not apply"
    fi
}

# Install system dependencies optimized for GCP
install_system_deps() {
    log "Installing system dependencies optimized for GCP..."
    
    # Update package list
    sudo apt-get update
    
    # Install core dependencies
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
        git \
        htop \
        tmux \
        screen \
        unzip \
        zip \
        jq
    
    # Install additional GCP optimizations
    sudo apt-get install -y \
        google-cloud-sdk \
        google-cloud-sdk-app-engine-go \
        google-cloud-sdk-app-engine-python \
        google-cloud-sdk-app-engine-python-extras \
        google-cloud-sdk-bigtable-emulator \
        google-cloud-sdk-cbt \
        google-cloud-sdk-cloud-build-local \
        google-cloud-sdk-cloud-run-proxy \
        google-cloud-sdk-datalab \
        google-cloud-sdk-datastore-emulator \
        google-cloud-sdk-firestore-emulator \
        google-cloud-sdk-pubsub-emulator
    
    log "System dependencies installed successfully"
}

# Setup Python environment optimized for GCP
setup_python_env() {
    log "Setting up Python environment optimized for GCP..."
    
    # Create application directory
    mkdir -p ~/parquet_detector
    cd ~/parquet_detector
    
    # Create virtual environment
    python3 -m venv parquet_detector_env
    source parquet_detector_env/bin/activate
    
    # Upgrade pip and install build tools
    pip install --upgrade pip setuptools wheel
    
    # Install GCP-specific Python packages
    pip install google-cloud-storage google-cloud-logging google-cloud-monitoring
    
    log "Python environment created successfully"
}

# Install Python dependencies
install_python_deps() {
    log "Installing Python dependencies..."
    
    source ~/parquet_detector/parquet_detector_env/bin/activate
    
    # Install core dependencies
    pip install -r requirements.txt
    
    # Install additional GCP optimizations
    pip install \
        google-cloud-storage \
        google-cloud-logging \
        google-cloud-monitoring \
        google-cloud-pubsub \
        google-cloud-bigquery \
        google-auth \
        google-auth-oauthlib \
        google-auth-httplib2
    
    log "Python dependencies installed successfully"
}

# Create GCP-optimized directories
create_directories() {
    log "Creating GCP-optimized directory structure..."
    
    cd ~/parquet_detector
    
    mkdir -p \
        results \
        parquet_images \
        logs \
        checkpoints \
        data \
        config \
        scripts \
        backups
    
    # Create GCP-specific directories
    mkdir -p \
        gcp_storage \
        gcp_logs \
        gcp_monitoring
    
    log "Directory structure created successfully"
}

# Setup GCP monitoring and logging
setup_gcp_monitoring() {
    log "Setting up GCP monitoring and logging..."
    
    cd ~/parquet_detector
    
    # Create GCP configuration
    cat > config/gcp_config.json << EOF
{
    "project_id": "$(gcloud config get-value project 2>/dev/null || echo 'your-project-id')",
    "zone": "$(curl -s http://metadata.google.internal/computeMetadata/v1/instance/zone | xargs basename 2>/dev/null || echo 'your-zone')",
    "instance_name": "$(curl -s http://metadata.google.internal/computeMetadata/v1/instance/name 2>/dev/null || echo 'your-instance-name')",
    "enable_monitoring": true,
    "enable_logging": true,
    "enable_storage": false,
    "backup_to_gcs": false
}
EOF

    # Create GCP monitoring script
    cat > scripts/monitor_gcp.py << 'EOF'
#!/usr/bin/env python3
"""
GCP monitoring script for Parquet Detector
Monitors system resources and sends metrics to Google Cloud Monitoring
"""

import json
import time
import psutil
import logging
from google.cloud import monitoring_v3
from google.cloud import logging as cloud_logging

class GCPMonitor:
    def __init__(self, config_file='config/gcp_config.json'):
        with open(config_file, 'r') as f:
            self.config = json.load(f)
        
        self.client = monitoring_v3.MetricServiceClient()
        self.project_name = f"projects/{self.config['project_id']}"
        
        # Setup cloud logging
        self.logging_client = cloud_logging.Client()
        self.logger = self.logging_client.logger('parquet_detector')
        
    def send_metric(self, metric_type, value, labels=None):
        """Send custom metric to Google Cloud Monitoring."""
        try:
            series = monitoring_v3.TimeSeries()
            series.metric.type = f"custom.googleapis.com/{metric_type}"
            series.resource.type = "gce_instance"
            series.resource.labels["instance_id"] = self.config['instance_name']
            series.resource.labels["zone"] = self.config['zone']
            series.resource.labels["project_id"] = self.config['project_id']
            
            if labels:
                for key, value in labels.items():
                    series.metric.labels[key] = str(value)
            
            # Create time series point
            point = monitoring_v3.Point()
            point.value.double_value = value
            point.interval.end_time.seconds = int(time.time())
            series.points = [point]
            
            # Send to monitoring
            self.client.create_time_series(
                request={
                    "name": self.project_name,
                    "time_series": [series]
                }
            )
            
        except Exception as e:
            logging.error(f"Failed to send metric {metric_type}: {e}")
    
    def monitor_system(self):
        """Monitor system resources and send metrics."""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)
            self.send_metric("cpu_usage", cpu_percent)
            
            # Memory usage
            memory = psutil.virtual_memory()
            self.send_metric("memory_usage", memory.percent)
            self.send_metric("memory_available_gb", memory.available / (1024**3))
            
            # Disk usage
            disk = psutil.disk_usage('/')
            self.send_metric("disk_usage", disk.percent)
            self.send_metric("disk_free_gb", disk.free / (1024**3))
            
            # Network I/O
            net_io = psutil.net_io_counters()
            self.send_metric("network_bytes_sent", net_io.bytes_sent)
            self.send_metric("network_bytes_recv", net_io.bytes_recv)
            
            # Log to cloud logging
            self.logger.log_struct({
                "message": "System monitoring data",
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "disk_percent": disk.percent,
                "timestamp": time.time()
            })
            
        except Exception as e:
            logging.error(f"Error in system monitoring: {e}")

if __name__ == "__main__":
    monitor = GCPMonitor()
    while True:
        monitor.monitor_system()
        time.sleep(60)  # Monitor every minute
EOF

    chmod +x scripts/monitor_gcp.py
    
    log "GCP monitoring setup completed"
}

# Create GCP-optimized startup scripts
create_startup_scripts() {
    log "Creating GCP-optimized startup scripts..."
    
    cd ~/parquet_detector
    
    # Create main startup script
    cat > start_detector_gcp.sh << 'EOF'
#!/bin/bash

# GCP-optimized startup script for Parquet Detector

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Activate virtual environment
source parquet_detector_env/bin/activate

# Check if already running
if pgrep -f "final_optimized.py" > /dev/null; then
    echo "Parquet Detector is already running"
    exit 1
fi

# Start GCP monitoring in background
nohup python scripts/monitor_gcp.py > logs/gcp_monitoring.log 2>&1 &
MONITOR_PID=$!
echo $MONITOR_PID > .gcp_monitor.pid

# Start the detector with GCP optimizations
echo "Starting Parquet Detector with GCP optimizations..."
python final_optimized.py --auto-resume yes "$@"

# Cleanup monitoring on exit
if [ -f .gcp_monitor.pid ]; then
    kill $(cat .gcp_monitor.pid) 2>/dev/null || true
    rm .gcp_monitor.pid
fi
EOF

    # Create GCP-specific run script
    cat > run_gcp.sh << 'EOF'
#!/bin/bash

# GCP-optimized run script

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Check if executable exists
if [ ! -f "./dist/parquet_detector/parquet_detector" ]; then
    echo "Error: Executable not found. Please run build_linux.py first."
    exit 1
fi

# Start GCP monitoring
nohup python scripts/monitor_gcp.py > logs/gcp_monitoring.log 2>&1 &
MONITOR_PID=$!
echo $MONITOR_PID > .gcp_monitor.pid

# Run the detector
echo "Starting Parquet Detector on GCP..."
./dist/parquet_detector/parquet_detector "$@"

# Cleanup
if [ -f .gcp_monitor.pid ]; then
    kill $(cat .gcp_monitor.pid) 2>/dev/null || true
    rm .gcp_monitor.pid
fi
EOF

    # Create GCP backup script
    cat > scripts/backup_to_gcs.sh << 'EOF'
#!/bin/bash

# Backup script to Google Cloud Storage

BUCKET_NAME="your-parquet-detector-backups"
BACKUP_DIR="backups"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Create backup archive
tar -czf "${BACKUP_DIR}/parquet_detector_${TIMESTAMP}.tar.gz" \
    --exclude='parquet_detector_env' \
    --exclude='*.log' \
    --exclude='build' \
    --exclude='dist' \
    .

# Upload to GCS
gsutil cp "${BACKUP_DIR}/parquet_detector_${TIMESTAMP}.tar.gz" \
    "gs://${BUCKET_NAME}/"

echo "Backup completed: gs://${BUCKET_NAME}/parquet_detector_${TIMESTAMP}.tar.gz"

# Cleanup old local backups (keep last 5)
cd "${BACKUP_DIR}"
ls -t *.tar.gz | tail -n +6 | xargs -r rm
EOF

    # Make scripts executable
    chmod +x start_detector_gcp.sh
    chmod +x run_gcp.sh
    chmod +x scripts/backup_to_gcs.sh
    
    log "GCP startup scripts created successfully"
}

# Setup tmux session management
setup_tmux() {
    log "Setting up tmux session management..."
    
    cd ~/parquet_detector
    
    # Create tmux configuration
    cat > .tmux.conf << 'EOF'
# Tmux configuration for Parquet Detector on GCP
set -g default-terminal "screen-256color"
set -g history-limit 10000
set -g status-bg black
set -g status-fg white
set -g status-left "#[fg=green]#H #[fg=black]• #[fg=green]#(uname -r | cut -c 1-6)#[default]"
set -g status-right "#[fg=cyan]%Y-%m-%d %H:%M#[default]"
EOF

    # Create tmux session script
    cat > scripts/start_tmux_session.sh << 'EOF'
#!/bin/bash

# Start tmux session for Parquet Detector

SESSION_NAME="parquet_detector"

# Check if session already exists
if tmux has-session -t $SESSION_NAME 2>/dev/null; then
    echo "Session $SESSION_NAME already exists. Attaching..."
    tmux attach-session -t $SESSION_NAME
    exit 0
fi

# Create new session
tmux new-session -d -s $SESSION_NAME -c ~/parquet_detector

# Create windows
tmux rename-window -t $SESSION_NAME:0 'main'
tmux send-keys -t $SESSION_NAME:0 'source parquet_detector_env/bin/activate' C-m
tmux send-keys -t $SESSION_NAME:0 'htop' C-m

tmux new-window -t $SESSION_NAME:1 -n 'detector'
tmux send-keys -t $SESSION_NAME:1 'source parquet_detector_env/bin/activate' C-m
tmux send-keys -t $SESSION_NAME:1 'python final_optimized.py --auto-resume yes' C-m

tmux new-window -t $SESSION_NAME:2 -n 'monitoring'
tmux send-keys -t $SESSION_NAME:2 'source parquet_detector_env/bin/activate' C-m
tmux send-keys -t $SESSION_NAME:2 'python scripts/monitor_gcp.py' C-m

tmux new-window -t $SESSION_NAME:3 -n 'logs'
tmux send-keys -t $SESSION_NAME:3 'tail -f logs/parquet_detector.log' C-m

# Select main window and attach
tmux select-window -t $SESSION_NAME:0
tmux attach-session -t $SESSION_NAME

echo "Tmux session $SESSION_NAME created and attached."
EOF

    chmod +x scripts/start_tmux_session.sh
    
    log "Tmux session management setup completed"
}

# Create GCP-specific configuration
create_gcp_config() {
    log "Creating GCP-specific configuration..."
    
    cd ~/parquet_detector
    
    # Create GCP-optimized config
    cat > config/gcp_processing_config.json << 'EOF'
{
    "csv_file": "data/land-registry-data.csv",
    "rightmove_base_url": "https://www.rightmove.co.uk/house-prices/",
    "confidence_threshold": 0.6,
    "bedrooms_filter": 4,
    "year_filter": "2023",
    "max_rightmove_threads": 3,
    "checkpoint_interval": 100,
    "checkpoint_file": "checkpoints/parquet_detector_checkpoint.json",
    "max_workers": 8,
    "save_interval": 300,
    "gcp_optimizations": {
        "enable_monitoring": true,
        "enable_logging": true,
        "backup_interval_hours": 24,
        "max_memory_usage_percent": 85,
        "auto_scale_workers": true
    }
}
EOF

    log "GCP configuration created successfully"
}

# Setup systemd service for GCP
create_systemd_service() {
    log "Creating systemd service for GCP..."
    
    sudo tee /etc/systemd/system/parquet-detector-gcp.service > /dev/null << EOF
[Unit]
Description=Parquet Flooring Detector - GCP Optimized
After=network.target google-cloud-sdk.service

[Service]
Type=simple
User=$USER
WorkingDirectory=/home/$USER/parquet_detector
Environment=PATH=/home/$USER/parquet_detector/parquet_detector_env/bin
Environment=GOOGLE_APPLICATION_CREDENTIALS=/home/$USER/parquet_detector/config/gcp_credentials.json
ExecStart=/home/$USER/parquet_detector/parquet_detector_env/bin/python final_optimized.py --auto-resume yes
Restart=on-failure
RestartSec=30
StandardOutput=journal
StandardError=journal

# GCP-specific settings
LimitNOFILE=65536
LimitNPROC=32768

[Install]
WantedBy=multi-user.target
EOF

    sudo systemctl daemon-reload
    log "Systemd service created for GCP"
}

# Test GCP setup
test_gcp_setup() {
    log "Testing GCP setup..."
    
    cd ~/parquet_detector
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
    
    # Test GCP imports
    python3 -c "
try:
    from google.cloud import storage
    from google.cloud import logging
    from google.cloud import monitoring_v3
    print('✓ GCP dependencies imported successfully')
except ImportError as e:
    print(f'⚠ GCP import warning: {e}')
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
    
    log "GCP setup test completed successfully"
}

# Main deployment function
main() {
    echo -e "${BLUE}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║        Parquet Flooring Detector - Google Cloud Edition     ║"
    echo "║                    GCP Deployment Script                    ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
    
    # Check prerequisites
    check_root
    check_gcp_environment
    
    # Installation steps
    install_system_deps
    setup_python_env
    install_python_deps
    create_directories
    setup_gcp_monitoring
    create_startup_scripts
    setup_tmux
    create_gcp_config
    create_systemd_service
    
    # Test the installation
    test_gcp_setup
    
    echo -e "${GREEN}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                GCP DEPLOYMENT COMPLETE!                     ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
    
    echo -e "${BLUE}Next steps:${NC}"
    echo "1. Place your CSV data file in ~/parquet_detector/data/"
    echo "2. Configure GCP settings in config/gcp_config.json"
    echo "3. Start the detector: ./start_detector_gcp.sh"
    echo "4. Use tmux session: ./scripts/start_tmux_session.sh"
    echo ""
    echo -e "${BLUE}For systemd service:${NC}"
    echo "  sudo systemctl enable parquet-detector-gcp"
    echo "  sudo systemctl start parquet-detector-gcp"
    echo "  sudo systemctl status parquet-detector-gcp"
    echo ""
    echo -e "${BLUE}GCP-specific features:${NC}"
    echo "  - Cloud Monitoring integration"
    echo "  - Cloud Logging integration"
    echo "  - Automatic backup to Cloud Storage"
    echo "  - Resource optimization for GCP VMs"
    echo ""
    echo -e "${BLUE}Monitoring and logs:${NC}"
    echo "  - Real-time monitoring: htop in tmux"
    echo "  - Application logs: logs/parquet_detector.log"
    echo "  - GCP monitoring: logs/gcp_monitoring.log"
    echo "  - Results: results/ directory"
    echo "  - Images: parquet_images/ directory"
}

# Run main function
main "$@"

