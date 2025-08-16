# 🚀 Google Cloud Platform - Quick Start Guide

## Prerequisites

1. **Google Cloud Project** with billing enabled
2. **Google Cloud SDK** installed locally (optional, for management)
3. **SSH access** to your Compute Engine VM

## 🖥️ VM Setup (Recommended)

### 1. Create VM Instance

```bash
# Via gcloud CLI (recommended)
gcloud compute instances create parquet-detector-vm \
    --zone=us-central1-a \
    --machine-type=n2-standard-8 \
    --image-family=ubuntu-2004-lts \
    --image-project=ubuntu-os-cloud \
    --boot-disk-size=100GB \
    --boot-disk-type=pd-ssd \
    --tags=http-server,https-server \
    --metadata=startup-script='#! /bin/bash
        sudo apt-get update
        sudo apt-get install -y python3 python3-pip git htop tmux
        sudo apt-get install -y chromium-browser libgl1-mesa-glx'

# Or via Google Cloud Console:
# 1. Go to Compute Engine > VM instances
# 2. Click "Create Instance"
# 3. Choose n2-standard-8 (8 vCPUs, 32 GB RAM)
# 4. Select Ubuntu 20.04 LTS
# 5. Increase boot disk to 100GB SSD
```

### 2. Connect to VM

```bash
# Via gcloud CLI
gcloud compute ssh parquet-detector-vm --zone=us-central1-a

# Or via Google Cloud Console SSH button
```

## 🚀 Quick Deployment

### Option 1: Automated Deployment (Recommended)

```bash
# 1. Connect to your VM via SSH
gcloud compute ssh parquet-detector-vm --zone=us-central1-a

# 2. Clone or upload the project files
git clone <your-repo-url> parquet_detector
cd parquet_detector

# 3. Make deployment script executable and run
chmod +x deploy_gcp.sh
./deploy_gcp.sh
```

### Option 2: Manual Step-by-Step

```bash
# 1. Update system
sudo apt-get update && sudo apt-get upgrade -y

# 2. Install dependencies
sudo apt-get install -y \
    python3 python3-pip python3-venv python3-dev \
    build-essential chromium-browser \
    libgl1-mesa-glx libglib2.0-0 libsm6 libxext6 \
    libxrender-dev libgomp1 git htop tmux

# 3. Create application directory
mkdir -p ~/parquet_detector
cd ~/parquet_detector

# 4. Create virtual environment
python3 -m venv parquet_detector_env
source parquet_detector_env/bin/activate

# 5. Install Python dependencies
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt

# 6. Create directories
mkdir -p results parquet_images logs checkpoints data config scripts
```

## 📁 File Organization

After deployment, your directory structure will be:

```
~/parquet_detector/
├── parquet_detector_env/          # Python virtual environment
├── data/                          # Place your CSV files here
├── results/                       # Detection results
├── parquet_images/               # Saved images with parquet
├── logs/                         # Application logs
├── checkpoints/                  # Processing checkpoints
├── config/                       # Configuration files
├── scripts/                      # Utility scripts
├── start_detector_gcp.sh        # Main startup script
├── run_gcp.sh                   # Executable runner
└── final_optimized.py           # Main application
```

## 🎯 Running the Detector

### Option 1: Direct Execution

```bash
cd ~/parquet_detector
source parquet_detector_env/bin/activate
python final_optimized.py --auto-resume yes
```

### Option 2: Using Startup Script

```bash
cd ~/parquet_detector
./start_detector_gcp.sh
```

### Option 3: Tmux Session (Recommended for long-running tasks)

```bash
cd ~/parquet_detector
./scripts/start_tmux_session.sh
```

This creates a tmux session with multiple windows:
- **main**: System monitoring (htop)
- **detector**: Main application
- **monitoring**: GCP monitoring
- **logs**: Real-time log viewing

## 🔧 Configuration

### 1. Place Your Data

```bash
# Upload your CSV file to the VM
# Option 1: Via gcloud (from local machine)
gcloud compute scp land-registry-data.csv \
    parquet-detector-vm:~/parquet_detector/data/ \
    --zone=us-central1-a

# Option 2: Via Google Cloud Console
# 1. Go to VM instance details
# 2. Click "Edit" > "SSH Keys"
# 3. Upload file via web interface

# Option 3: Via SCP from local machine
scp -i ~/.ssh/google_compute_engine land-registry-data.csv \
    username@VM_IP:~/parquet_detector/data/
```

### 2. Configure Settings

