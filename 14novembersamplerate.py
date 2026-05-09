#!/usr/bin/env python3
from bluepy import btle
import time
import numpy as np
from datetime import datetime

def find_umyo_rate(mac_address, duration=5):
    timestamps = []
    adc_ids = []
    packet_count = 0
    
    class ScanDelegate(btle.DefaultDelegate):
        def __init__(self):
            super().__init__()
            self.packet_count = 0
            
        def handleDiscovery(self, dev, isNewDev, isNewData):
            if dev.addr.lower() == mac_address.lower():
                current_time = time.time()
                formatted_time = datetime.now().strftime('%H:%M:%S.%f')[:-3]
                
                # Try to extract ADC ID from manufacturer data
                adc_id = "Unknown"
                for (adtype, desc, value) in dev.getScanData():
                    if adtype == 255:  # Manufacturer Specific Data
                        try:
                            data_bytes = bytes.fromhex(value)
                            if len(data_bytes) >= 1:
                                adc_id = data_bytes[0]  # First byte is usually ADC ID/packet counter
                        except:
                            adc_id = "Parse Error"
                
                timestamps.append(current_time)
                adc_ids.append(adc_id)
                self.packet_count += 1
                
                print(f"[{formatted_time}] Sensor {mac_address} - ADC: {adc_id} - RSSI: {dev.rssi}dBm - Packet: {self.packet_count}")
    
    scanner = btle.Scanner().withDelegate(ScanDelegate())
    
    print(f"Scanning {mac_address} for {duration} seconds...")
    print("-" * 70)
    start = time.time()
    
    while time.time() - start < duration:
        scanner.scan(0.005)  # 5ms ultra-short scans
    
    print("-" * 70)
    
    if len(timestamps) > 10:
        intervals = np.diff(timestamps)
        rate = 1.0 / np.mean(intervals)
        
        # Calculate packet statistics
        lost_packets = 0
        if all(isinstance(id, int) for id in adc_ids if id != "Unknown"):
            valid_ids = [id for id in adc_ids if isinstance(id, int)]
            if valid_ids:
                expected_packets = max(valid_ids) - min(valid_ids) + 1
                lost_packets = expected_packets - len(valid_ids)
        
        print(f"SUMMARY for {mac_address}:")
        print(f"  Total packets received: {len(timestamps)}")
        print(f"  Sampling rate: {rate:.1f} Hz")
        print(f"  Average interval: {np.mean(intervals)*1000:.1f}ms")
        print(f"  Min/Max interval: {np.min(intervals)*1000:.1f}ms / {np.max(intervals)*1000:.1f}ms")
        print(f"  Estimated lost packets: {lost_packets}")
        print(f"  Packet success rate: {(len(timestamps)/(len(timestamps)+lost_packets))*100:.1f}%" if lost_packets > 0 else "  Packet success rate: 100%")
        
        return rate
    else:
        print(f"Not enough packets received: {len(timestamps)} packets")
        return None

# Test your uMyo sensors
umyo_macs = ["d7:69:c5:f9:66:d4"]  # sensor 0
for mac in umyo_macs:
    result = find_umyo_rate(mac, duration=10)  # Increased to 10 seconds for better stats
    print("\n")