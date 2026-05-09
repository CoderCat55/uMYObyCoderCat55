#!/usr/bin/env python3
"""
uMyo Multi-Sensor BLE Scanner for Raspberry Pi
Displays raw advertisement data from multiple uMyo sensors
"""

from bluepy import btle
import sys
import struct
import math
from datetime import datetime
import numpy as np
import time
import csv
import os

# Global dictionary to track last update time for each sensor
sensor_last_update = {i: 0 for i in range(8)}
TIMEOUT_SECONDS = 1  # Sensör 1 saniye veri göndermezse timeout

sensor_array = None  # This will hold our numpy array
sensor_macAdress = {
    0: "d7:69:c5:f9:66:d4",
    1: "d7:99:33:80:2e:d4", 
    2: "d7:1c:42:64:e5:d4",
    3: "d7:b5:9b:02:ba:d4",
    4: "d7:e8:b1:44:e1:d4",
    5: "d7:f7:9e:7f:43:d4",
    6: "d7:e6:53:e6:37:d4",
    7: None
}

def initialize_sensor_array(row, column):
    """Initialize an numpy array with NaN values"""
    global sensor_array
    sensor_array = np.full((row, column), np.nan, dtype=np.float32)
    print(f"Initialized {row}x{column} sensor array with shape:", sensor_array.shape)

def get_feature_mapping():
    """
    Define which parsed data goes to which column in the array
    """
    return {

        0: 'adc_id',               # Packet ID (first in display)
        1: 'batt_level',           # RAW Battery (second in display)
        2: 'semg_raw',             # RAW sEMG (third in display)
        3: 'sp0',                  # Spectrum bin 0 (fourth in display - part of spectrum bins)
        4: 'sp1',                  # Spectrum bin 1 (fourth in display - part of spectrum bins)
        5: 'sp2',                  # Spectrum bin 2 (fourth in display - part of spectrum bins)
        6: 'sp3',                  # Spectrum bin 3 (fourth in display - part of spectrum bins)
        7: 'qw',                   # Quaternion W (fifth in display - part of raw quaternion)
        8: 'qx',                   # Quaternion X (fifth in display - part of raw quaternion)
        9: 'qy',                   # Quaternion Y (fifth in display - part of raw quaternion)
        10:'qz',                  # Quaternion Z (fifth in display - part of raw quaternion)
    }

def get_sensor_data(sensor_number):
    """Get latest data for specific sensor (0-7) from numpy array"""
    global sensor_array
    if sensor_array is None:
        return None
    
    if 0 <= sensor_number < 8:  # sensor_number should already be integer
        feature_map = get_feature_mapping()
        sensor_data = {}
        for col_idx, feature_name in feature_map.items():
            value = sensor_array[sensor_number, col_idx]
            if not np.isnan(value):
                sensor_data[feature_name] = value
        return sensor_data
    return None

def clear_sensor_data():
    """Clear all sensor data (for testing/reset)"""
    global sensor_array
    if sensor_array is not None:
        sensor_array.fill(np.nan)
        print("Sensor array cleared")

def update_sensor_data(mac_address, parsed_data, rssi, device_name):
    """Update data for a sensor by MAC address - directly to numpy array"""
    global sensor_array, sensor_last_update
    
    if parsed_data is None or not isinstance(parsed_data, np.ndarray):
        return False
        
    # Find sensor number from MAC address
    sensor_number = None
    for sensor_num, mac in sensor_macAdress.items():
        if mac and mac.lower() == mac_address.lower():
            sensor_number = sensor_num
            break
    
    if sensor_number is not None:
        sensor_array[sensor_number, :] = parsed_data
        sensor_last_update[sensor_number] = time.time()
        return True
    return False

def check_sensor_timeouts():
    """Clear sensor data if no update received within timeout period"""
    global sensor_array, sensor_last_update
    current_time = time.time()
    
    for sensor_id in range(8):
        if sensor_last_update[sensor_id] > 0:  # Sensör hiç veri gönderdiyse
            elapsed = current_time - sensor_last_update[sensor_id]
            if elapsed > TIMEOUT_SECONDS:
                sensor_array[sensor_id, :] = np.nan  # Veriyi temizle
                print(f"⚠ Sensor {sensor_id} timed out (no data for {elapsed:.1f}s)")
                sensor_last_update[sensor_id] = 0  # Reset

