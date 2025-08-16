# Parquet Flooring Detector - Linux Edition

A high-performance, Linux-optimized tool for detecting chevron parquet flooring in property images using computer vision and web scraping.

## 🚀 Features

- **Linux-Optimized**: Built specifically for Linux distributions with optimized performance
- **Computer Vision**: Advanced image analysis using OpenCV for pattern detection
- **Web Scraping**: Selenium-based data extraction from Rightmove
- **Parallel Processing**: Multi-threaded execution with resource monitoring
- **Checkpoint System**: Resume interrupted processing from where you left off
- **Resource Management**: Automatic worker thread optimization based on system resources
- **Standalone Executable**: Can be packaged as a single binary for easy deployment

## 🏗️ Architecture Improvements

### 1. **Type Safety & Error Handling**
- Fixed all type annotation issues
- Enhanced error handling with proper None checks
- Improved circuit breaker pattern implementation

### 2. **Performance Optimizations**
- Linux-specific Chrome/Chromium path detection
- Optimized image processing with adaptive resizing
- Memory-efficient data structures
- Reduced OpenCV operations for faster processing

### 3. **Linux Compatibility**
- Automatic Chrome binary detection for common Linux distributions
- Linux-specific system resource monitoring
- Optimized file path handling
- Container-ready with Docker support

### 4. **Code Structure**
- Modular class-based architecture
- Separation of concerns (Selenium, Detection, Processing)
- Configuration-driven parameters
- Comprehensive logging and monitoring

## 📋 Requirements

### System Requirements
- **OS**: Linux (Ubuntu 18.04+, CentOS 7+, RHEL 7+)
- **Python**: 3.8+
- **Memory**: 4GB RAM minimum, 8GB+ recommended
- **Storage**: 2GB free space
- **CPU**: 2+ cores recommended

### Dependencies
```bash
# Core Python packages
pandas>=2.3.1
numpy>=2.2.6
opencv-python>=4.12.0
pillow>=11.3.0
requests>=2.32.4
beautifulsoup4>=4.13.4
selenium>=4.35.0
psutil>=7.0.0

# Linux-specific packages
chromium-browser  # or google-chrome
libgl1-mesa-glx   # OpenGL libraries
libgomp1          # OpenMP support
```

## 🚀 Quick Start

### Option 1: Direct Python Execution
```bash
# Clone or download the project
cd parquet-detector-linux

# Install dependencies
pip install -r requirements.txt

# Run the detector
python final_optimized.py --auto-resume yes
```

### Option 2: Build Standalone Executable
```bash
# Run the build script
python build_linux.py

# The executable will be created in dist/parquet_detector/
./run_detector.sh
```

### Option 3: Docker Deployment
```bash
# Build Docker image
docker build -t parquet-detector .

# Run container
docker run -v $(pwd):/app parquet-detector
```

## 🔧 Installation

### Automated Installation (Recommended)
```bash
# Make installation script executable
chmod +x install_linux.sh

# Run installation
./install_linux.sh
```

### Manual Installation
```bash
# Update package list
sudo apt-get update

# Install system dependencies
sudo apt-get install -y \
    python3-pip \
    python3-venv \
    chromium-browser \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1

# Create virtual environment
python3 -m venv parquet_detector_env
source parquet_detector_env/bin/activate

# Install Python dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

## ⚙️ Configuration

### Environment Variables
```bash
export PARQUET_DETECTOR_HEADLESS=true
export PARQUET_DETECTOR_MAX_WORKERS=4
export PARQUET_DETECTOR_CONFIDENCE_THRESHOLD=0.6
```

### Configuration File
Create `config.json`:
```json
{
    "csv_file": "land-registry-data.csv",
    "confidence_threshold": 0.6,
    "bedrooms_filter": 4,
    "year_filter": "2023",
    "max_workers": 4,
    "checkpoint_interval": 50
}
```

## 📊 Performance Tuning

### Worker Thread Optimization
The system automatically determines optimal worker count based on:
- CPU cores available
- Memory usage
- System load

### Memory Management
- Automatic image resizing for large images
- Efficient data structures
- Garbage collection optimization

### Network Optimization
- Connection pooling
- Rate limiting with circuit breaker
- Retry logic with exponential backoff

## 🐛 Troubleshooting

### Common Issues

#### 1. Chrome/Chromium Not Found
```bash
# Check available browsers
which google-chrome
which chromium-browser
which chromium

