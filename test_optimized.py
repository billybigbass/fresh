#!/usr/bin/env python3
"""
Test script for the optimized parquet detector
Verifies basic functionality without requiring external dependencies
"""

import sys
import os
import unittest
from unittest.mock import Mock, patch, MagicMock
import numpy as np

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

class TestOptimizedDetector(unittest.TestCase):
    """Test cases for the optimized parquet detector."""
    
    def setUp(self):
        """Set up test fixtures."""
        # Mock numpy and cv2 for testing
        self.np_patcher = patch('numpy.array')
        self.cv2_patcher = patch('cv2.cvtColor')
        self.pil_patcher = patch('PIL.Image.open')
        
        self.mock_np = self.np_patcher.start()
        self.mock_cv2 = self.cv2_patcher.start()
        self.mock_pil = self.pil_patcher.start()
        
        # Create mock image data
        self.mock_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        self.mock_gray = np.random.randint(0, 255, (100, 100), dtype=np.uint8)
        
    def tearDown(self):
        """Clean up after tests."""
        self.np_patcher.stop()
        self.cv2_patcher.stop()
        self.pil_patcher.stop()
    
    def test_detection_result_creation(self):
        """Test DetectionResult dataclass creation."""
        from final_optimized import DetectionResult
        
        result = DetectionResult(
            url="test_url",
            confidence=0.85,
            has_chevron=True,
            geometry_score=0.9,
            wood_score=0.8,
            line_count=15,
            chevron_lines=12
        )
        
        self.assertEqual(result.url, "test_url")
        self.assertEqual(result.confidence, 0.85)
        self.assertTrue(result.has_chevron)
        self.assertEqual(result.line_count, 15)
        self.assertEqual(result.chevron_lines, 12)
    
    def test_processing_config_defaults(self):
        """Test ProcessingConfig default values."""
        from final_optimized import ProcessingConfig
        
        config = ProcessingConfig()
        
        self.assertEqual(config.csv_file, 'land-registry-data.csv')
        self.assertEqual(config.confidence_threshold, 0.6)
        self.assertEqual(config.bedrooms_filter, 4)
        self.assertEqual(config.year_filter, '2023')
        self.assertEqual(config.max_workers, 4)
    
    def test_linux_resource_monitor(self):
        """Test Linux resource monitoring functionality."""
        with patch('psutil.cpu_count', return_value=8):
            with patch('psutil.virtual_memory') as mock_memory:
                mock_memory.return_value.percent = 50
                
                from final_optimized import LinuxResourceMonitor
                workers = LinuxResourceMonitor.get_optimal_workers()
                
                # Should return cpu_count - 1 = 7 for 50% memory usage
                self.assertEqual(workers, 7)
    
    def test_chevron_detector_initialization(self):
        """Test chevron detector initialization."""
        from final_optimized import OptimizedChevronDetector
        
        detector = OptimizedChevronDetector(confidence_threshold=0.7)
        
        self.assertEqual(detector.confidence_threshold, 0.7)
        self.assertEqual(detector.chevron_angles, [30, 45, 60, 120, 135, 150])
        self.assertEqual(detector.angle_tolerance, 10)
    
    def test_pattern_analysis(self):
        """Test pattern analysis functionality."""
        from final_optimized import OptimizedChevronDetector
        
        detector = OptimizedChevronDetector()
        
        # Mock lines data (simulating detected lines)
        mock_lines = np.array([
            [[10, 10, 50, 50]],  # 45-degree line
            [[20, 20, 60, 60]],  # 45-degree line
            [[30, 30, 90, 30]],  # 0-degree line
        ])
        
        # Test pattern analysis
        result = detector._analyze_patterns(mock_lines)
        
        self.assertIn('chevron_score', result)
        self.assertIn('line_count', result)
        self.assertIn('chevron_lines', result)
        self.assertEqual(result['line_count'], 3)
    
    def test_wood_texture_detection(self):
        """Test wood texture detection."""
        from final_optimized import OptimizedChevronDetector
        
        detector = OptimizedChevronDetector()
        
        # Mock gray image
        mock_gray = np.random.randint(0, 255, (100, 100), dtype=np.uint8)
        
        # Test texture detection
        texture_score = detector._detect_wood_texture(mock_gray)
        
        self.assertIsInstance(texture_score, float)
        self.assertGreaterEqual(texture_score, 0.0)
        self.assertLessEqual(texture_score, 1.0)
    
    def test_selenium_initialization(self):
        """Test Selenium driver initialization."""
        with patch('selenium.webdriver.Chrome') as mock_chrome:
            mock_driver = Mock()
            mock_chrome.return_value = mock_driver
            
            from final_optimized import LinuxCompatibleSelenium
            
            selenium = LinuxCompatibleSelenium(headless=True)
            
            # Should attempt to create driver
            mock_chrome.assert_called_once()
    
    def test_property_processor_address_extraction(self):
        """Test address extraction functionality."""
        from final_optimized import LinuxPropertyProcessor
        import pandas as pd
        
        # Create mock row data
        mock_row = pd.Series({
            'house_number': '123A',
            'additional1': 'Test Street'
        })
        
        # Test address extraction
        address = LinuxPropertyProcessor.extract_address(mock_row)
        
        self.assertEqual(address, '123A')
    
    def test_configuration_loading(self):
        """Test configuration loading and validation."""
        from final_optimized import ProcessingConfig
        
        # Test with custom values
        config = ProcessingConfig(
            confidence_threshold=0.8,
            max_workers=8,
            year_filter='2024'
        )
        
        self.assertEqual(config.confidence_threshold, 0.8)
        self.assertEqual(config.max_workers, 8)
        self.assertEqual(config.year_filter, '2024')
    
    def test_error_handling(self):
        """Test error handling in detection."""
        from final_optimized import OptimizedChevronDetector
        
        detector = OptimizedChevronDetector()
        
        # Test with None image
        result = detector.detect_chevron(None)
        
        self.assertFalse(result.has_chevron)
        self.assertEqual(result.confidence, 0.0)
        self.assertIsNotNone(result.error)
        self.assertEqual(result.error, "Invalid image")

def run_tests():
    """Run all tests."""
    print("🧪 Running Optimized Parquet Detector Tests")
    print("=" * 50)
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestOptimizedDetector)
    
    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Print summary
    print("\n" + "=" * 50)
    if result.wasSuccessful():
        print("✅ All tests passed!")
        return True
    else:
        print(f"❌ {len(result.failures)} tests failed, {len(result.errors)} errors")
        return False

if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)