def print_sensor_array():
    """Display the current state of the sensor array"""
    if sensor_array is not None:
        feature_map = get_feature_mapping()  
        num_features = len(feature_map)
        feature_names = [feature_map[i] for i in range(num_features)]
        
        print("\n" + "="*150)
        print(f"8x{num_features} SENSOR ARRAY STATUS")
        print("="*150)
        print(f"Rows: Sensors 0-7, Columns: {num_features} features")
        print("-"*150)
        
        # Create a formatted display
        header = "Sensor | " + " | ".join([f"{name:>8}" for name in feature_names])
        print(header)
        print("-"*150)
        
        for sensor_id in range(8):
            row_data = []
            for col_idx in range(num_features): 
                value = sensor_array[sensor_id, col_idx]
                if np.isnan(value):
                    row_data.append("     NaN")
                else:
                    row_data.append(f"{value:8.2f}")
            
            row_str = " | ".join(row_data)
            print(f"  {sensor_id}    | {row_str}")
        
        print("="*150)

class UMyoScanDelegate(btle.DefaultDelegate):
    def __init__(self):
        btle.DefaultDelegate.__init__(self)
        self.umyo_devices = {}
    
    def handleDiscovery(self, dev, isNewDev, isNewData):
        # Check if this is a uMyo device
        if dev.getValueText(9):  # Complete Local Name
            device_name = dev.getValueText(9)
        elif dev.getValueText(8):  # Shortened Local Name
            device_name = dev.getValueText(8)
        else:
            device_name = None
        
        if device_name and ("umyo" in device_name.lower() or "myo" in device_name.lower()):
            if isNewDev:
                print(f"\n[NEW] uMyo sensor discovered: {dev.addr} ({device_name})")
                self.umyo_devices[dev.addr] = device_name
            elif isNewData:
                print(f"[UPDATE] Data from {dev.addr} ({device_name})")

def parse_umyo_packet(data_bytes):
    """
    Parse uMyo sensor packet according to specification
    Returns numpy array with parsed values (psd - parsed sensor data)
    """
    if len(data_bytes) < 15:
        return None
    
    # Initialize parsed sensor data array with NaN values
    psd = np.full(11, np.nan, dtype=np.float32)
    
    # Byte 0: ADC ID (packet counter)
    psd[0] = data_bytes[0]  # adc_id
    
    # Byte 1: Battery level
    batt_level = data_bytes[1]
    psd[1] = batt_level  # batt_level
    
    # Byte 2: Spectrum bin 0 (8-bit)
    psd[3] = struct.unpack('>b', bytes([data_bytes[2]]))[0]  # sp0
    
    # Byte 3: Average muscle level
    semg = data_bytes[3]
    psd[2] = semg  # semg_raw
    
    # Bytes 4-5: Spectrum bin 1 (16-bit big-endian)
    psd[4] = struct.unpack('>h', data_bytes[4:6])[0]  # sp1
    
    # Bytes 6-7: Spectrum bin 2 (16-bit big-endian)
    psd[5] = struct.unpack('>h', data_bytes[6:8])[0]  # sp2
    
    # Bytes 8-9: Spectrum bin 3 (16-bit big-endian)
    psd[6] = struct.unpack('>h', data_bytes[8:10])[0]  # sp3
    
    # Bytes 10-11: Quaternion W (16-bit big-endian)
    psd[7] = struct.unpack('>h', data_bytes[10:12])[0]  # qw
    
    # Byte 12: Quaternion X (8-bit MSB only)
    psd[8] = struct.unpack('>b', bytes([data_bytes[12]]))[0] << 8  # qx
    
    # Byte 13: Quaternion Y (8-bit MSB only)
    psd[9] = struct.unpack('>b', bytes([data_bytes[13]]))[0] << 8  # qy
    
    # Byte 14: Quaternion Z (8-bit MSB only)
    psd[10] = struct.unpack('>b', bytes([data_bytes[14]]))[0] << 8  # qz
  
    return psd

def display_parsed_data(psd):
    """
    Display parsed uMyo data in a readable format
    numpy arraydeki verileri ekrana yazdırır
    Raw data Part And calculated data part(artık yok 13november1 e bakabilrsiniz)
    """
    print(f"\n  PARSED DATA:")
    print(f"  ├─ Packet ID: {psd[0]:.0f}")
    print(f"  ├─ RAW Battery: {psd[1]:.0f}")
    print(f"  ├─ RAW sEMG: {psd[2]:.0f}")
    print(f"  ├─ RAW Spectrum Bins: sp0={psd[3]:.0f}, sp1={psd[4]:.0f}, sp2={psd[5]:.0f}, sp3={psd[6]:.0f}")
    print(f"  ├─ RAW Quaternion: w={psd[7]:.0f}, x={psd[8]:.0f}, y={psd[9]:.0f}, z={psd[10]:.0f}")
    
