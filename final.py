from bs4 import BeautifulSoup
import pandas as pd
import pickle
import re
import requests
import json
import cv2
import numpy as np
from PIL import Image
import io
import os
from typing import List, Tuple, Dict, Optional
import logging
from urllib.parse import urlparse
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
import psutil  # Add this import for system monitoring
import threading
from queue import Queue, Empty
from functools import partial
import random  # Add this import for jitter in backoff
import signal  # Add this import for signal handling
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
import argparse

# Enhanced logging configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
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


class RightmoveDataExtractor:
    """Enhanced data extraction from Rightmove with Selenium support."""
    
    def __init__(self, use_selenium=True, headless=True):
        self.use_selenium = use_selenium
        self.headless = headless
        self.driver = None
        
        if self.use_selenium:
            self._setup_selenium()
    
    def _setup_selenium(self):
        """Setup Selenium WebDriver."""
        try:
            chrome_options = Options()
            if self.headless:
                chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
            
            self.driver = webdriver.Chrome(options=chrome_options)
            logger.info("Selenium WebDriver initialized successfully")
        except Exception as e:
            logger.warning(f"Failed to initialize Selenium: {e}. Falling back to requests.")
            self.use_selenium = False
            self.driver = None
    
    def extract_with_selenium(self, url: str, timeout: int = 30) -> Optional[Dict]:
        """Extract data using Selenium with explicit waits for window.PAGE_MODEL."""
        if not self.driver:
            return None
            
        try:
            logger.info(f"Loading page with Selenium: {url}")
            self.driver.get(url)
            
            # Wait for window.PAGE_MODEL to be available
            wait = WebDriverWait(self.driver, timeout)
            
            # Check for PAGE_MODEL with retries
            for attempt in range(3):
                try:
                    # Wait and check for PAGE_MODEL
                    wait.until(lambda driver: driver.execute_script("return typeof window.PAGE_MODEL !== 'undefined'"))
                    
                    # Extract the PAGE_MODEL data
                    page_model = self.driver.execute_script("return window.PAGE_MODEL")
                    
                    if page_model:
                        logger.info("Successfully extracted window.PAGE_MODEL via Selenium")
                        
                        # Check for properties in searchResult
                        if 'searchResult' in page_model and 'properties' in page_model['searchResult']:
                            logger.info("Found properties in searchResult")
                            return {'properties': page_model['searchResult']['properties']}
                        elif 'searchResults' in page_model and 'properties' in page_model['searchResults']:
                            logger.info("Found properties in searchResults")
                            return {'properties': page_model['searchResults']['properties']}
                        else:
                            keys = list(page_model.keys()) if isinstance(page_model, dict) else []
                            logger.warning(f"PAGE_MODEL found but no properties. Keys: {keys}")
                            
                            # Debug searchResult structure
                            if 'searchResult' in page_model:
                                search_keys = list(page_model['searchResult'].keys()) if isinstance(page_model['searchResult'], dict) else []
                                logger.debug(f"searchResult keys: {search_keys}")
                    
                    time.sleep(2)  # Wait a bit before retry
                    
                except TimeoutException:
                    logger.warning(f"Timeout waiting for PAGE_MODEL (attempt {attempt + 1})")
                    if attempt < 2:
                        time.sleep(3)  # Wait before retry
                        continue
                    break
            
            # If PAGE_MODEL method failed, try alternative JavaScript checks
            logger.info("Checking for alternative data sources...")
            
            # Check for any script tags with property data
            scripts_with_data = self.driver.execute_script("""
                var scripts = document.getElementsByTagName('script');
                var found = [];
                for (var i = 0; i < scripts.length; i++) {
                    if (scripts[i].textContent && 
                        (scripts[i].textContent.includes('properties') || 
                         scripts[i].textContent.includes('searchResult'))) {
                        found.push(scripts[i].textContent.substring(0, 200));
                    }
                }
                return found;
            """)
            
            if scripts_with_data:
                logger.info(f"Found {len(scripts_with_data)} scripts with potential property data")
                for i, script_preview in enumerate(scripts_with_data[:3]):
                    logger.debug(f"Script {i+1} preview: {script_preview}...")
            
            return None
            
        except WebDriverException as e:
            logger.error(f"Selenium error for {url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in Selenium extraction: {e}")
            return None
    
    def cleanup(self):
        """Clean up Selenium resources."""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Selenium WebDriver closed")
            except:
                pass