# Install if missing
sudo apt-get install chromium-browser
```

#### 2. OpenCV Library Issues
```bash
# Install OpenGL libraries
sudo apt-get install libgl1-mesa-glx libglib2.0-0

# For headless systems
export DISPLAY=:99
```

#### 3. Memory Issues
```bash
# Check available memory
free -h

# Reduce worker count in config
export PARQUET_DETECTOR_MAX_WORKERS=2
```

#### 4. Permission Issues
```bash
# Fix file permissions
chmod +x *.sh
chmod 755 dist/parquet_detector/
```

### Debug Mode
```bash
# Enable debug logging
export LOG_LEVEL=DEBUG
python final_optimized.py --debug

# Check log files
tail -f parquet_detector.log
```

## 📈 Monitoring & Logging

### System Health Monitoring
```bash
# Check system resources
python -c "
from final_optimized import LinuxResourceMonitor
print(LinuxResourceMonitor.monitor_system_health())
"
```

### Log Analysis
```bash
# View recent logs
tail -n 100 parquet_detector.log

# Search for errors
grep "ERROR" parquet_detector.log

# Monitor in real-time
tail -f parquet_detector.log | grep "INFO"
```

## 🔄 Checkpoint System

### Resume Processing
```bash
# Resume from last checkpoint
python final_optimized.py --auto-resume yes

# Check checkpoint status
cat parquet_detector_checkpoint.json
```

### Checkpoint Management
```bash
# Remove checkpoint to start fresh
rm parquet_detector_checkpoint.json

# Backup checkpoint
cp parquet_detector_checkpoint.json checkpoint_backup.json
```

## 🚀 Advanced Usage

### Batch Processing
```bash
# Process specific CSV ranges
python final_optimized.py --start-row 1000 --end-row 2000

# Process with custom confidence threshold
python final_optimized.py --confidence 0.8
```

### Integration with Other Tools
```bash
# Pipe results to another tool
python final_optimized.py | grep "parquet" > parquet_results.txt

# Process results with jq
python final_optimized.py --output-format json | jq '.results[] | select(.has_parquet == true)'
```

## 📊 Results & Output

### Output Files
- `results/parquet_detection_results_TIMESTAMP.csv` - Detection results
- `results/processing_errors_TIMESTAMP.txt` - Error log
- `parquet_images/` - Saved images with detected parquet
- `parquet_detector.log` - Application log

### Result Format
```csv
door,postcode,image_url,has_parquet,confidence,saved_path
123,SW1A 1AA,http://...,true,0.85,/path/to/image.jpg
456,SW1A 2BB,http://...,false,0.23,
```

## 🔒 Security Considerations

- **Rate Limiting**: Built-in protection against API abuse
- **User Agent**: Proper browser identification
- **Error Handling**: No sensitive data in error messages
- **Resource Limits**: Prevents system overload

## 🤝 Contributing

### Development Setup
```bash
# Clone repository
git clone <repository-url>
cd parquet-detector-linux

# Create development environment
python -m venv dev_env
source dev_env/bin/activate

# Install development dependencies
pip install -r requirements-dev.txt

# Run tests
python -m pytest tests/
```

### Code Style
- Follow PEP 8 guidelines
- Use type hints
- Include docstrings
- Add unit tests for new features

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

### Getting Help
1. Check the troubleshooting section above
2. Review the log files for error details
3. Check system requirements and dependencies
4. Open an issue with detailed error information

### Reporting Issues
When reporting issues, please include:
- Linux distribution and version
- Python version
- Error messages and stack traces
- System specifications
- Steps to reproduce

---

**Built with ❤️ for Linux systems**

