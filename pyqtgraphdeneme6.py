#!/usr/bin/env python3
"""
Real-time PyQtGraph plotter for uMyo sensors
Window 1: EMG data (semg_raw, ) with auto-scale
Window 2: Quaternion data (raw ) with auto-scale
"""

import sys
import argparse
import numpy as np
from collections import deque
from datetime import datetime
import threading
import time

# PyQtGraph imports
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtWidgets

# Import the BLE scanner module
try:
    import hm11november8 as ble_scanner
except ImportError:
    print("Error: Cannot import hm11november8.py")
    print("Make sure hm11november8.py is in the same directory")
    sys.exit(1)


class SensorDataBuffer:
    """Circular buffer for sensor data with timestamps"""
    
    def __init__(self, max_samples):
        """
        Args:
            max_samples: Maximum number of samples to store
        """
        self.max_samples = max_samples
        self.timestamps = deque(maxlen=max_samples)
        
        # EMG data
        self.semg_raw = deque(maxlen=max_samples)

        # Raw quaternions
        self.qw = deque(maxlen=max_samples)
        self.qx = deque(maxlen=max_samples)
        self.qy = deque(maxlen=max_samples)
        self.qz = deque(maxlen=max_samples)
        
   
    def append(self, timestamp, semg_raw_val, 
               qw_val, qx_val, qy_val, qz_val,):
        """Add new data point"""
        self.timestamps.append(timestamp)
        
        # EMG
        self.semg_raw.append(semg_raw_val)
        
        # Raw quaternions
        self.qw.append(qw_val)
        self.qx.append(qx_val)
        self.qy.append(qy_val)
        self.qz.append(qz_val)
        

    def clear(self):
        """Clear all data"""
        self.timestamps.clear()
        self.semg_raw.clear()
        self.qw.clear()
        self.qx.clear()
        self.qy.clear()
        self.qz.clear()

    
    def get_emg_arrays(self):
        """Get EMG data as numpy arrays"""
        if len(self.timestamps) == 0:
            return None, None
        return (np.array(self.timestamps), 
                np.array(self.semg_raw))
    
    def get_quaternion_arrays(self):
        """Get quaternion data as numpy arrays"""
        if len(self.timestamps) == 0:
            return None, None, None, None ,None
        return (np.array(self.timestamps),
                np.array(self.qw), np.array(self.qx), 
                np.array(self.qy), np.array(self.qz))


