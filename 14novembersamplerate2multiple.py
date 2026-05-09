#!/usr/bin/env python3
"""multiple version of 14novembersamplerate2.py"""
from bluepy import btle
import time
import numpy as np
from datetime import datetime
import csv
import argparse

parser = argparse.ArgumentParser(description="uMyo Sensor Scanner")
parser.add_argument("--duration", type=int, default=10, help="Tarama süresi (saniye)")
parser.add_argument("--scan_interval", type=float, default=0.005, help="Tarama intervali (saniye)")
parser.add_argument("--csv_filename", type=str, default="sensor_data.csv", help="CSV dosya adı")
args = parser.parse_args()

def write_to_csv(filename, data):
    with open(filename, mode='w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(["timestamp", "adc_id", "interval_ms", "rssi", "packet_count", "sensor_mac"])
        for row in data:
            writer.writerow(row)

def find_umyo_rate(mac_address, duration=5, scan_interval=0.005):
    timestamps = []
    adc_ids = []
    rssi_values = []
    packet_count = 0
    last_time = None
    data = []  # Collect all data for CSV

    class ScanDelegate(btle.DefaultDelegate):
        def __init__(self):
            super().__init__()
            self.packet_count = 0
            self.last_time = None

        def handleDiscovery(self, dev, isNewDev, isNewData):
            if dev.addr.lower() == mac_address.lower():
                current_time = time.time()
                formatted_time = datetime.now().strftime('%H:%M:%S.%f')[:-3]
                interval_ms = 0
                if self.last_time is not None:
                    interval_ms = (current_time - self.last_time) * 1000
                self.last_time = current_time
                adc_id = "Unknown"
                for (adtype, desc, value) in dev.getScanData():
                    if adtype == 255:
                        try:
                            data_bytes = bytes.fromhex(value)
                            if len(data_bytes) >= 1:
                                adc_id = data_bytes[0]
                        except:
                            adc_id = "Parse Error"
                timestamps.append(current_time)
                adc_ids.append(adc_id)
                rssi_values.append(dev.rssi)
                self.packet_count += 1
                data.append([current_time, adc_id, interval_ms, dev.rssi, self.packet_count, mac_address])
                print(f"[{formatted_time}] Sensor {mac_address} - ADC: {adc_id} - Interval: {interval_ms:5.1f}ms - RSSI: {dev.rssi}dBm - Packet: {self.packet_count}")

    scanner = btle.Scanner().withDelegate(ScanDelegate())
    print(f"Scanning {mac_address} for {duration} seconds...")
    start = time.time()
    while time.time() - start < duration:
        scanner.scan(scan_interval)  # Use user-provided interval
    # ... rest of the function (summary stats, etc.)
    return data  # Return collected data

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

all_sensor_data = []
for mac in sensor_macAdress.values():
    if mac:
        sensor_data = find_umyo_rate(mac, duration=args.duration, scan_interval=args.scan_interval)
        all_sensor_data.extend(sensor_data)

write_to_csv(args.csv_filename, all_sensor_data)