```bash
# Edit configuration file
nano ~/parquet_detector/config/gcp_processing_config.json

# Key settings to adjust:
# - confidence_threshold: Detection sensitivity (0.6 recommended)
# - max_workers: Number of parallel workers (8 for n2-standard-8)
# - checkpoint_interval: Save progress every N rows
```

## 📊 Monitoring & Management

### Real-time Monitoring

```bash
# Attach to tmux session
tmux attach-session -t parquet_detector

# Or start new monitoring session
tmux new-session -d -s monitoring
tmux send-keys -t monitoring 'htop' C-m
tmux attach-session -t monitoring
```

### View Logs

```bash
# Application logs
tail -f ~/parquet_detector/logs/parquet_detector.log

# GCP monitoring logs
tail -f ~/parquet_detector/logs/gcp_monitoring.log

# System logs
sudo journalctl -u parquet-detector-gcp -f
```

### Check Progress

```bash
# View checkpoint status
cat ~/parquet_detector/checkpoints/parquet_detector_checkpoint.json

# View results
ls -la ~/parquet_detector/results/
ls -la ~/parquet_detector/parquet_images/
```

## 🚨 Troubleshooting

### Common Issues

#### 1. **Chrome/Chromium Issues**
```bash
# Check if Chrome is installed
which chromium-browser

# Install if missing
sudo apt-get install chromium-browser

# For headless systems
export DISPLAY=:99
```

#### 2. **Memory Issues**
```bash
# Check memory usage
free -h

# Reduce worker count in config
nano ~/parquet_detector/config/gcp_processing_config.json
# Set "max_workers": 4
```

#### 3. **Permission Issues**
```bash
# Fix file permissions
chmod +x ~/parquet_detector/*.sh
chmod +x ~/parquet_detector/scripts/*.sh
```

#### 4. **Python Environment Issues**
```bash
# Recreate virtual environment
cd ~/parquet_detector
rm -rf parquet_detector_env
python3 -m venv parquet_detector_env
source parquet_detector_env/bin/activate
pip install -r requirements.txt
```

### Getting Help

```bash
# Check system resources
htop
df -h
free -h

# Check application status
ps aux | grep python
ps aux | grep final_optimized

# View recent logs
tail -n 100 ~/parquet_detector/logs/parquet_detector.log
```

## 🔄 Long-term Management

### Auto-restart Service

```bash
# Enable and start systemd service
sudo systemctl enable parquet-detector-gcp
sudo systemctl start parquet-detector-gcp

# Check status
sudo systemctl status parquet-detector-gcp

# View logs
sudo journalctl -u parquet-detector-gcp -f
```

### Scheduled Backups

```bash
# Create cron job for daily backups
crontab -e

# Add this line for daily backups at 2 AM
0 2 * * * ~/parquet_detector/scripts/backup_to_gcs.sh
```

### Scaling Up

If you need more performance:

```bash
# Stop current VM
gcloud compute instances stop parquet-detector-vm --zone=us-central1-a

# Resize to larger machine type
gcloud compute instances set-machine-type parquet-detector-vm \
    --machine-type=n2-standard-16 \
    --zone=us-central1-a

# Start VM
gcloud compute instances start parquet-detector-vm --zone=us-central1-a

# Update configuration for more workers
nano ~/parquet_detector/config/gcp_processing_config.json
# Set "max_workers": 16
```

## 💰 Cost Optimization

### Preemptible Instances (For non-critical workloads)

```bash
# Create preemptible VM for cost savings
gcloud compute instances create parquet-detector-preemptible \
    --zone=us-central1-a \
    --machine-type=n2-standard-8 \
    --image-family=ubuntu-2004-lts \
    --preemptible \
    --maintenance-policy=TERMINATE
```

### Spot Instances (For maximum cost savings)

```bash
# Use spot instances for up to 90% cost savings
gcloud compute instances create parquet-detector-spot \
    --zone=us-central1-a \
    --machine-type=n2-standard-8 \
    --image-family=ubuntu-2004-lts \
    --provisioning-model=SPOT
```

## 🎉 Success Indicators

Your deployment is successful when you see:

- ✅ Virtual environment created
- ✅ All Python dependencies installed
- ✅ Directory structure created
- ✅ GCP monitoring scripts working
- ✅ Application starts without errors
- ✅ Logs being generated in `logs/` directory
- ✅ Checkpoints being saved in `checkpoints/` directory

## 📞 Support

If you encounter issues:

1. Check the logs in `~/parquet_detector/logs/`
2. Verify system resources with `htop`
3. Check Python environment: `source parquet_detector_env/bin/activate && python --version`
4. Review this guide's troubleshooting section
5. Check Google Cloud Console for VM status and logs

---

**Happy Parquet Detecting on Google Cloud! 🚀**

