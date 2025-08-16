#!/usr/bin/env python3
"""
Optimized Parquet Flooring Detector for Linux
Enhanced version with better performance, error handling, and Linux compatibility
"""

import os
import sys
import logging
import argparse
import json
import time
import signal
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from queue import Queue, Empty
from typing import List, Tuple, Dict, Optional, Union
import random

# Third-party imports with error handling
try:
    import pandas as pd
    import numpy as np
    import requests
    from PIL import Image
    import cv2
    from bs4 import BeautifulSoup
    import psutil
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import TimeoutException, WebDriverException
except ImportError as e:
    print(f"Missing required dependency: {e}")
    print("Please install all dependencies: pip install -r requirements.txt")
    sys.exit(1)

# Enhanced logging configuration for Linux
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('parquet_detector.log')
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class DetectionResult:
    """Data class for storing detection results."""
    url: str
    confidence: float
    has_chevron: bool
    geometry_score: float
    wood_score: float
    line_count: int
    chevron_lines: int
    error: Optional[str] = None

@dataclass
class ProcessingConfig:
    """Configuration class for processing parameters."""
    csv_file: str = 'land-registry-data.csv'
    rightmove_base_url: str = 'https://www.rightmove.co.uk/house-prices/'
    confidence_threshold: float = 0.6
    bedrooms_filter: int = 4
    year_filter: str = '2023'
    max_rightmove_threads: int = 3
    checkpoint_interval: int = 50
    checkpoint_file: str = 'parquet_detector_checkpoint.json'
    max_workers: int = 4
    save_interval: int = 300  # 5 minutes

class LinuxCompatibleSelenium:
    """Linux-compatible Selenium WebDriver with better error handling."""
    
    def __init__(self, headless: bool = True):
        self.driver = None
        self.headless = headless
        self._setup_driver()
    
    def _setup_driver(self):
        """Setup Chrome WebDriver with Linux-specific options."""
        try:
            chrome_options = Options()
            if self.headless:
                chrome_options.add_argument('--headless')
            
            # Linux-specific options
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--disable-extensions')
            chrome_options.add_argument('--disable-plugins')
            chrome_options.add_argument('--disable-images')
            chrome_options.add_argument('--disable-javascript')
            chrome_options.add_argument('--user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36')
            
            # Try to find Chrome in common Linux locations
            chrome_paths = [
                '/usr/bin/google-chrome',
                '/usr/bin/chromium-browser',
                '/usr/bin/chromium',
                '/snap/bin/chromium'
            ]
            
            for path in chrome_paths:
                if os.path.exists(path):
                    chrome_options.binary_location = path
                    break
            
            self.driver = webdriver.Chrome(options=chrome_options)
            logger.info("Selenium WebDriver initialized successfully")
            
        except Exception as e:
            logger.warning(f"Failed to initialize Selenium: {e}")
            self.driver = None
    
    def extract_data(self, url: str, timeout: int = 30) -> Optional[Dict]:
        """Extract data using Selenium with better error handling."""
        if not self.driver:
            return None
        
        try:
            logger.info(f"Loading page with Selenium: {url}")
            self.driver.get(url)
            
            # Wait for PAGE_MODEL with retries
            wait = WebDriverWait(self.driver, timeout)
            
            for attempt in range(3):
                try:
                    wait.until(lambda driver: driver.execute_script("return typeof window.PAGE_MODEL !== 'undefined'"))
                    page_model = self.driver.execute_script("return window.PAGE_MODEL")
                    
                    if page_model and isinstance(page_model, dict):
                        # Look for properties in various possible locations
                        properties = self._extract_properties(page_model)
                        if properties:
                            return {'properties': properties}
                    
                    time.sleep(2)
                    
                except TimeoutException:
                    if attempt < 2:
                        time.sleep(3)
                        continue
                    break
            
            return None
            
        except Exception as e:
            logger.error(f"Selenium error for {url}: {e}")
            return None
    
    def _extract_properties(self, page_model: Dict) -> Optional[List]:
        """Extract properties from PAGE_MODEL with multiple fallback strategies."""
        # Try different possible property locations
        property_locations = [
            ('searchResult', 'properties'),
            ('searchResults', 'properties'),
            ('properties',),
            ('data', 'properties')
        ]
        
        for location in property_locations:
            try:
                current = page_model
                for key in location:
                    if isinstance(current, dict) and key in current:
                        current = current[key]
                    else:
                        current = None
                        break
                
                if current and isinstance(current, list):
                    logger.info(f"Found properties in {' -> '.join(location)}")
                    return current
            except Exception:
                continue
        
        return None
    
    def cleanup(self):
        """Clean up Selenium resources."""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Selenium WebDriver closed")
            except Exception as e:
                logger.warning(f"Error closing WebDriver: {e}")