def parse_umyo_data(dev):
    """
    Parse and display uMyo sensor data
    Calls other functions inside parse_umyo_packet and also call display_parsed_data to show sensor values which is rn useless because we are already be printing numpy array

    """
    device_name = dev.getValueText(9) or dev.getValueText(8) or "Unknown"
    
    print(f"\n{'='*70}")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
    print(f"Device: {device_name}")
    print(f"MAC Address: {dev.addr}")
    print(f"RSSI: {dev.rssi} dBm")
    print(f"-"*70)
    
    # Display all advertisement data
    raw_data_found = False
    parsed_data = None
    
    for (adtype, desc, value) in dev.getScanData():
        print(f"AD Type {adtype:3d} ({desc}): {value}")
        
        # Parse manufacturer-specific data (usually contains sensor data)
        if adtype == 255:  # Manufacturer Specific Data
            try:
                data_bytes = bytes.fromhex(value)
                print(f"  → Raw bytes: {list(data_bytes)}")
                print(f"  → Length: {len(data_bytes)} bytes")
                print(f"  → Hex: {value}")
                raw_data_found = True
                
                # The manufacturer data IS the 15-byte payload directly!
                if len(data_bytes) == 15:
                    parsed_data = parse_umyo_packet(data_bytes)
                else:
                    # Try to find uMyo marker if data is longer
                    umyo_marker = b'\x75\x4D\x79\x6F'  # "uMyo"
                    marker_pos = data_bytes.find(umyo_marker)
                    
                    if marker_pos != -1:
                        # Find data after the marker
                        data_start = marker_pos + len(umyo_marker)
                        if data_start + 15 <= len(data_bytes):
                            payload = data_bytes[data_start:data_start+15]
                            parsed_data = parse_umyo_packet(payload)
                
            except Exception as e:
                print(f"  → Parse error: {e}")
        
        # Service Data (16-bit UUID)
        elif adtype == 22:
            try:
                data_bytes = bytes.fromhex(value)
                print(f"  → Raw bytes: {list(data_bytes)}")
                print(f"  → Length: {len(data_bytes)} bytes")
                raw_data_found = True
            except:
                pass
    
    if not raw_data_found:
        print("  (No manufacturer/service data found in this scan)")
    
    # Display parsed data if available
    if parsed_data is not None:
        #display_parsed_data(parsed_data)
        update_sensor_data(dev.addr, parsed_data, dev.rssi, device_name) #store the data
        print_sensor_array()
    
    print(f"{'='*70}")

def scan_umyo_sensors(scan_time=0.5, continuous=True):
    """
    Scan for uMyo sensors and display their data
    
    Args:
        scan_time: Duration of each scan cycle in seconds
        continuous: If True, scan continuously; if False, scan once
    """
    try:
        delegate = UMyoScanDelegate()
        scanner = btle.Scanner().withDelegate(delegate)
        
        print("="*70)
        print("uMyo Multi-Sensor Scanner")
        print("="*70)
        print(f"Scanning for uMyo sensors (scan interval: {scan_time}s)...")
        print("Press Ctrl+C to stop\n")
        
        scan_count = 0
        
        while True:
            scan_count += 1
            print(f"\n[Scan #{scan_count}] {datetime.now().strftime('%H:%M:%S')}")
            
            devices = scanner.scan(scan_time)
            
            umyo_found = False
            for dev in devices:
                # Look for any device that might be uMyo
                device_name = dev.getValueText(9) or dev.getValueText(8)
                
                if device_name and ("umyo" in device_name.lower() or "myo" in device_name.lower()):
                    umyo_found = True
                    parse_umyo_data(dev)
                      
            if not umyo_found:
                print("  No uMyo sensors found in this scan cycle")
            
            # Show summary of known devices
            if delegate.umyo_devices:
                print(f"\n[Summary] Active uMyo sensors: {len(delegate.umyo_devices)}")
                for addr, name in delegate.umyo_devices.items():
                    print(f"  - {addr}: {name}")
            check_sensor_timeouts()  # HER SCAN SONRASI TIMEOUT KONTROLÜ
            if not continuous:
                break
            
            print(f"\n{'.'*70}")
    
    except KeyboardInterrupt:
        print("\n\nScan stopped by user")
        
        if delegate.umyo_devices:
            print(f"\nTotal uMyo sensors detected: {len(delegate.umyo_devices)}")
            for addr, name in delegate.umyo_devices.items():
                print(f"  - {addr}: {name}")
    except Exception as e:
        print(f"\nError: {e}")
        print("\nMake sure you run this script with sudo:")
        print("  sudo python3 umyo_scanner.py")

import csv
import os