class RealtimePlotter:
    """Real-time plotter for uMyo sensor data with dual windows"""
    
    def __init__(self, window_ms=200, update_rate_hz=50, 
                 sample_rate=500, scan_time=0.5):
        """
        Args:
            window_ms: Time window in milliseconds
            update_rate_hz: Plot update rate in Hz
            sample_rate: Expected sensor sample rate in Hz
            scan_time: BLE scan time in seconds
        """
        self.window_ms = window_ms
        self.update_rate_hz = update_rate_hz
        self.sample_rate = sample_rate
        self.scan_time = scan_time
        
        # Calculate buffer size
        self.max_samples = int((window_ms / 1000.0) * sample_rate)
        print(f"Buffer size: {self.max_samples} samples per sensor")
        
        # Create buffers for 8 sensors
        self.buffers = [SensorDataBuffer(self.max_samples) for _ in range(8)]
        
        # Reference time for relative timestamps
        self.start_time = time.time()
        
        # Setup PyQtGraph
        self.app = QtWidgets.QApplication(sys.argv)
        self.setup_gui()
        
        # Start BLE scanner thread
        self.scanner_thread = None
        self.scanner_running = False
        self.start_scanner()
        
        # Setup update timer
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.update_plots)
        update_interval_ms = int(1000 / update_rate_hz)
        self.timer.start(update_interval_ms)
        
        print(f"\nPlotter Configuration:")
        print(f"  Time window: {window_ms}ms")
        print(f"  Update rate: {update_rate_hz}Hz (every {update_interval_ms}ms)")
        print(f"  Sample rate: {sample_rate}Hz")
        print(f"  BLE scan time: {scan_time}s")
    
    def setup_gui(self):
        """Setup two PyQtGraph windows (EMG and Quaternions)"""
        
        # ============ WINDOW 1: EMG DATA ============
        self.win_emg = pg.GraphicsLayoutWidget(show=True, title="uMyo EMG Data")
        self.win_emg.resize(1600, 800)
        self.win_emg.setWindowTitle('uMyo Real-time EMG Plotter')
        self.win_emg.move(50, 50)  # Position window
        
        # Create 2x4 grid for EMG plots
        self.plots_emg = []
        self.curves_raw = []
        
        for sensor_id in range(8):
            row = sensor_id // 4
            col = sensor_id % 4
            
            # Create plot
            plot = self.win_emg.addPlot(row=row, col=col)
            plot.setTitle(f"Sensor {sensor_id} - EMG", color='w', size='12pt')
            plot.setLabel('left', 'Value')
            plot.setLabel('bottom', 'Time', units='s')
            plot.showGrid(x=True, y=True, alpha=0.3)
            
            # Enable auto-range for Y-axis
            plot.enableAutoRange(axis='y', enable=True)
            plot.setAutoVisible(y=True)
            
            # Add legend
            plot.addLegend(offset=(10, 10))
            
            # Create curves
            curve_raw = plot.plot(pen=pg.mkPen('b', width=2), name='semg_raw')
            
            self.plots_emg.append(plot)
            self.curves_raw.append(curve_raw)
        
        # ============ WINDOW 2: QUATERNION DATA ============
        self.win_quat = pg.GraphicsLayoutWidget(show=True, title="uMyo Quaternion Data")
        self.win_quat.resize(1600, 800)
        self.win_quat.setWindowTitle('uMyo Real-time Quaternion Plotter')
        self.win_quat.move(100, 100)  # Offset from first window
        
        # Create 2x4 grid for Quaternion plots
        self.plots_quat = []
        self.curves_qw = []
        self.curves_qx = []
        self.curves_qy = []
        self.curves_qz = []
        
        for sensor_id in range(8):
            row = sensor_id // 4
            col = sensor_id % 4
            
            # Create plot
            plot = self.win_quat.addPlot(row=row, col=col)
            plot.setTitle(f"Sensor {sensor_id} - Quaternions", color='w', size='12pt')
            plot.setLabel('left', 'Value')
            plot.setLabel('bottom', 'Time', units='s')
            plot.showGrid(x=True, y=True, alpha=0.3)
            
            # Enable auto-range for Y-axis
            plot.enableAutoRange(axis='y', enable=True)
            plot.setAutoVisible(y=True)
            
            # Add legend
            legend = plot.addLegend(offset=(10, 10))
            legend.setColumnCount(2)  # Two columns for better layout
            
            # Create curves for raw quaternions (solid lines, blue shades)
            curve_qw = plot.plot(pen=pg.mkPen('c', width=2, style=QtCore.Qt.SolidLine), name='qw')
            curve_qx = plot.plot(pen=pg.mkPen('b', width=2, style=QtCore.Qt.SolidLine), name='qx')
            curve_qy = plot.plot(pen=pg.mkPen((100, 100, 255), width=2, style=QtCore.Qt.SolidLine), name='qy')
            curve_qz = plot.plot(pen=pg.mkPen((0, 0, 150), width=2, style=QtCore.Qt.SolidLine), name='qz')
            
    
            self.plots_quat.append(plot)
            self.curves_qw.append(curve_qw)
            self.curves_qx.append(curve_qx)
            self.curves_qy.append(curve_qy)
            self.curves_qz.append(curve_qz)

        
        print("\nGUI initialized:")
        print("  Window 1: EMG Data (2x4 grid, auto-scale)")
        print("    - Blue: semg_raw")
        print("  Window 2: Quaternion Data (2x4 grid, auto-scale)")
        print("    - Solid lines (blue shades): raw quaternions (qw, qx, qy, qz)")
    def start_scanner(self):
        """Start BLE scanner in background thread"""
        def scanner_worker():
            self.scanner_running = True
            try:
                ble_scanner.scan_umyo_sensors(
                    scan_time=self.scan_time, 
                    continuous=True
                )
            except Exception as e:
                print(f"Scanner error: {e}")
            finally:
                self.scanner_running = False
        
        self.scanner_thread = threading.Thread(target=scanner_worker, daemon=True)
        self.scanner_thread.start()
        print("\nBLE scanner started in background thread")
    
    def update_plots(self):
        """Update all plots with latest data from sensor_array"""
        current_time = time.time() - self.start_time
        
        # Check if sensor_array exists
        if ble_scanner.sensor_array is None:
            return
        
        # Update buffers from sensor_array
        for sensor_id in range(8):
            # Get EMG data from global sensor_array
            semg_raw_val = ble_scanner.sensor_array[sensor_id, 2]   # semg_raw at index 2
            
            # Get raw quaternions (indices 7-10)
            qw_val = ble_scanner.sensor_array[sensor_id, 7]
            qx_val = ble_scanner.sensor_array[sensor_id, 8]
            qy_val = ble_scanner.sensor_array[sensor_id, 9]
            qz_val = ble_scanner.sensor_array[sensor_id, 10]
            
            
            # Check for valid data (not NaN)
            if np.isnan(semg_raw_val) :
                # Clear plots on timeout
                self.buffers[sensor_id].clear()
                
                # Clear EMG curves
                self.curves_raw[sensor_id].setData([], [])
                
                # Clear quaternion curves
                self.curves_qw[sensor_id].setData([], [])
                self.curves_qx[sensor_id].setData([], [])
                self.curves_qy[sensor_id].setData([], [])
                self.curves_qz[sensor_id].setData([], [])

            else:
                # Add to buffer
                self.buffers[sensor_id].append(
                    current_time, semg_raw_val, 
                    qw_val, qx_val, qy_val, qz_val                )
                
                # ===== UPDATE EMG PLOTS =====
                times, raw_vals = self.buffers[sensor_id].get_emg_arrays()
                
                if times is not None:
                    self.curves_raw[sensor_id].setData(times, raw_vals)
                    
                    # Update X-axis to show time window
                    x_min = current_time - (self.window_ms / 1000.0)
                    x_max = current_time
                    self.plots_emg[sensor_id].setXRange(x_min, x_max, padding=0)
                
                # ===== UPDATE QUATERNION PLOTS =====
                quat_data = self.buffers[sensor_id].get_quaternion_arrays()
                times = quat_data[0]
                
                if times is not None:
                    # Raw quaternions
                    self.curves_qw[sensor_id].setData(times, quat_data[1])
                    self.curves_qx[sensor_id].setData(times, quat_data[2])
                    self.curves_qy[sensor_id].setData(times, quat_data[3])
                    self.curves_qz[sensor_id].setData(times, quat_data[4])
                    
                    
                    # Update X-axis to show time window
                    x_min = current_time - (self.window_ms / 1000.0)
                    x_max = current_time
                    self.plots_quat[sensor_id].setXRange(x_min, x_max, padding=0)
        
        # Print current sensor array to console (every ~1 second)
        if hasattr(self, '_last_print_time'):
            if current_time - self._last_print_time > 1.0:
                self.print_sensor_array()
                self._last_print_time = current_time
        else:
            self._last_print_time = current_time
    
    def print_sensor_array(self):
        """Print current sensor array as numpy array"""
        if ble_scanner.sensor_array is not None:
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Current Sensor Array:")
            print("Columns: [adc_id, batt_level, semg_raw, sp0, sp1, sp2, sp3, qw, qx, qy, qz, ...]")
            print(ble_scanner.sensor_array)
    
    def run(self):
        """Start the application event loop"""
        print("\n" + "="*70)
        print("Real-time plotter running with dual windows...")
        print("Press Ctrl+C in terminal to stop")
        print("="*70)
        
        try:
            self.app.exec_()
        except KeyboardInterrupt:
            print("\nStopping plotter...")
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        print("\nCleaning up...")
        self.timer.stop()
        if self.scanner_thread and self.scanner_running:
            print("Waiting for scanner thread...")
            time.sleep(0.5)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='Real-time PyQtGraph plotter for uMyo sensors (Dual Window)'
    )
    parser.add_argument(
        '--window', 
        type=int, 
        default=200,
        help='Time window in milliseconds (default: 200ms)'
    )
    parser.add_argument(
        '--update-rate', 
        type=int, 
        default=50,
        help='Plot update rate in Hz (default: 50Hz)'
    )
    parser.add_argument(
        '--sample-rate', 
        type=int, 
        default=500,
        help='Expected sensor sample rate in Hz (default: 500Hz)'
    )
    parser.add_argument(
        '--scan-time', 
        type=float, 
        default=0.5,
        help='BLE scan time in seconds (default: 0.5s)'
    )
    
    args = parser.parse_args()
    
    # Initialize BLE scanner's sensor array
    ble_scanner.initialize_sensor_array(8, 20)
    
    # Create and run plotter
    plotter = RealtimePlotter(
        window_ms=args.window,
        update_rate_hz=args.update_rate,
        sample_rate=args.sample_rate,
        scan_time=args.scan_time
    )
    
    plotter.run()


if __name__ == "__main__":
    main()