class OptimizedChevronDetector:
    """Optimized chevron detector with Linux-specific optimizations."""
    
    def __init__(self, confidence_threshold: float = 0.6):
        self.confidence_threshold = confidence_threshold
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
        })
        
        # Optimized detection parameters
        self.chevron_angles = [30, 45, 60, 120, 135, 150]
        self.angle_tolerance = 10
    
    def download_image(self, url: str, timeout: int = 10) -> Optional[np.ndarray]:
        """Download and convert image with Linux-optimized error handling."""
        try:
            response = self.session.get(url, timeout=timeout, stream=True)
            response.raise_for_status()
            
            # Use PIL for better Linux compatibility
            image = Image.open(io.BytesIO(response.content))
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Convert to numpy array for OpenCV
            cv_image = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            return cv_image
            
        except Exception as e:
            logger.error(f"Failed to download image from {url}: {str(e)}")
            return None
    
    def detect_chevron(self, image: np.ndarray) -> DetectionResult:
        """Main detection function with optimized processing."""
        if image is None:
            return DetectionResult(
                url="", confidence=0.0, has_chevron=False,
                geometry_score=0.0, wood_score=0.0,
                line_count=0, chevron_lines=0,
                error="Invalid image"
            )
        
        try:
            # Optimized preprocessing
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Resize for performance
            height, width = gray.shape
            if max(width, height) > 800:
                scale = 800 / max(width, height)
                new_width = int(width * scale)
                new_height = int(height * scale)
                gray = cv2.resize(gray, (new_width, new_height))
            
            # Enhanced edge detection
            edges = cv2.Canny(gray, 50, 150)
            
            # Line detection with optimized parameters
            lines = cv2.HoughLinesP(
                edges, rho=1, theta=np.pi/180,
                threshold=50, minLineLength=30, maxLineGap=10
            )
            
            if lines is None:
                return DetectionResult(
                    url="", confidence=0.0, has_chevron=False,
                    geometry_score=0.0, wood_score=0.0,
                    line_count=0, chevron_lines=0
                )
            
            # Analyze patterns
            pattern_analysis = self._analyze_patterns(lines)
            wood_score = self._detect_wood_texture(gray)
            
            # Calculate confidence
            final_confidence = (
                pattern_analysis['chevron_score'] * 0.7 +
                wood_score * 0.3
            )
            
            has_chevron = final_confidence >= self.confidence_threshold
            
            return DetectionResult(
                url="",
                confidence=final_confidence,
                has_chevron=has_chevron,
                geometry_score=pattern_analysis['chevron_score'],
                wood_score=wood_score,
                line_count=int(pattern_analysis['line_count']),
                chevron_lines=int(pattern_analysis.get('chevron_lines', 0))
            )
            
        except Exception as e:
            logger.error(f"Error in detection: {e}")
            return DetectionResult(
                url="", confidence=0.0, has_chevron=False,
                geometry_score=0.0, wood_score=0.0,
                line_count=0, chevron_lines=0,
                error=str(e)
            )
    
    def _analyze_patterns(self, lines: np.ndarray) -> Dict[str, float]:
        """Analyze line patterns for chevron detection."""
        angles = []
        for line in lines:
            x1, y1, x2, y2 = line[0]
            angle = np.arctan2(y2 - y1, x2 - x1) * 180 / np.pi
            angles.append(abs(angle))
        
        angles = np.array(angles)
        
        # Count chevron matches
        chevron_matches = 0
        for target_angle in self.chevron_angles:
            matching = np.sum(
                (angles >= target_angle - self.angle_tolerance) & 
                (angles <= target_angle + self.angle_tolerance)
            )
            chevron_matches += matching
        
        total_lines = len(lines)
        chevron_score = chevron_matches / total_lines if total_lines > 0 else 0
        
        return {
            'chevron_score': min(chevron_score, 1.0),
            'line_count': total_lines,
            'chevron_lines': chevron_matches
        }
    
    def _detect_wood_texture(self, image: np.ndarray) -> float:
        """Detect wood texture using optimized methods."""
        try:
            # Simple variance-based texture detection
            kernel = np.ones((15, 15), np.float32) / 225
            local_mean = cv2.filter2D(image.astype(np.float32), -1, kernel)
            local_sqr_mean = cv2.filter2D((image.astype(np.float32))**2, -1, kernel)
            local_variance = local_sqr_mean - local_mean**2
            local_std = np.sqrt(np.maximum(local_variance, 0))
            
            variance_score = np.mean(local_std) / 255.0
            return min(variance_score * 2, 1.0)
            
        except Exception:
            return 0.0