def logcsv(filename, duration, countdown=5, scan_interval=0.1):
    """
    Record sensor data to CSV file
    
    Args:
        filename: Output CSV filename (without extension)
        duration: Recording duration in seconds
        countdown: Countdown before recording starts (default: 5)
        scan_interval: Time between scans in seconds (default: 0.1)
    """
    # Add .csv extension if not present
    if not filename.endswith('.csv'):
        filename += '.csv'
    
    print(f"\n{'='*70}")
    print("uMyo CSV Data Logger")
    print(f"{'='*70}")
    print(f"Output file: {filename}")
    print(f"Recording duration: {duration} seconds")
    print(f"Scan interval: {scan_interval} seconds")
    print(f"Countdown: {countdown} seconds")
    print(f"{'='*70}")
    
    # Countdown
    print("Starting recording in...")
    for i in range(countdown, 0, -1):
        print(f"  {i}...")
        time.sleep(1)
    print("  START RECORDING!")
    
    # Initialize CSV file
    feature_map = get_feature_mapping()
    num_features = len(feature_map)
    
    with open(filename, 'w', newline='') as csvfile:
        # Create CSV writer
        writer = csv.writer(csvfile)
        
        # Write header
        header = ['timestamp']
        for sensor_id in range(8):
            for feature_idx in range(num_features):
                feature_name = feature_map[feature_idx]
                header.append(f"{sensor_id}_{feature_name}")
        writer.writerow(header)
        
        # Recording loop
        start_time = time.time()
        end_time = start_time + duration
        scan_count = 0
        
        print(f"\nRecording started at {datetime.now().strftime('%H:%M:%S')}")
        print("Press Ctrl+C to stop recording early\n")
        
        try:
            while time.time() < end_time:
                scan_start = time.time()
                scan_count += 1
                
                # Perform a scan
                delegate = UMyoScanDelegate()
                scanner = btle.Scanner().withDelegate(delegate)
                devices = scanner.scan(scan_interval)
                
                for dev in devices:
                    device_name = dev.getValueText(9) or dev.getValueText(8)
                    if device_name and ("umyo" in device_name.lower() or "myo" in device_name.lower()):
                        parse_umyo_data(dev)
                
                # Check timeouts
                check_sensor_timeouts()
                
                # Write data to CSV
                timestamp = datetime.now().isoformat(timespec='milliseconds')
                row = [timestamp]
                
                # Add all sensor data to the row
                for sensor_id in range(8):
                    for feature_idx in range(num_features):
                        value = sensor_array[sensor_id, feature_idx]
                        row.append(value if not np.isnan(value) else '')
                
                writer.writerow(row)
                
                # Calculate time for next scan
                scan_elapsed = time.time() - scan_start
                sleep_time = max(0, scan_interval - scan_elapsed)
                if sleep_time > 0:
                    time.sleep(sleep_time)
                
                # Progress update every second
                if scan_count % int(1/scan_interval) == 0:
                    elapsed = time.time() - start_time
                    remaining = duration - elapsed
                    print(f"Progress: {elapsed:.1f}s / {duration}s ({(elapsed/duration)*100:.1f}%) - {scan_count} scans")
        
        except KeyboardInterrupt:
            print("\nRecording stopped early by user")
        
        finally:
            total_time = time.time() - start_time
            print(f"\nRecording completed!")
            print(f"Total recording time: {total_time:.2f} seconds")
            print(f"Total scans: {scan_count}")
            print(f"Average scan rate: {scan_count/total_time:.2f} Hz")
            print(f"Data saved to: {os.path.abspath(filename)}")
            print(f"{'='*70}")



if __name__ == "__main__":
    import argparse
    initialize_sensor_array(8,11)
    
    parser = argparse.ArgumentParser(description='uMyo Multi-Sensor BLE Scanner')
    parser.add_argument('--single', action='store_true',
                       help='Run a single scan instead of continuous')
    parser.add_argument('--time', type=float, default=0.5,
                       help='Scan duration in seconds (default: 0.5)')
    parser.add_argument('--interval', type=int,
                       help='Scan interval in milliseconds (overrides --time)')
    parser.add_argument('--sensorscan', type=int,
                       help='Which sensor to scan')
    
    #  arguments for logcsv
    parser.add_argument('--logcsv', type=str, metavar='FILENAME',
                       help='Logcsv Record data to CSV file (without extension)')
    parser.add_argument('--logduration', type=float, default=5.0,
                       help='Logcsv Recording duration in seconds (default: 5.0)')
    parser.add_argument('--logscaninterval', type=float, default=0.1,
                       help='Logcsv Scan interval during recording in seconds (default: 0.1)')

    
    args = parser.parse_args()
     # Handle logcsv mode
    if args.logcsv:
        logcsv(
            filename=args.logcsv,
            duration=args.logduration,
            scan_interval=args.logscaninterval
        )
    else:
    # Convert interval from milliseconds to seconds if provided
        scan_time = args.time
        if args.interval:
            scan_time = args.interval / 1000.0
    
    
        if args.sensorscan is not None:
        # Check specific sensor data
            data = get_sensor_data(args.sensorscan)
            if data:
                print(f"Sensor {args.sensorscan} data: {data}")
            else:
                print(f"No data for sensor {args.sensorscan}")
        else:
        # Scan for uMyo sensors (default behavior)
            scan_umyo_sensors(scan_time=scan_time, continuous=not args.single)