class RightmoveRateLimiter:
    """Manages rate limiting for Rightmove API requests."""
    
    def __init__(self, requests_per_minute=10, burst_limit=15):
        self.requests_per_minute = requests_per_minute
        self.burst_limit = burst_limit
        self.request_timestamps = []
        self.lock = threading.Lock()
        self.circuit_open = False
        self.circuit_reset_time = None
        self.consecutive_errors = 0
        self.error_threshold = 5
        self.circuit_reset_delay = 300  # 5 minutes
    
    def wait_if_needed(self):
        """Wait if we've exceeded our rate limits."""
        with self.lock:
            # Check if circuit breaker is open
            if self.circuit_open and self.circuit_reset_time is not None:
                current_time = time.time()
                if current_time < self.circuit_reset_time:
                    wait_time = self.circuit_reset_time - current_time
                    logger.warning(f"Circuit breaker active. Waiting {wait_time:.1f} seconds before trying again.")
                    time.sleep(wait_time)
                else:
                    logger.info("Circuit breaker reset. Resuming requests.")
                    self.circuit_open = False
                    self.consecutive_errors = 0
            
            now = time.time()
            # Clean up old timestamps
            self.request_timestamps = [ts for ts in self.request_timestamps if now - ts < 60]
            
            # If we've hit the burst limit, wait
            if len(self.request_timestamps) >= self.burst_limit:
                wait_time = 60 - (now - self.request_timestamps[0])
                if wait_time > 0:
                    logger.info(f"Rate limit approaching burst limit. Waiting {wait_time:.1f} seconds.")
                    time.sleep(wait_time + random.uniform(0.1, 1.0))  # Add jitter
                    # Recalculate after waiting
                    now = time.time()
                    self.request_timestamps = [ts for ts in self.request_timestamps if now - ts < 60]
            
            # Calculate time between requests to stay under rate limit
            if self.request_timestamps:
                # Calculate the time we need to wait to maintain our requests_per_minute
                time_between_requests = 60.0 / self.requests_per_minute
                time_since_last_request = now - self.request_timestamps[-1]
                
                if time_since_last_request < time_between_requests:
                    wait_time = time_between_requests - time_since_last_request
                    time.sleep(wait_time + random.uniform(0, 0.5))  # Add jitter
                    now = time.time()  # Update now after sleeping
            
            # Record this request
            self.request_timestamps.append(now)
    
    def record_success(self):
        """Record a successful request."""
        with self.lock:
            self.consecutive_errors = 0
    
    def record_error(self, status_code=None):
        """Record a failed request and possibly open the circuit breaker."""
        with self.lock:
            self.consecutive_errors += 1
            
            # If we get a specific rate limit error, open circuit immediately
            if status_code == 429:
                logger.warning("Received 429 Too Many Requests. Opening circuit breaker.")
                self.circuit_open = True
                self.circuit_reset_time = time.time() + self.circuit_reset_delay
                return
            
            # If we've had too many consecutive errors, open the circuit
            if self.consecutive_errors >= self.error_threshold:
                logger.warning(f"Consecutive errors ({self.consecutive_errors}) exceeded threshold. Opening circuit breaker.")
                self.circuit_open = True
                self.circuit_reset_time = time.time() + self.circuit_reset_delay



