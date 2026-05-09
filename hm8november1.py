#!/usr/bin/env python3
"""
uMyo Multi-Sensor BLE Scanner for Raspberry Pi
Displays raw advertisement data from multiple uMyo sensors
same as 8november1.py
"""

from bluepy import btle
import sys
import struct
import math
from datetime import datetime


sensor_data = {}
sensor_macAdress = {
    "1": "d7:69:c5:f9:66:d4",
    "2": "d7:99:33:80:2e:d4", 
    "3": "d7:1c:42:64:e5:d4",
    "4": "d7:b5:9b:02:ba:d4",
    "5": "d7:e8:b1:44:e1:d4",
    "6": "d7:f7:9e:7f:43:d4",
    "7": "d7:e6:53:e6:37:d4",
    "8": None
}

def update_sensor_data(mac_address, parsed_data, rssi, device_name):
    """Update data for a sensor by MAC address"""
    global sensor_data
    
    sensor_number = None
    for sensor_num, mac in sensor_macAdress.items():
        if mac and mac.lower() == mac_address.lower():
            sensor_number = sensor_num
            break
    
    if sensor_number and parsed_data:
        sensor_data[sensor_number] = {
            'timestamp': datetime.now(),
            'data': parsed_data,
            'rssi': rssi,
            'device_name': device_name,
            'mac_address': mac_address
        }
        return True
    return False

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
    Returns dictionary with parsed values
    """
    if len(data_bytes) < 15:
        return None
    
    parsed = {}
    
    # Byte 0: ADC ID (packet counter)
    parsed['adc_id'] = data_bytes[0]
    
    # Byte 1: Battery level
    batt_level = data_bytes[1]
    parsed['batt_level'] = batt_level
    #parsed['battery_voltage_mv'] = 2000 + batt_level * 10
    
    # Byte 2: Spectrum bin 0 (8-bit)
    parsed['sp0'] = struct.unpack('>b', bytes([data_bytes[2]]))[0]  # signed 8-bit
    
    # Byte 3: Average muscle level
    semg = data_bytes[3]
    parsed['semg_raw'] = semg
    parsed['semg'] = (semg * semg) >> 3    # You can use filteration methods for processed sEMG value  
    
    # Bytes 4-5: Spectrum bin 1 (16-bit big-endian)
    parsed['sp1'] = struct.unpack('>h', data_bytes[4:6])[0]
    
    # Bytes 6-7: Spectrum bin 2 (16-bit big-endian)
    parsed['sp2'] = struct.unpack('>h', data_bytes[6:8])[0]
    
    # Bytes 8-9: Spectrum bin 3 (16-bit big-endian)
    parsed['sp3'] = struct.unpack('>h', data_bytes[8:10])[0]
    
    # Calculate instant muscle level
    #parsed['muscle_level'] = parsed['sp2'] + 2 * parsed['sp3']     # You can use filteration methods for processed sEMG value  
    
    # Bytes 10-11: Quaternion W (16-bit big-endian)
    parsed['qw'] = struct.unpack('>h', data_bytes[10:12])[0]
    
    # Byte 12: Quaternion X (8-bit MSB only)
    parsed['qx'] = struct.unpack('>b', bytes([data_bytes[12]]))[0] << 8
    
    # Byte 13: Quaternion Y (8-bit MSB only)
    parsed['qy'] = struct.unpack('>b', bytes([data_bytes[13]]))[0] << 8
    
    # Byte 14: Quaternion Z (8-bit MSB only)
    parsed['qz'] = struct.unpack('>b', bytes([data_bytes[14]]))[0] << 8
    
    """# Normalize quaternion
    qw, qx, qy, qz = parsed['qw'], parsed['qx'], parsed['qy'], parsed['qz']
    norm = math.sqrt(qw*qw + qx*qx + qy*qy + qz*qz)
    if norm > 0:
        parsed['qw_norm'] = qw / norm
        parsed['qx_norm'] = qx / norm
        parsed['qy_norm'] = qy / norm
        parsed['qz_norm'] = qz / norm
        
        # Calculate roll, pitch, yaw from quaternion
        w, x, y, z = parsed['qw_norm'], parsed['qx_norm'], parsed['qy_norm'], parsed['qz_norm']
        
        # Roll (x-axis rotation)
        sinr_cosp = 2 * (w * x + y * z)
        cosr_cosp = 1 - 2 * (x * x + y * y)
        parsed['roll'] = math.atan2(sinr_cosp, cosr_cosp) * 180 / math.pi
        
        # Pitch (y-axis rotation)
        sinp = 2 * (w * y - z * x)
        if abs(sinp) >= 1:
            parsed['pitch'] = math.copysign(90, sinp)
        else:
            parsed['pitch'] = math.asin(sinp) * 180 / math.pi
        
        # Yaw (z-axis rotation)
        siny_cosp = 2 * (w * z + x * y)
        cosy_cosp = 1 - 2 * (y * y + z * z)
        parsed['yaw'] = math.atan2(siny_cosp, cosy_cosp) * 180 / math.pi
    """
    
    return parsed

def display_parsed_data(parsed):
    """
    Display parsed uMyo data in a readable format
    Raw data Part And calculated data part
    """
    print(f"\n  PARSED DATA:")
    print(f"  ├─ Packet ID: {parsed['adc_id']}")
    print(f"  ├─ RAW Battery :{parsed['batt_level']}")
    print(f"  ├─ RAW sEMG: {parsed['semg_raw']}")
    print(f"  ├─ RAW Spectrum Bins: sp0={parsed['sp0']}, sp1={parsed['sp1']}, sp2={parsed['sp2']}, sp3={parsed['sp3']}")
    print(f"  ├─ RAW Quaternion: w={parsed['qw']}, x={parsed['qx']}, y={parsed['qy']}, z={parsed['qz']}")
    """ print(f"  CALCULATED DATA:")
    print(f"  ├─ CALCULATED Battery : {parsed['battery_voltage_mv']} mV ")
    print(f"  ├─ CALCULATED Muscle level spekturm2 and 3(instant) : {parsed['muscle_level']}")
    print(f"  ├─ CALCULATED sEMG: {parsed['semg']}")
    if 'qw_norm' in parsed:
        print(f"  ├─ CALCULATED Quaternion (norm): w={parsed['qw_norm']:.3f}, x={parsed['qx_norm']:.3f}, y={parsed['qy_norm']:.3f}, z={parsed['qz_norm']:.3f}")
        print(f"  └─ CALCULATED Orientation: Roll={parsed['roll']:.1f}°, Pitch={parsed['pitch']:.1f}°, Yaw={parsed['yaw']:.1f}°")