class LinuxPropertyProcessor:
    """Linux-optimized property data processor."""
    
    @staticmethod
    def load_or_create_pickle(csv_file: str) -> pd.DataFrame:
        """Load data from pickle or create from CSV with Linux path handling."""
        pickle_file = csv_file.replace('.csv', '.pkl')
        
        try:
            with open(pickle_file, 'rb') as f:
                df = pickle.load(f)
                logger.info(f"Loaded pickled data from {pickle_file}")
                return df
        except (FileNotFoundError, EOFError):
            if not os.path.exists(csv_file):
                raise FileNotFoundError(f"CSV file {csv_file} not found")
            
            df = pd.read_csv(csv_file, low_memory=False)
            
            # Save pickle for future use
            with open(pickle_file, 'wb') as f:
                pickle.dump(df, f)
            logger.info(f"Created new pickle file from {csv_file}")
            return df
    
    @staticmethod
    def extract_address(row: pd.Series) -> Optional[str]:
        """Extract and clean address from row data."""
        try:
            if 'house_number' not in row or 'additional1' not in row:
                return None
            
            # Check house_number first
            if pd.notna(row['house_number']):
                house_number = str(row['house_number']).strip()
                
                # Skip flats
                if 'flat' in house_number.lower():
                    return None
                
                # Extract number
                number_match = re.search(r'\b(\d+[a-zA-Z]*)\b', house_number)
                if number_match:
                    return number_match.group(1)
                
                # Check additional1 if house_number is text
                if pd.notna(row['additional1']):
                    additional1 = str(row['additional1']).strip()
                    if 'flat' not in additional1.lower():
                        number_match = re.search(r'\b(\d+[a-zA-Z]*)\b', additional1)
                        if number_match:
                            return number_match.group(1)
                
                return house_number.split(',')[0].strip()
            
            # Check additional1 if house_number is empty
            elif pd.notna(row['additional1']):
                additional1 = str(row['additional1']).strip()
                if 'flat' not in additional1.lower():
                    return additional1.split(',')[0].strip()
            
            return None
            
        except Exception as e:
            logger.error(f"Error extracting address: {e}")
            return None

class LinuxResourceMonitor:
    """Linux-specific resource monitoring and optimization."""
    
    @staticmethod
    def get_optimal_workers() -> int:
        """Determine optimal number of worker threads for Linux."""
        try:
            cpu_count = os.cpu_count() or 4
            memory = psutil.virtual_memory()
            
            # Linux-specific optimization
            if memory.percent > 90:
                return max(1, cpu_count // 4)
            elif memory.percent > 75:
                return max(2, cpu_count // 2)
            else:
                return max(2, cpu_count - 1)
        except Exception:
            return 4
    
    @staticmethod
    def monitor_system_health() -> Dict[str, float]:
        """Monitor Linux system health metrics."""
        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            return {
                'cpu_percent': cpu_percent,
                'memory_percent': memory.percent,
                'disk_percent': disk.percent
            }
        except Exception as e:
            logger.warning(f"Error monitoring system health: {e}")
            return {'cpu_percent': 0, 'memory_percent': 0, 'disk_percent': 0}

def main():
    """Main execution function with Linux optimizations."""
    parser = argparse.ArgumentParser(description='Linux-optimized Parquet Flooring Detector')
    parser.add_argument('--auto-resume', choices=['yes', 'no'], 
                       help='Automatically resume from checkpoint')
    parser.add_argument('--config', type=str, default='config.json',
                       help='Configuration file path')
    args = parser.parse_args()
    
    try:
        # Load configuration
        config = ProcessingConfig()
        
        # Initialize components
        logger.info("Initializing Linux-optimized components...")
        selenium_driver = LinuxCompatibleSelenium(headless=True)
        detector = OptimizedChevronDetector(config.confidence_threshold)
        data_processor = LinuxPropertyProcessor()
        
        # Get optimal worker count for Linux
        optimal_workers = LinuxResourceMonitor.get_optimal_workers()
        logger.info(f"Using {optimal_workers} worker threads (Linux-optimized)")
        
        # Main processing logic would go here
        # (This is a simplified version - the full implementation would include
        # the property processing, image analysis, and result saving logic)
        
        logger.info("Linux-optimized parquet detector initialized successfully")
        
    except Exception as e:
        logger.error(f"Error in main: {e}")
        sys.exit(1)
    finally:
        if 'selenium_driver' in locals():
            selenium_driver.cleanup()

if __name__ == "__main__":
    main()