class EnhancedChevronDetector:
    """Enhanced chevron parquet flooring detector with improved accuracy."""
    
    def __init__(self, confidence_threshold: float = 0.6):
        self.confidence_threshold = confidence_threshold
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        
        # Enhanced pattern detection parameters
        self.chevron_angles = [30, 45, 60, 120, 135, 150]  # Common chevron angles
        self.angle_tolerance = 10  # Degrees of tolerance
    
    def download_image(self, url: str, timeout: int = 10) -> Optional[np.ndarray]:
        """Download and convert image with error handling."""
        try:
            response = self.session.get(url, timeout=timeout, stream=True)
            response.raise_for_status()
            
            image = Image.open(io.BytesIO(response.content))
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            cv_image = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            logger.debug(f"Successfully downloaded image from {url}")
            return cv_image
            
        except Exception as e:
            logger.error(f"Failed to download image from {url}: {str(e)}")
            return None
    
    def preprocess_image(self, image: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Enhanced preprocessing with multiple edge detection methods."""
        height, width = image.shape[:2]
        
        # Adaptive resizing
        max_dimension = 1200
        if max(width, height) > max_dimension:
            scale = max_dimension / max(width, height)
            new_width = int(width * scale)
            new_height = int(height * scale)
            image = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
        
        # Convert to grayscale
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        # Apply CLAHE for better contrast
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        
        # Multiple edge detection methods
        edges_canny = cv2.Canny(enhanced, 50, 150, apertureSize=3)
        
        # Sobel edge detection for additional patterns
        sobelx = cv2.Sobel(enhanced, cv2.CV_64F, 1, 0, ksize=3)
        sobely = cv2.Sobel(enhanced, cv2.CV_64F, 0, 1, ksize=3)
        edges_sobel = np.sqrt(sobelx**2 + sobely**2).astype(np.uint8)
        
        # Combine edge detection results
        edges = cv2.bitwise_or(edges_canny, edges_sobel)
        
        return enhanced, edges
    
    def detect_lines(self, edges: np.ndarray) -> List[Tuple[int, int, int, int]]:
        """Enhanced line detection with parameter optimization."""
        # Progressive Hough Transform with multiple parameter sets
        parameter_sets = [
            {'threshold': 50, 'minLineLength': 30, 'maxLineGap': 10},
            {'threshold': 40, 'minLineLength': 25, 'maxLineGap': 15},
            {'threshold': 60, 'minLineLength': 35, 'maxLineGap': 5},
        ]
        
        all_lines = []
        for params in parameter_sets:
            lines = cv2.HoughLinesP(
                edges,
                rho=1,
                theta=np.pi/180,
                threshold=params['threshold'],
                minLineLength=params['minLineLength'],
                maxLineGap=params['maxLineGap']
            )
            
            if lines is not None:
                for line in lines:
                    x1, y1, x2, y2 = line[0]
                    all_lines.append((x1, y1, x2, y2))
        
        # Remove duplicate lines
        return self._remove_duplicate_lines(all_lines)
    
    def _remove_duplicate_lines(self, lines: List[Tuple[int, int, int, int]], 
                               threshold: float = 10) -> List[Tuple[int, int, int, int]]:
        """Remove duplicate or very similar lines."""
        if not lines:
            return []
        
        unique_lines = []
        for line in lines:
            is_duplicate = False
            for unique_line in unique_lines:
                if self._lines_are_similar(line, unique_line, threshold):
                    is_duplicate = True
                    break
            if not is_duplicate:
                unique_lines.append(line)
        
        return unique_lines
    
    def _lines_are_similar(self, line1: Tuple, line2: Tuple, threshold: float) -> bool:
        """Check if two lines are similar."""
        x1a, y1a, x2a, y2a = line1
        x1b, y1b, x2b, y2b = line2
        
        # Check if endpoints are close
        dist1 = np.sqrt((x1a - x1b)**2 + (y1a - y1b)**2)
        dist2 = np.sqrt((x2a - x2b)**2 + (y2a - y2b)**2)
        
        return dist1 < threshold and dist2 < threshold
    
    def analyze_chevron_pattern(self, lines: List[Tuple[int, int, int, int]]) -> Dict[str, float]:
        """Enhanced chevron pattern analysis."""
        if not lines:
            return {'chevron_score': 0.0, 'line_count': 0, 'chevron_lines': 0}
        
        angles = []
        for x1, y1, x2, y2 in lines:
            angle = np.arctan2(y2 - y1, x2 - x1) * 180 / np.pi
            angles.append(abs(angle))
        
        angles = np.array(angles)
        
        # Count lines matching chevron angles
        chevron_matches = 0
        angle_groups = {}
        
        for target_angle in self.chevron_angles:
            matching = np.sum(
                (angles >= target_angle - self.angle_tolerance) & 
                (angles <= target_angle + self.angle_tolerance)
            )
            if matching > 0:
                angle_groups[target_angle] = matching
                chevron_matches += matching
        
        # Check for paired angles (characteristic of chevron)
        paired_score = 0
        for angle in [30, 45, 60]:
            if angle in angle_groups and (180 - angle) in angle_groups:
                paired_score += min(angle_groups[angle], angle_groups[180 - angle])
        
        total_lines = len(lines)
        chevron_score = (chevron_matches / total_lines * 0.7 + 
                        paired_score / total_lines * 0.3) if total_lines > 0 else 0
        
        return {
            'chevron_score': min(chevron_score, 1.0),
            'line_count': total_lines,
            'chevron_lines': chevron_matches,
            'paired_lines': paired_score
        }
    
    def detect_wood_texture(self, image: np.ndarray) -> float:
        """Enhanced wood texture detection using multiple features."""
        # Gabor filters for texture analysis
        ksize = 31
        sigma = 4.0
        theta_list = np.arange(0, np.pi, np.pi / 4)
        
        gabor_responses = []
        for theta in theta_list:
            kernel = cv2.getGaborKernel((ksize, ksize), sigma, theta, 10.0, 0.5, 0)
            filtered = cv2.filter2D(image, cv2.CV_32F, kernel)
            gabor_responses.append(np.var(filtered))
        
        # Wood typically has directional texture
        texture_directionality = np.std(gabor_responses) / (np.mean(gabor_responses) + 1e-6)
        
        # Local binary patterns for texture classification
        kernel = np.ones((15, 15), np.float32) / 225
        local_mean = cv2.filter2D(image.astype(np.float32), -1, kernel)
        local_sqr_mean = cv2.filter2D((image.astype(np.float32))**2, -1, kernel)
        local_variance = local_sqr_mean - local_mean**2
        local_std = np.sqrt(np.maximum(local_variance, 0))
        
        # Combine metrics
        variance_score = np.mean(local_std) / 255.0
        wood_score = (variance_score * 0.6 + min(texture_directionality, 1.0) * 0.4)
        
        return min(wood_score * 2, 1.0)  # Scale and cap
    
    def detect_chevron(self, image: np.ndarray) -> DetectionResult:
        """Main detection function with comprehensive analysis."""
        if image is None:
            return DetectionResult(
                url="", confidence=0.0, has_chevron=False,
                geometry_score=0.0, wood_score=0.0,
                line_count=0, chevron_lines=0,
                error="Invalid image"
            )
        
        try:
            # Preprocess
            gray, edges = self.preprocess_image(image)
            
            # Detect lines
            lines = self.detect_lines(edges)
            
            # Analyze patterns
            pattern_analysis = self.analyze_chevron_pattern(lines)
            
            # Detect texture
            wood_score = self.detect_wood_texture(gray)
            
            # Calculate final confidence
            geometry_weight = 0.6
            texture_weight = 0.4
            
            final_confidence = (
                pattern_analysis['chevron_score'] * geometry_weight +
                wood_score * texture_weight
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
    
    def process_urls_parallel(self, urls: List[str], max_workers: int = 5,
                            delay: float = 0.5) -> List[DetectionResult]:
        """Process multiple URLs in parallel with rate limiting."""
        results = []
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_url = {}
            
            for i, url in enumerate(urls):
                # Rate limiting
                if i > 0 and i % max_workers == 0:
                    time.sleep(delay)
                
                future = executor.submit(self._process_single_url, url)
                future_to_url[future] = url
            
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    result = future.result(timeout=30)
                    result.url = url
                    results.append(result)
                except Exception as e:
                    logger.error(f"Error processing {url}: {e}")
                    results.append(DetectionResult(
                        url=url, confidence=0.0, has_chevron=False,
                        geometry_score=0.0, wood_score=0.0,
                        line_count=0, chevron_lines=0,
                        error=str(e)
                    ))
        
        return results
    
    def _process_single_url(self, url: str) -> DetectionResult:
        """Process a single URL."""
        image = self.download_image(url)
        if image is None:
            return DetectionResult(
                url=url, confidence=0.0, has_chevron=False,
                geometry_score=0.0, wood_score=0.0,
                line_count=0, chevron_lines=0,
                error="Failed to download image"
            )
        
        result = self.detect_chevron(image)
        result.url = url
        return result
    
    def generate_report(self, results: List[DetectionResult]) -> str:
        """Generate comprehensive analysis report."""
        total_images = len(results)
        successful_analyses = [r for r in results if r.error is None]
        failed_analyses = [r for r in results if r.error is not None]
        chevron_images = [r for r in successful_analyses if r.has_chevron]
        
        avg_confidence = np.mean([r.confidence for r in successful_analyses]) if successful_analyses else 0
        
        report = f"""
CHEVRON PARQUET FLOORING DETECTION REPORT
==========================================
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

SUMMARY STATISTICS
------------------
Total images analyzed: {total_images}
Successful analyses: {len(successful_analyses)}
Failed analyses: {len(failed_analyses)}
Images with chevron patterns: {len(chevron_images)}
Detection rate: {(len(chevron_images)/len(successful_analyses)*100 if successful_analyses else 0):.1f}%
Average confidence score: {avg_confidence:.3f}

CHEVRON PATTERN DETECTIONS
--------------------------"""
        
        for result in sorted(chevron_images, key=lambda x: x.confidence, reverse=True):
            report += f"""
URL: {result.url}
Confidence: {result.confidence:.3f}
Geometry Score: {result.geometry_score:.3f}
Wood Texture Score: {result.wood_score:.3f}
Lines Detected: {result.line_count}
Chevron Lines: {result.chevron_lines}
"""
        
        if failed_analyses:
            report += """

FAILED ANALYSES
---------------"""
            for result in failed_analyses:
                report += f"""
URL: {result.url}
Error: {result.error}
"""
        
        return report


class PropertyDataProcessor:
    """Handles land registry data processing."""
    
    @staticmethod
    def load_or_create_pickle(csv_file: str) -> pd.DataFrame:
        """Load data from pickle or create from CSV."""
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
            with open(pickle_file, 'wb') as f:
                pickle.dump(df, f)
            logger.info(f"Created new pickle file from {csv_file}")
            return df
    
    @staticmethod
    def extract_address(row: pd.Series) -> Optional[str]:
        """Extract and clean address from row data following specific rules."""
        if 'house_number' not in row or 'additional1' not in row:
            logger.error(f"Row missing required fields: {row}")
            return None
            
        # Check house_number
        if pd.notna(row['house_number']):
            house_number = str(row['house_number']).strip()
            
            # Skip if contains 'flat' or 'FLAT'
            if 'flat' in house_number.lower():
                return None
                
            # Check for number with optional suffix
            number_match = re.search(r'\b(\d+[a-zA-Z]*)\b', house_number)
            if number_match:
                return number_match.group(1)
                
            # If house_number is just text (no number), check additional1
            if pd.notna(row['additional1']):
                additional1 = str(row['additional1']).strip()
                
                # Skip if contains 'flat' or 'FLAT'
                if 'flat' in additional1.lower():
                    return None
                    
                # Check for number with optional suffix in additional1
                number_match = re.search(r'\b(\d+[a-zA-Z]*)\b', additional1)
                if number_match:
                    return number_match.group(1)
                    
                # If still no match, return house_number without commas
                return house_number.split(',')[0].strip()
            else:
                # If additional1 is empty, return house_number without commas
                return house_number.split(',')[0].strip()
        
        # If house_number is empty, check additional1
        elif pd.notna(row['additional1']):
            additional1 = str(row['additional1']).strip()
            
            # Skip if contains 'flat' or 'FLAT'
            if 'flat' in additional1.lower():
                return None
                
            # Return additional1 without commas
            return additional1.split(',')[0].strip()
        
        # Both fields are empty
        logger.error(f"Both house_number and additional1 are empty or NaN: {row}")
        return None


def save_image_with_parquet(url: str, door: str, postcode: str, confidence: float):
    """Save image with parquet flooring to file."""
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        
        # Create directory if it doesn't exist
        save_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parquet_images")
        os.makedirs(save_dir, exist_ok=True)
        
        # Extract filename from URL
        url_parts = urlparse(url)
        filename = os.path.basename(url_parts.path)
        
        # Create a unique filename with door, postcode and confidence
        safe_postcode = postcode.replace(' ', '_')
        output_filename = f"{door}_{safe_postcode}_{confidence:.2f}_{filename}"
        output_path = os.path.join(save_dir, output_filename)
        
        # Save the image
        with open(output_path, 'wb') as f:
            f.write(response.content)
            
        logger.info(f"Saved parquet image to {output_path}")
        return output_path
    except Exception as e:
        logger.error(f"Failed to save image {url}: {e}")
        return None


def process_single_row(idx, row, config, data_processor, rightmove_extractor, detector, results_queue, error_queue, rate_limiter_lock):
    """Process a single row from the CSV file with improved error handling."""
    try:
        logger.info(f"Processing row {idx}")
        
        # Extract door (house identifier)
        door = data_processor.extract_address(row)
        if not door:
            logger.debug(f"Skipping row {idx}: no valid door identifier")
            return
        
        # Check postcode
        if 'postcode' not in row or pd.isna(row['postcode']):
            logger.debug(f"Skipping row {idx}: missing postcode")
            return
        
        postcode = str(row['postcode']).strip()
        postcode_url = postcode.replace(' ', '-').lower()
        
        # Log what we're processing
        logger.info(f"Processing door: '{door}' postcode: '{postcode}'")
        
        # Get Rightmove data - this already has rate limiting built in
        url = f"{config['rightmove_base_url']}{postcode_url}.html"
        logger.info(f"Requesting data from {url}")
        
        # Get search results with retry logic and rate limiting
        html_content = rightmove_extractor.get_search_results(url)
        if not html_content:
            logger.warning(f"No content retrieved for {url}")
            error_queue.put(f"Failed to get content for {door}, {postcode}: {url}")
            return
        
        # Extract property data
        property_data = rightmove_extractor.extract_property_data(html_content, url)
        if not property_data:
            logger.warning(f"Could not extract property data for {door}, {postcode}")
            error_queue.put(f"Failed to extract property data for {door}, {postcode}")
            return
        
        # Check for matching house in search results
        found_parquet = False
        results = []
        
        # Loop through properties in search results
        if 'properties' in property_data:
            for house in property_data['properties']:
                # Check address matches
                house_address = house.get('address', '').split(',')[0].lower().strip()
                
                if house_address == door.lower().strip():
                    # Check bedrooms filter
                    if house.get('bedrooms') != config['bedrooms_filter']:
                        continue
                        
                    # Check for transactions in target year
                    for transaction in house.get('transactions', []):
                        if config['year_filter'] in transaction.get('dateSold', ''):
                            # Get image URLs
                            image_info = house.get('imageInfo', {})
                            count = image_info.get('count', 0)
                            base_url = image_info.get('unsizedUrl', '')
                            
                            if not base_url:
                                continue
                            
                            # Process each image
                            for i in range(count):
                                if i == 0:
                                    image_number = '_00_'
                                elif i < 10:
                                    image_number = f'_0{i}_'
                                else:
                                    image_number = f'_{i}_'
                                    
                                # Construct image URL
                                image_url = base_url.replace('_00_', image_number)
                                
                                # Analyze image for parquet flooring
                                logger.info(f"Analyzing image {i+1}/{count}: {image_url}")
                                
                                # Download image
                                image = detector.download_image(image_url)
                                if image is None:
                                    logger.warning(f"Failed to download image: {image_url}")
                                    continue
                                
                                # Detect parquet flooring
                                result = detector.detect_chevron(image)
                                
                                # Record results
                                result_row = {
                                    'door': door,
                                    'postcode': postcode,
                                    'image_url': image_url,
                                    'has_parquet': result.has_chevron,
                                    'confidence': result.confidence,
                                    'saved_path': None
                                }
                                
                                # If parquet detected, save the image and stop processing more images
                                if result.has_chevron:
                                    saved_path = save_image_with_parquet(
                                        image_url, door, postcode, result.confidence
                                    )
                                    result_row['saved_path'] = saved_path
                                    found_parquet = True
                                    logger.info(f"Found parquet flooring: {door}, {postcode}, confidence: {result.confidence:.3f}")
                                    
                                    # Add result to the results list
                                    results.append(result_row)
                                    
                                    # Stop processing more images and move to next property
                                    break
                                else:
                                    # Add result to the results list if not breaking
                                    results.append(result_row)
                        
                            # If we found parquet, no need to check other transactions
                            if found_parquet:
                                break
                    
                # If we found parquet, no need to check other houses with same address
                if found_parquet:
                    break
        
        if not found_parquet:
            logger.info(f"No parquet flooring detected for {door}, {postcode}")
        
        # Add results to the queue
        for result in results:
            results_queue.put(result)
            
    except Exception as e:
        logger.error(f"Error processing row {idx}: {e}", exc_info=True)
        error_queue.put(f"Error processing row {idx}: {e}")


def get_optimal_workers():
    """Determine optimal number of worker threads based on system resources."""
    cpu_count = os.cpu_count() or 4
    memory_percent = psutil.virtual_memory().percent
    
    # Adjust worker count based on memory usage
    if memory_percent > 90:
        return max(1, cpu_count // 4)  # Very low if memory is critical
    elif memory_percent > 75:
        return max(2, cpu_count // 2)  # Reduced workers if memory is high
    else:
        return max(2, cpu_count - 1)  # Leave one CPU core free


def monitor_resources(executor, max_workers_ref):
    """Monitor system resources and adjust worker count."""
    while True:
        try:
            # Check CPU and memory usage
            cpu_percent = psutil.cpu_percent(interval=5)
            memory_percent = psutil.virtual_memory().percent
            
            # Log current resource usage
            logger.debug(f"Resource monitor: CPU: {cpu_percent}%, Memory: {memory_percent}%")
            
            optimal_workers = get_optimal_workers()
            current_workers = max_workers_ref[0]
            
            # Adjust worker count if needed
            if optimal_workers != current_workers:
                logger.info(f"Adjusting worker count from {current_workers} to {optimal_workers} based on system resources")
                # Update the reference value (thread-safe)
                max_workers_ref[0] = optimal_workers
                
                # Note: ThreadPoolExecutor doesn't allow dynamic resizing
                # The next batch of tasks will use the new worker count
                
            # Sleep before next check
            time.sleep(30)
        except Exception as e:
            logger.error(f"Error in resource monitor: {e}")
            time.sleep(60)  # Longer sleep on error


class GracefulInterruptHandler:
    """Handles keyboard interrupts (Ctrl+C) gracefully."""
    
    def __init__(self):
        self.shutdown_requested = False
        self.original_sigint = None
        self.original_sigterm = None
    
    def __enter__(self):
        # Store original signal handlers and set our own
        self.original_sigint = signal.getsignal(signal.SIGINT)
        self.original_sigterm = signal.getsignal(signal.SIGTERM)
        signal.signal(signal.SIGINT, self.request_shutdown)
        signal.signal(signal.SIGTERM, self.request_shutdown)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        # Restore original signal handlers
        signal.signal(signal.SIGINT, self.original_sigint)
        signal.signal(signal.SIGTERM, self.original_sigterm)
        if self.shutdown_requested and exc_type is KeyboardInterrupt:
            # Don't propagate KeyboardInterrupt if we handled it
            return True
    
    def request_shutdown(self, signum, frame):
        """Request a graceful shutdown."""
        print("\nShutdown requested! Finishing current tasks and saving results. Please wait...")
        self.shutdown_requested = True
        
        # If user presses Ctrl+C again, use original handler
        if signum == signal.SIGINT:
            signal.signal(signal.SIGINT, self.force_shutdown)
    
    def force_shutdown(self, signum, frame):
        """Force immediate shutdown on second interrupt."""
        print("\nForced shutdown! Results may be incomplete.")
        # Use original handler
        if self.original_sigint is not None and self.original_sigint != signal.SIG_IGN:
            signal.signal(signal.SIGINT, self.original_sigint)
            signal.raise_signal(signal.SIGINT)


def save_results(results_df, errors, results_file, error_file):
    """Save current results to disk."""
    try:
        # Ensure results directory exists
        os.makedirs(os.path.dirname(results_file), exist_ok=True)
        
        # Save results dataframe
        results_df.to_csv(results_file, index=False)
        
        # Save errors
        with open(error_file, 'w') as f:
            for error in errors:
                f.write(f"{error}\n")
        
        logger.info(f"Results saved to {results_file}")
        logger.info(f"Errors saved to {error_file}")
        
        # Print summary
        parquet_count = len(results_df[results_df['has_parquet'] == True])
        print(f"\nSaved progress: Found {parquet_count} images with parquet flooring so far")
        print(f"Results saved to {results_file}")
    except Exception as e:
        logger.error(f"Error saving results: {e}")
        print(f"Error saving results: {e}")


def save_checkpoint(checkpoint_file, next_idx, timestamp, results_file, error_file):
    """Save current progress to a checkpoint file."""
    try:
        checkpoint_data = {
            'next_idx': next_idx,
            'timestamp': timestamp,
            'results_file': results_file,
            'error_file': error_file,
            'saved_at': datetime.now().isoformat()
        }
        
        with open(checkpoint_file, 'w') as f:
            json.dump(checkpoint_data, f, indent=2)
        
        logger.info(f"Checkpoint saved: Next row to process is {next_idx}")
    except Exception as e:
        logger.error(f"Failed to save checkpoint: {e}")


def load_checkpoint(checkpoint_file):
    """Load the latest checkpoint if it exists."""
    try:
        if os.path.exists(checkpoint_file):
            with open(checkpoint_file, 'r') as f:
                return json.load(f)
        return None
    except Exception as e:
        logger.error(f"Failed to load checkpoint: {e}")
        return None


def ask_to_resume(auto_resume=None):
    """Ask the user if they want to resume from checkpoint."""
    if auto_resume is not None:
        return auto_resume
    
    while True:
        response = input("Resume from last checkpoint? (y/n): ").strip().lower()
        if response in ['y', 'yes']:
            return True
        elif response in ['n', 'no']:
            return False
        print("Please enter 'y' or 'n'")


def main():
    """Main execution function with checkpoint support for resuming interrupted runs."""
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Parquet flooring detector')
    parser.add_argument('--auto-resume', choices=['yes', 'no'], 
                       help='Automatically resume from checkpoint (yes/no)')
    args = parser.parse_args()
    
    # Convert argument to boolean
    auto_resume = None
    if args.auto_resume:
        auto_resume = args.auto_resume.lower() == 'yes'
    
    try:
        # Configuration
        config = {
            'csv_file': 'land-registry-data.csv',
            'rightmove_base_url': 'https://www.rightmove.co.uk/house-prices/',
            'confidence_threshold': 0.6,
            'bedrooms_filter': 4,
            'year_filter': '2023',
            'max_rightmove_threads': 3,  # Limit concurrent Rightmove requests
            'checkpoint_interval': 50,    # Save checkpoint every N rows
            'checkpoint_file': 'parquet_detector_checkpoint.json'
        }
        
        # Check for existing checkpoint
        checkpoint = load_checkpoint(config['checkpoint_file'])
        resume_processing = False
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        if checkpoint:
            print(f"\nFound checkpoint from {checkpoint['saved_at']}")
            print(f"Last processed up to row {checkpoint['next_idx']} of the CSV file")
            print(f"Previous results saved to {checkpoint['results_file']}")
            
            resume_processing = ask_to_resume(auto_resume)
            
            if resume_processing:
                print(f"Resuming from row {checkpoint['next_idx']}")
                timestamp = checkpoint['timestamp']  # Use the same timestamp for consistency
            else:
                print("Starting fresh run")
                # Delete old checkpoint to avoid confusion
                try:
                    os.remove(config['checkpoint_file'])
                except Exception:
                    pass
        
        # Initialize components
        logger.info("Initializing components...")
        data_processor = PropertyDataProcessor()
        rightmove_extractor = RightmoveDataExtractor(use_selenium=True, headless=True)
        detector = EnhancedChevronDetector(config['confidence_threshold'])
        
        # Create a lock for coordinating Rightmove requests
        rate_limiter_lock = threading.Lock()
        
        # Create results directory
        results_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
        os.makedirs(results_dir, exist_ok=True)
        
        # Prepare results tracking
        if resume_processing and checkpoint is not None:
            results_file = checkpoint['results_file']
            error_file = checkpoint['error_file']
            next_idx_start = checkpoint['next_idx']
        else:
            results_file = os.path.join(results_dir, f'parquet_detection_results_{timestamp}.csv')
            error_file = os.path.join(results_dir, f'processing_errors_{timestamp}.txt')
            next_idx_start = 0
        
        # Create or load results dataframe
        results_columns = ['door', 'postcode', 'image_url', 'has_parquet', 'confidence', 'saved_path']
        if resume_processing and os.path.exists(results_file):
            try:
                results_df = pd.read_csv(results_file)
                logger.info(f"Loaded existing results from {results_file}")
            except Exception as e:
                logger.error(f"Failed to load existing results, starting fresh: {e}")
                results_df = pd.DataFrame(columns=results_columns)
        else:
            results_df = pd.DataFrame(columns=results_columns)
        
        # Load errors if resuming
        errors = []
        if resume_processing and os.path.exists(error_file):
            try:
                with open(error_file, 'r') as f:
                    errors = [line.strip() for line in f if line.strip()]
                logger.info(f"Loaded {len(errors)} existing errors")
            except Exception as e:
                logger.error(f"Failed to load existing errors: {e}")
        
        # Create thread-safe queues for results and errors
        results_queue = Queue()
        error_queue = Queue()
        
        # Determine optimal number of workers, but limit Rightmove connections
        initial_workers = min(get_optimal_workers(), config['max_rightmove_threads'])
        logger.info(f"Starting with {initial_workers} worker threads (limited by Rightmove connection limit)")
        
        # Create a mutable reference to max_workers for the monitor thread
        max_workers_ref = [initial_workers]
        
        # Create a partial function with fixed arguments
        process_row_func = partial(
            process_single_row,
            config=config,
            data_processor=data_processor,
            rightmove_extractor=rightmove_extractor,
            detector=detector,
            results_queue=results_queue,
            error_queue=error_queue,
            rate_limiter_lock=rate_limiter_lock
        )
        
        # Create graceful interrupt handler
        with GracefulInterruptHandler() as interrupt_handler:
            # Start resource monitoring thread
            monitor_thread = threading.Thread(
                target=monitor_resources,
                args=(None, max_workers_ref),
                daemon=True
            )
            monitor_thread.start()
            
            # Load property data
            logger.info("Loading property data...")
            houses_df = data_processor.load_or_create_pickle(config['csv_file'])
            logger.info(f"Loaded {len(houses_df)} property records")
            
            if resume_processing:
                print(f"Resuming processing from row {next_idx_start} of {len(houses_df)}")
            else:
                print(f"Starting processing with {initial_workers} worker threads")
            
            print("Press Ctrl+C once to stop gracefully (will finish current tasks)")
            print("Press Ctrl+C twice to force stop (may lose data)")
            
            # Process rows with dynamic thread pool sizing
            with ThreadPoolExecutor(max_workers=initial_workers) as executor:
                # Submit initial batch of tasks
                future_to_idx = {}
                batch_size = initial_workers * 2  # Start with 2x batch size
                next_idx = next_idx_start  # Start from the checkpoint if resuming
                
                def submit_next_batch():
                    nonlocal next_idx
                    current_workers = max_workers_ref[0]
                    
                    # Submit tasks up to the current batch size
                    end_idx = min(next_idx + current_workers, len(houses_df))
                    for idx in range(next_idx, end_idx):
                        future = executor.submit(process_row_func, idx, houses_df.iloc[idx])
                        future_to_idx[future] = idx
                    
                    old_next_idx = next_idx
                    next_idx = end_idx
                    logger.info(f"Submitted batch of {end_idx - old_next_idx} tasks (rows {old_next_idx} to {end_idx - 1})")
                    return next_idx < len(houses_df)
                
                # Submit initial batch
                has_more = submit_next_batch()
                
                # Process results and submit new tasks as old ones complete
                last_save_time = time.time()
                last_checkpoint_idx = next_idx_start
                
                try:
                    while (future_to_idx or has_more) and not interrupt_handler.shutdown_requested:
                        # Check for completed futures
                        done_futures = []
                        for future in list(future_to_idx.keys()):
                            if future.done():
                                done_futures.append(future)
                        
                        # Remove completed futures
                        for future in done_futures:
                            idx = future_to_idx.pop(future)
                            try:
                                # Check for exception
                                future.result()
                                
                                # Submit next batch if we have capacity and more rows
                                if has_more and len(future_to_idx) < max_workers_ref[0] and not interrupt_handler.shutdown_requested:
                                    has_more = submit_next_batch()
                                    
                                    # Save checkpoint periodically based on row count
                                    if next_idx - last_checkpoint_idx >= config['checkpoint_interval']:
                                        save_checkpoint(config['checkpoint_file'], next_idx, timestamp, 
                                                       results_file, error_file)
                                        last_checkpoint_idx = next_idx
                                
                            except Exception as e:
                                logger.error(f"Error in task for row {idx}: {e}")
                                errors.append(f"Error in task for row {idx}: {e}")
                        
                        # Process results queue
                        try:
                            while True:
                                result = results_queue.get_nowait()
                                results_df = pd.concat([results_df, pd.DataFrame([result])], ignore_index=True)
                                results_queue.task_done()
                        except Empty:
                            pass
                        
                        # Process error queue
                        try:
                            while True:
                                error = error_queue.get_nowait()
                                errors.append(error)
                                error_queue.task_done()
                        except Empty:
                            pass
                        
                        # Save interim results and checkpoint periodically
                        current_time = time.time()
                        if current_time - last_save_time > 300:  # Every 5 minutes
                            save_results(results_df, errors, results_file, error_file)
                            save_checkpoint(config['checkpoint_file'], next_idx, timestamp, 
                                           results_file, error_file)
                            last_save_time = current_time
                            last_checkpoint_idx = next_idx
                            logger.info(f"Saved interim results and checkpoint: {len(results_df)} records, next row {next_idx}")
                        
                        # Sleep briefly to avoid CPU spinning
                        time.sleep(0.1)
                
                except Exception as e:
                    logger.error(f"Error in main processing loop: {e}", exc_info=True)
                    errors.append(f"Error in main processing loop: {e}")
                    # Save checkpoint on error
                    save_checkpoint(config['checkpoint_file'], next_idx, timestamp, 
                                   results_file, error_file)
            
            # If shutdown was requested, save checkpoint and cancel remaining futures
            if interrupt_handler.shutdown_requested:
                logger.info("Shutdown requested, saving checkpoint and cancelling remaining tasks")
                save_checkpoint(config['checkpoint_file'], next_idx, timestamp, 
                               results_file, error_file)
                for future in list(future_to_idx.keys()):
                    future.cancel()
        
        # Process any remaining items in queues
        try:
            while not results_queue.empty():
                result = results_queue.get_nowait()
                results_df = pd.concat([results_df, pd.DataFrame([result])], ignore_index=True)
                results_queue.task_done()
        except Exception as e:
            logger.error(f"Error processing remaining results: {e}")
        
        try:
            while not error_queue.empty():
                error = error_queue.get_nowait()
                errors.append(error)
                error_queue.task_done()
        except Exception as e:
            logger.error(f"Error processing remaining errors: {e}")
        
        # Save final results
        save_results(results_df, errors, results_file, error_file)
        
        # Check if all rows were processed, if so, remove checkpoint
        if next_idx >= len(houses_df):
            logger.info("All rows processed, removing checkpoint file")
            try:
                os.remove(config['checkpoint_file'])
                print("Processing complete - checkpoint removed")
            except Exception as e:
                logger.error(f"Failed to remove checkpoint file: {e}")
        else:
            # Save final checkpoint
            save_checkpoint(config['checkpoint_file'], next_idx, timestamp, 
                           results_file, error_file)
            print(f"Processing paused at row {next_idx} - can be resumed later")
        
        # Print final summary
        parquet_count = len(results_df[results_df['has_parquet'] == True])
        print(f"\n{'='*60}")
        if interrupt_handler.shutdown_requested:
            print("PROCESSING INTERRUPTED")
        print(f"SUMMARY: Found {parquet_count} images with parquet flooring")
        print(f"Processed {min(next_idx, len(houses_df))} of {len(houses_df)} property records")
        print(f"Results saved to {results_file}")
        print(f"{'='*60}")
        
    except FileNotFoundError as e:
        logger.error(f"File not found: {e}")
        print(f"Error: {e}")
        print("Please ensure 'land-registry-data.csv' exists in the current directory")
    except Exception as e:
        logger.error(f"Unexpected error in main: {e}", exc_info=True)
        print(f"An unexpected error occurred: {e}")
        print("Check the log for more details")
    finally:
        # Clean up Selenium resources
        try:
            if 'rightmove_extractor' in locals() and rightmove_extractor is not None:
                rightmove_extractor.cleanup()
        except Exception as e:
            logger.warning(f"Error during cleanup: {e}")


if __name__ == "__main__":
    main()