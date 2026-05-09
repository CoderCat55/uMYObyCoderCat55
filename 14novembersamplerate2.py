#!/usr/bin/env python3
from bluepy import btle
import time
import numpy as np
from datetime import datetime

def find_umyo_rate(mac_address, duration=5):
    timestamps = []
    adc_ids = []
    packet_count = 0
    last_time = None  # Track last packet time
    
    class ScanDelegate(btle.DefaultDelegate):
        def __init__(self):
            super().__init__()
            self.packet_count = 0
            self.last_time = None
            
        def handleDiscovery(self, dev, isNewDev, isNewData):
            if dev.addr.lower() == mac_address.lower():
                current_time = time.time()
                formatted_time = datetime.now().strftime('%H:%M:%S.%f')[:-3]
                
                # Calculate interval since last packet
                interval_ms = 0
                if self.last_time is not None:
                    interval_ms = (current_time - self.last_time) * 1000
                self.last_time = current_time
                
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
                
                # Show interval since last packet in real-time
                print(f"[{formatted_time}] Sensor {mac_address} - ADC: {adc_id} - Interval: {interval_ms:5.1f}ms - RSSI: {dev.rssi}dBm - Packet: {self.packet_count}")
    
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
        avg_interval_ms = np.mean(intervals) * 1000  # Calculate average in milliseconds
        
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
        print(f"  Average interval: {avg_interval_ms:.1f}ms")  # Now printing average ms
        print(f"  Min/Max interval: {np.min(intervals)*1000:.1f}ms / {np.max(intervals)*1000:.1f}ms")
        print(f"  Estimated lost packets: {lost_packets}")
        print(f"  Packet success rate: {(len(timestamps)/(len(timestamps)+lost_packets))*100:.1f}%" if lost_packets > 0 else "  Packet success rate: 100%")
        
        return rate, avg_interval_ms  # Return both values
    else:
        print(f"Not enough packets received: {len(timestamps)} packets")
        return None, None

# Test your uMyo sensors
umyo_macs = ["d7:69:c5:f9:66:d4"]  # sensor 0
for mac in umyo_macs:
    result, avg_ms = find_umyo_rate(mac, duration=10)  # Increased to 10 seconds for better stats
    if result:
        print(f"\nFinal result: {result:.1f}Hz = {avg_ms:.1f}ms average interval")
    print("\n")