#!/usr/bin/env python3
"""
Timing Analyzer for uMyo BLE Sensors
Tests different scan intervals and measures actual data arrival rates
"""

import sys
import argparse
import numpy as np
import time
import threading
from datetime import datetime
from collections import defaultdict

# Import the BLE scanner module
try:
    import hm11november8 as ble_scanner
except ImportError:
    print("Error: Cannot import hm11november8.py")
    print("Make sure hm11november8.py is in the same directory")
    sys.exit(1)


class TimingAnalyzer:
    """Analyzes timing characteristics of uMyo sensor data"""
    
    def __init__(self, test_duration=30, scan_intervals=None):
        """
        Args:
            test_duration: How long to test each scan interval (seconds)
            scan_intervals: List of scan intervals to test (seconds)
        """
        self.test_duration = test_duration
        self.scan_intervals = scan_intervals or [0.1, 0.2, 0.5, 1.0]
        
        # Results storage
        self.all_results = []
        
        # Current test tracking
        self.last_adc_id = {}  # Last seen packet ID per sensor
        self.update_times = defaultdict(list)  # Timestamps of updates per sensor
        self.update_count = defaultdict(int)  # Total updates per sensor
        
        # Scanner control
        self.scanner_thread = None
        self.scanner_running = False
        self.current_scan_time = None
        
        # Log file
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        self.log_filename = f"timing_analysis_{timestamp}.log"
        
        print(f"Timing Analyzer initialized")
        print(f"  Test duration per interval: {test_duration}s")
        print(f"  Scan intervals to test: {scan_intervals}")
        print(f"  Log file: {self.log_filename}")
    
    def log(self, message, console=True, file=True):
        """Write message to console and/or log file"""
        if console:
            print(message)
        if file:
            with open(self.log_filename, 'a') as f:
                f.write(message + '\n')
    
    def start_scanner(self, scan_time):
        """Start BLE scanner with specific scan interval"""
        self.current_scan_time = scan_time
        
        def scanner_worker():
            self.scanner_running = True
            try:
                ble_scanner.scan_umyo_sensors(
                    scan_time=scan_time,
                    continuous=True
                )
            except Exception as e:
                self.log(f"Scanner error: {e}")
            finally:
                self.scanner_running = False
        
        self.scanner_thread = threading.Thread(target=scanner_worker, daemon=True)
        self.scanner_thread.start()
        time.sleep(0.5)  # Give scanner time to start
    
    def stop_scanner(self):
        """Stop the BLE scanner"""
        self.scanner_running = False
        if self.scanner_thread:
            time.sleep(0.5)  # Give thread time to stop
    
    def reset_tracking(self):
        """Reset tracking data for new test"""
        self.last_adc_id = {i: None for i in range(8)}
        self.update_times = defaultdict(list)
        self.update_count = defaultdict(int)
    
    def poll_sensor_data(self):
        """
        Check if sensor data has changed by comparing adc_id
        Returns: dict of {sensor_id: True/False} for changes detected
        """
        changes = {}
        current_time = time.time()
        
        if ble_scanner.sensor_array is None:
            return changes
        
        for sensor_id in range(8):
            # Get current adc_id (packet counter at index 0)
            current_adc_id = ble_scanner.sensor_array[sensor_id, 0]
            
            # Check if data is valid (not NaN)
            if np.isnan(current_adc_id):
                changes[sensor_id] = False
                continue
            
            # Check if adc_id changed (new packet arrived)
            if self.last_adc_id[sensor_id] is None:
                # First data point
                self.last_adc_id[sensor_id] = current_adc_id
                self.update_times[sensor_id].append(current_time)
                self.update_count[sensor_id] += 1
                changes[sensor_id] = True
            elif current_adc_id != self.last_adc_id[sensor_id]:
                # New packet detected
                self.last_adc_id[sensor_id] = current_adc_id
                self.update_times[sensor_id].append(current_time)
                self.update_count[sensor_id] += 1
                changes[sensor_id] = True
            else:
                changes[sensor_id] = False
        
        return changes
    
    def calculate_statistics(self):
        """Calculate timing statistics from collected data"""
        stats = {}
        
        for sensor_id in range(8):
            if len(self.update_times[sensor_id]) < 2:
                stats[sensor_id] = {
                    'total_updates': self.update_count[sensor_id],
                    'avg_rate_hz': 0,
                    'min_gap_ms': 0,
                    'max_gap_ms': 0,
                    'avg_gap_ms': 0,
                    'std_gap_ms': 0
                }
                continue
            
            # Calculate inter-arrival times (gaps between updates)
            times = np.array(self.update_times[sensor_id])
            gaps = np.diff(times)  # Time differences
            gaps_ms = gaps * 1000  # Convert to milliseconds
            
            # Calculate statistics
            total_updates = self.update_count[sensor_id]
            test_duration = times[-1] - times[0]
            avg_rate = total_updates / test_duration if test_duration > 0 else 0
            
            stats[sensor_id] = {
                'total_updates': total_updates,
                'avg_rate_hz': avg_rate,
                'min_gap_ms': np.min(gaps_ms) if len(gaps_ms) > 0 else 0,
                'max_gap_ms': np.max(gaps_ms) if len(gaps_ms) > 0 else 0,
                'avg_gap_ms': np.mean(gaps_ms) if len(gaps_ms) > 0 else 0,
                'std_gap_ms': np.std(gaps_ms) if len(gaps_ms) > 0 else 0
            }
        
        return stats
    
    def run_test(self, scan_time):
        """Run timing analysis for specific scan interval"""
        self.log(f"\n{'='*70}", console=True, file=True)
        self.log(f"Testing scan_time = {scan_time}s", console=True, file=True)
        self.log(f"{'='*70}", console=True, file=True)
        
        # Reset tracking
        self.reset_tracking()
        
        # Start scanner
        self.log(f"Starting BLE scanner (scan_time={scan_time}s)...", console=True, file=True)
        self.start_scanner(scan_time)
        
        # Monitor for test_duration
        start_time = time.time()
        poll_interval = 0.01  # 100Hz polling
        next_poll = start_time
        
        self.log(f"Monitoring for {self.test_duration} seconds...", console=True, file=True)
        
        while (time.time() - start_time) < self.test_duration:
            current_time = time.time()
            
            if current_time >= next_poll:
                # Poll sensor data
                changes = self.poll_sensor_data()
                
                # Count active sensors
                active_sensors = sum(1 for changed in changes.values() if changed)
                
                # Display progress (every second)
                elapsed = int(current_time - start_time)
                if elapsed > 0 and elapsed % 1 == 0:
                    total_updates = sum(self.update_count.values())
                    self.log(
                        f"  [{elapsed:2d}s] Total updates: {total_updates:4d} | "
                        f"Active sensors: {active_sensors}",
                        console=True,
                        file=False
                    )
                
                next_poll += poll_interval
            
            time.sleep(0.001)  # Small sleep to prevent CPU spinning
        
        # Stop scanner
        self.log("Stopping scanner...", console=True, file=True)
        self.stop_scanner()
        
        # Calculate statistics
        stats = self.calculate_statistics()
        
        # Display results
        self.display_results(scan_time, stats)
        
        # Store results
        self.all_results.append({
            'scan_time': scan_time,
            'stats': stats
        })
        
        return stats
    
    def display_results(self, scan_time, stats):
        """Display results for a single test"""
        self.log(f"\nResults for scan_time = {scan_time}s:", console=True, file=True)
        self.log(f"{'-'*70}", console=True, file=True)
        
        header = f"{'Sensor':<8} | {'Updates':<8} | {'Rate(Hz)':<9} | {'Min(ms)':<8} | {'Max(ms)':<8} | {'Avg(ms)':<8} | {'Std(ms)':<8}"
        self.log(header, console=True, file=True)
        self.log(f"{'-'*70}", console=True, file=True)
        
        total_updates = 0
        active_sensors = 0
        rates = []
        
        for sensor_id in range(8):
            s = stats[sensor_id]
            total_updates += s['total_updates']
            
            if s['total_updates'] > 0:
                active_sensors += 1
                rates.append(s['avg_rate_hz'])
                
                line = (f"{sensor_id:<8} | {s['total_updates']:<8} | "
                       f"{s['avg_rate_hz']:<9.2f} | {s['min_gap_ms']:<8.1f} | "
                       f"{s['max_gap_ms']:<8.1f} | {s['avg_gap_ms']:<8.1f} | "
                       f"{s['std_gap_ms']:<8.1f}")
            else:
                line = f"{sensor_id:<8} | {'NO DATA':<8} | {'-':<9} | {'-':<8} | {'-':<8} | {'-':<8} | {'-':<8}"
            
            self.log(line, console=True, file=True)
        
        self.log(f"{'-'*70}", console=True, file=True)
        
        # Summary
        avg_rate = np.mean(rates) if rates else 0
        self.log(f"\nSummary:", console=True, file=True)
        self.log(f"  Active sensors: {active_sensors}/8", console=True, file=True)
        self.log(f"  Total updates: {total_updates}", console=True, file=True)
        self.log(f"  Average rate: {avg_rate:.2f} Hz", console=True, file=True)
    
    def generate_recommendations(self):
        """Generate recommendations based on all test results"""
        self.log(f"\n{'='*70}", console=True, file=True)
        self.log(f"FINAL RECOMMENDATIONS", console=True, file=True)
        self.log(f"{'='*70}", console=True, file=True)
        
        if not self.all_results:
            self.log("No test results available", console=True, file=True)
            return
        
        # Find best scan_time (highest average rate)
        best_result = None
        best_avg_rate = 0
        
        for result in self.all_results:
            stats = result['stats']
            rates = [s['avg_rate_hz'] for s in stats.values() if s['total_updates'] > 0]
            avg_rate = np.mean(rates) if rates else 0
            
            if avg_rate > best_avg_rate:
                best_avg_rate = avg_rate
                best_result = result
        
        if best_result is None:
            self.log("Could not determine best settings (no data received)", console=True, file=True)
            return
        
        best_scan_time = best_result['scan_time']
        stats = best_result['stats']
        
        # Calculate recommendations
        rates = [s['avg_rate_hz'] for s in stats.values() if s['total_updates'] > 0]
        gaps = [s['avg_gap_ms'] for s in stats.values() if s['total_updates'] > 0]
        
        avg_rate = np.mean(rates) if rates else 0
        avg_gap_ms = np.mean(gaps) if gaps else 0
        
        # Recommendations
        recommended_window_ms = int(avg_gap_ms * 10)  # Show ~10 data points
        recommended_update_rate = int(avg_rate * 2)    # Update at 2x data rate
        
        self.log(f"\nBest scan_time: {best_scan_time}s", console=True, file=True)
        self.log(f"Average data rate: {avg_rate:.2f} Hz", console=True, file=True)
        self.log(f"Average gap between updates: {avg_gap_ms:.1f} ms", console=True, file=True)
        self.log(f"\nRecommended plotter settings:", console=True, file=True)
        self.log(f"  python realtime_plot.py \\", console=True, file=True)
        self.log(f"    --window {recommended_window_ms} \\", console=True, file=True)
        self.log(f"    --update-rate {recommended_update_rate} \\", console=True, file=True)
        self.log(f"    --scan-time {best_scan_time}", console=True, file=True)
        
        self.log(f"\nExplanation:", console=True, file=True)
        self.log(f"  - Window of {recommended_window_ms}ms shows ~10 data points", console=True, file=True)
        self.log(f"  - Update rate of {recommended_update_rate}Hz is 2x the data rate (smooth updates)", console=True, file=True)
        self.log(f"  - Scan time of {best_scan_time}s gave best results", console=True, file=True)
        
        self.log(f"\n{'='*70}", console=True, file=True)
    
    def run_all_tests(self):
        """Run tests for all scan intervals"""
        self.log(f"\n{'#'*70}", console=True, file=True)
        self.log(f"uMyo BLE Timing Analysis", console=True, file=True)
        self.log(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", console=True, file=True)
        self.log(f"{'#'*70}", console=True, file=True)
        
        # Initialize sensor array
        ble_scanner.initialize_sensor_array(8, 20)
        
        # Run tests
        for scan_time in self.scan_intervals:
            try:
                self.run_test(scan_time)
                time.sleep(1)  # Pause between tests
            except KeyboardInterrupt:
                self.log("\n\nTest interrupted by user", console=True, file=True)
                break
            except Exception as e:
                self.log(f"\nError during test: {e}", console=True, file=True)
        
        # Generate recommendations
        self.generate_recommendations()
        
        self.log(f"\nAnalysis complete!", console=True, file=True)
        self.log(f"Results saved to: {self.log_filename}", console=True, file=True)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='Timing analyzer for uMyo BLE sensors'
    )
    parser.add_argument(
        '--duration',
        type=int,
        default=30,
        help='Test duration per scan interval in seconds (default: 30)'
    )
    parser.add_argument(
        '--scan-intervals',
        type=float,
        nargs='+',
        default=[0.1, 0.2, 0.5, 1.0],
        help='Scan intervals to test in seconds (default: 0.1 0.2 0.5 1.0)'
    )
    
    args = parser.parse_args()
    
    print("\n" + "="*70)
    print("uMyo BLE Timing Analyzer")
    print("="*70)
    print(f"This will test {len(args.scan_intervals)} different scan intervals")
    print(f"Each test will run for {args.duration} seconds")
    print(f"Total time: ~{args.duration * len(args.scan_intervals)} seconds")
    print("\nPress Ctrl+C to stop early")
    print("="*70)
    
    try:
        analyzer = TimingAnalyzer(
            test_duration=args.duration,
            scan_intervals=args.scan_intervals
        )
        analyzer.run_all_tests()
    except KeyboardInterrupt:
        print("\n\nAnalysis stopped by user")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()