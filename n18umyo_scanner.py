#!/usr/bin/env python3
"""
uMyo Scanner Process
Only handles BLE scanning - no parsing!
"""

from bluepy import btle
import time
from n18umyo_shared_config import *

class UMyoScanDelegate(btle.DefaultDelegate):
    def __init__(self):
        btle.DefaultDelegate.__init__(self)
    
    def handleDiscovery(self, dev, isNewDev, isNewData):
        # We handle everything in the main scanner process
        pass

def extract_raw_bytes(dev):
    """Extract raw manufacturer data from BLE device"""
    for (adtype, desc, value) in dev.getScanData():
        if adtype == 255:  # Manufacturer Specific Data
            try:
                data_bytes = bytes.fromhex(value)
                if len(data_bytes) >= 15:
                    return data_bytes
                
                # Try to find uMyo marker if data is longer
                umyo_marker = b'\x75\x4D\x79\x6F'  # "uMyo"
                marker_pos = data_bytes.find(umyo_marker)
                
                if marker_pos != -1:
                    # Find data after the marker
                    data_start = marker_pos + len(umyo_marker)
                    if data_start + 15 <= len(data_bytes):
                        payload = data_bytes[data_start:data_start+15]
                        return payload
            except Exception as e:
                print(f"  → Byte extraction error: {e}")
    return None

def scanner_process(raw_data_queue, command_queue, scan_time=0.5):
    """Scanner only - no parsing! Runs continuously."""
    delegate = UMyoScanDelegate()
    
    try:
        scanner = btle.Scanner().withDelegate(delegate)
        print("Scanner process started - BLE initialized")
    except Exception as e:
        print(f"Scanner BLE init error: {e}")
        return
    
    scan_count = 0
    
    while True:
        # Check if we should stop
        if not command_queue.empty():
            cmd = command_queue.get()
            if cmd == "STOP":
                print("Scanner process stopping...")
                break
        
        scan_count += 1
        devices_found = 0
        
        try:
            # Scan for devices
            devices = scanner.scan(scan_time)
            
            for dev in devices:
                device_name = dev.getValueText(9) or dev.getValueText(8)
                if device_name and ("umyo" in device_name.lower() or "myo" in device_name.lower()):
                    # Extract raw data
                    raw_bytes = extract_raw_bytes(dev)
                    if raw_bytes:
                        raw_data = RawSensorData(
                            dev.addr, 
                            raw_bytes, 
                            dev.rssi, 
                            device_name,
                            time.time()
                        )
                        # Put in queue (fast, non-blocking)
                        try:
                            raw_data_queue.put(raw_data, timeout=0.001)
                            devices_found += 1
                        except:
                            # Queue full - skip this packet (rare)
                            pass
            
            # Print scanner status occasionally
            if scan_count % 10 == 0:
                print(f"[Scanner] Scan #{scan_count}, Devices found: {devices_found}")
                
        except Exception as e:
            print(f"Scanner error: {e}")
            time.sleep(0.1)  # Brief pause on error
    
    print("Scanner process stopped")

if __name__ == "__main__":
    print("This is the scanner process module.")
    print("Run umyo_main.py to start the complete system.")