"""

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
    if parsed_data:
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
            
            if not umyo_found:
                print("  No uMyo sensors found in this scan cycle")
            
            # Show summary of known devices
            if delegate.umyo_devices:
                print(f"\n[Summary] Active uMyo sensors: {len(delegate.umyo_devices)}")
                for addr, name in delegate.umyo_devices.items():
                    print(f"  - {addr}: {name}")
            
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

def get_sensor_data(sensor_number):
    """Get latest data for specific sensor (1-8)"""
    return sensor_data.get(str(sensor_number))

def get_all_sensor_data():
    """Get data for all active sensors"""
    return sensor_data.copy()

def get_available_sensors():
    """List which sensors are currently active"""
    return list(sensor_data.keys())

def clear_sensor_data():
    """Clear all sensor data (for testing/reset)"""
    global sensor_data
    sensor_data = {}

def list_all_devices(scan_time=10.0):
    """
    List all BLE devices to help identify uMyo sensors
    """
    try:
        scanner = btle.Scanner()
        print(f"Scanning for all BLE devices for {scan_time} seconds...\n")
        
        devices = scanner.scan(scan_time)
        
        print(f"\nFound {len(devices)} device(s):\n")
        for dev in devices:
            device_name = dev.getValueText(9) or dev.getValueText(8) or "Unknown"
            print(f"Address: {dev.addr}")
            print(f"Name: {device_name}")
            print(f"RSSI: {dev.rssi} dBm")
            print(f"-"*40)
    
    except KeyboardInterrupt:
        print("\n\nScan stopped by user")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='uMyo Multi-Sensor BLE Scanner')
    parser.add_argument('--list', action='store_true', 
                       help='List all BLE devices (helps identify uMyo sensors)')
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
    
    if args.list:
        # List all devices to help identify uMyo sensors
        list_all_devices(scan_time=scan_time)
    elif args.sensorscan:
        # Check specific sensor data
        data = get_sensor_data(args.sensorscan)
        if data:
            print(f"Sensor {args.sensorscan} data: {data}")
        else:
            print(f"No data for sensor {args.sensorscan}")
    else:
        # Scan for uMyo sensors (default behavior)
        scan_umyo_sensors(scan_time=scan_time, continuous=not args.single)

"""sensor_data = {
    "1": {  # Sensor 1 data
        'timestamp': datetime(...),
        'data': { ... },  # This contains the parsed sensor values
        'rssi': -45,
        'device_name': 'uMyo_123',
        'mac_address': 'd7:69:c5:f9:66:d4'
    },
    "2": {  # Sensor 2 data
        'timestamp': datetime(...),
        'data': { ... },
        'rssi': -50,
        'device_name': 'uMyo_456', 
        'mac_address': 'd7:99:33:80:2e:d4'
    }
    # ... etc for sensors 3-8
}"""

"""# Direct access to the global dictionary
if "1" in sensor_data:
    raw_emg = sensor_data["1"]['data']['semg_raw']
    print(f"Sensor 1 Raw EMG: {raw_emg}")
else:
    print("Sensor 1 not found")
"""