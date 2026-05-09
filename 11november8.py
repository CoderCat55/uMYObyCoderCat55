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

# Global dictionary to track last update time for each sensor
sensor_last_update = {i: 0 for i in range(8)}
TIMEOUT_SECONDS = 1  # Sensör 1 saniye veri göndermezse timeout

sensor_array = None  # This will hold our 8x10 numpy array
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
    Ordered EXACTLY as they appear in display_parsed_data
    """
    return {
        # Order matches display_parsed_data print order:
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
        10: 'qz',                  # Quaternion Z (fifth in display - part of raw quaternion)
        
        # Additional calculated features (not in the main display but available)
        11: 'battery_voltage_mv',  # Calculated battery voltage
        12: 'semg',                # Processed EMG value
        13: 'qw_norm',             # Normalized quaternion W
        14: 'qx_norm',             # Normalized quaternion X
        15: 'qy_norm',             # Normalized quaternion Y
        16: 'qz_norm',             # Normalized quaternion Z
        17: 'roll',                # Roll angle (degrees)
        18: 'pitch',               # Pitch angle (degrees)
        19: 'yaw'                  # Yaw angle (degrees)
        # Total: 20 features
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

def update_sensor_array(sensor_id, psd):
    """
    Update the numpy array with new sensor data
    Args:
        sensor_id: 0-7 (sensor index)
        psd: numpy array from parse_umyo_packet
    """
    global sensor_array
    if psd is not None:
        sensor_array[sensor_id, :] = psd  # ← ADD THE COLON ":"

def update_sensor_data(mac_address, parsed_data, rssi, device_name):
    """Update data for a sensor by MAC address - directly to numpy array"""
    global sensor_array, sensor_last_update
    
    if parsed_data is None:
        return False
        
    if not isinstance(parsed_data, np.ndarray):
        return False
    
    sensor_number = None
    for sensor_num, mac in sensor_macAdress.items():
        if mac and mac.lower() == mac_address.lower():
            sensor_number = sensor_num
            break
    
    if sensor_number is not None:
        update_sensor_array(sensor_number, parsed_data)
        sensor_last_update[sensor_number] = time.time()  # Güncelleme zamanını kaydet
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
            for col_idx in range(num_features):  # ← Change 10 to num_features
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
    psd = np.full(20, np.nan, dtype=np.float32)
    
    # Byte 0: ADC ID (packet counter)
    psd[0] = data_bytes[0]  # adc_id
    
    # Byte 1: Battery level
    batt_level = data_bytes[1]
    psd[1] = batt_level  # batt_level
    psd[11] = 2000 + batt_level * 10  # battery_voltage_mv
    
    # Byte 2: Spectrum bin 0 (8-bit)
    psd[3] = struct.unpack('>b', bytes([data_bytes[2]]))[0]  # sp0
    
    # Byte 3: Average muscle level
    semg = data_bytes[3]
    psd[2] = semg  # semg_raw
    psd[12] = (semg * semg) >> 3  # semg (processed)
    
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
    
    # Normalize quaternion and calculate orientation
    qw, qx, qy, qz = psd[7], psd[8], psd[9], psd[10]
    norm = math.sqrt(qw*qw + qx*qx + qy*qy + qz*qz)
    if norm > 0:
        psd[13] = qw / norm  # qw_norm
        psd[14] = qx / norm  # qx_norm
        psd[15] = qy / norm  # qy_norm
        psd[16] = qz / norm  # qz_norm
        
        # Calculate roll, pitch, yaw from quaternion
        w, x, y, z = psd[13], psd[14], psd[15], psd[16]
        
        # Roll (x-axis rotation)
        sinr_cosp = 2 * (w * x + y * z)
        cosr_cosp = 1 - 2 * (x * x + y * y)
        psd[17] = math.atan2(sinr_cosp, cosr_cosp) * 180 / math.pi  # roll
        
        # Pitch (y-axis rotation)
        sinp = 2 * (w * y - z * x)
        if abs(sinp) >= 1:
            psd[18] = math.copysign(90, sinp)  # pitch
        else:
            psd[18] = math.asin(sinp) * 180 / math.pi  # pitch
        
        # Yaw (z-axis rotation)
        siny_cosp = 2 * (w * z + x * y)
        cosy_cosp = 1 - 2 * (y * y + z * z)
        psd[19] = math.atan2(siny_cosp, cosy_cosp) * 180 / math.pi  # yaw
    
    return psd

def display_parsed_data(psd):
    """
    Display parsed uMyo data in a readable format
    Raw data Part And calculated data part
    """
    print(f"\n  PARSED DATA:")
    print(f"  ├─ Packet ID: {psd[0]:.0f}")
    print(f"  ├─ RAW Battery: {psd[1]:.0f}")
    print(f"  ├─ RAW sEMG: {psd[2]:.0f}")
    print(f"  ├─ RAW Spectrum Bins: sp0={psd[3]:.0f}, sp1={psd[4]:.0f}, sp2={psd[5]:.0f}, sp3={psd[6]:.0f}")
    print(f"  ├─ RAW Quaternion: w={psd[7]:.0f}, x={psd[8]:.0f}, y={psd[9]:.0f}, z={psd[10]:.0f}")
    
    print(f"  CALCULATED DATA:")
    print(f"  ├─ CALCULATED Battery: {psd[11]:.0f} mV")
    print(f"  ├─ CALCULATED sEMG: {psd[12]:.0f}")
    if not math.isnan(psd[13]): 
        print(f"  ├─ CALCULATED Quaternion (norm): w={psd[13]:.3f}, x={psd[14]:.3f}, y={psd[15]:.3f}, z={psd[16]:.3f}")
        print(f"  └─ CALCULATED Orientation: Roll={psd[17]:.1f}°, Pitch={psd[18]:.1f}°, Yaw={psd[19]:.1f}°")

def parse_umyo_data(dev):
    """
    Parse and display uMyo sensor data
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
        display_parsed_data(parsed_data)
        update_sensor_data(dev.addr, parsed_data, dev.rssi, device_name) #store the data
    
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
                    print_sensor_array()
                      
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

if __name__ == "__main__":
    import argparse
    initialize_sensor_array(8,20)
    
    parser = argparse.ArgumentParser(description='uMyo Multi-Sensor BLE Scanner')
    parser.add_argument('--single', action='store_true',
                       help='Run a single scan instead of continuous')
    parser.add_argument('--time', type=float, default=0.5,
                       help='Scan duration in seconds (default: 0.5)')
    parser.add_argument('--interval', type=int,
                       help='Scan interval in milliseconds (overrides --time)')
    parser.add_argument('--sensorscan', type=int,
                       help='Which sensor to scan')

    
    args = parser.parse_args()
    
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
