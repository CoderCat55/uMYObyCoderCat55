#!/usr/bin/env python3
"""
uMyo Parser Process with 500ms Averaging
Handles parsing and temporal averaging
"""

import time
import numpy as np
from n18umyo_shared_config import *

class ParserWithAveraging:
    def __init__(self, averaging_interval=0.5):  # 500ms
        self.averaging_interval = averaging_interval
        self.sensor_buffers = {}  # mac -> list of parsed_arrays
        self.last_average_time = time.time()
        self.total_packets = 0
    
    def add_data(self, mac_address, parsed_array):
        """Add new data to buffer"""
        if mac_address not in self.sensor_buffers:
            self.sensor_buffers[mac_address] = []
        
        self.sensor_buffers[mac_address].append(parsed_array)
        self.total_packets += 1
    
    def calculate_averages(self):
        """Calculate average: total values / packet count"""
        averages = {}
        
        for mac_address, buffer in self.sensor_buffers.items():
            if not buffer:
                continue
                
            # Simple averaging: sum / count
            stacked_data = np.stack(buffer)
            sum_values = np.nansum(stacked_data, axis=0)
            count_values = np.sum(~np.isnan(stacked_data), axis=0)
            
            # Avoid division by zero
            avg_data = np.where(count_values > 0, sum_values / count_values, np.nan)
            averages[mac_address] = avg_data
            
            # Clear buffer after averaging
            self.sensor_buffers[mac_address] = []
        
        self.last_average_time = time.time()
        return averages

def parser_process(raw_data_queue, parsed_data_queue, command_queue, averaging_interval=0.5):
    """Parser with simple 500ms averaging - runs continuously"""
    averaging_engine = ParserWithAveraging(averaging_interval)
    parse_count = 0
    last_status_time = time.time()
    
    print("Parser process started - ready for data")
    
    while True:
        current_time = time.time()
        
        # Check for stop command
        if not command_queue.empty():
            cmd = command_queue.get()
            if cmd == "STOP":
                print("Parser process stopping...")
                # Send any remaining averages before exiting
                averages = averaging_engine.calculate_averages()
                for mac_address, avg_data in averages.items():
                    parsed_data = ParsedSensorData(
                        mac_address, avg_data, -1, "Averaged", current_time
                    )
                    try:
                        parsed_data_queue.put(parsed_data, timeout=0.001)
                    except:
                        pass
                break
        
        # Process all available raw data
        processed_this_cycle = 0
        while not raw_data_queue.empty():
            try:
                raw_data = raw_data_queue.get_nowait()
                
                # Parse the raw bytes using your exact function
                parsed_array = parse_umyo_packet(raw_data.raw_bytes)
                
                if parsed_array is not None:
                    # Add to averaging buffer
                    averaging_engine.add_data(raw_data.mac_address, parsed_array)
                    processed_this_cycle += 1
                    parse_count += 1
                    
            except:
                break  # No more data in queue
        
        # Calculate averages every 500ms
        if current_time - averaging_engine.last_average_time >= averaging_interval:
            averages = averaging_engine.calculate_averages()
            
            # Send averaged data to displayer
            avg_count = 0
            for mac_address, avg_data in averages.items():
                parsed_data = ParsedSensorData(
                    mac_address, 
                    avg_data, 
                    rssi=-1,  # No RSSI averaging as requested
                    device_name="Averaged", 
                    timestamp=current_time
                )
                try:
                    parsed_data_queue.put(parsed_data, timeout=0.001)
                    avg_count += 1
                except:
                    pass  # Queue full
            
            # Print parser status occasionally
            if current_time - last_status_time >= 5.0:  # Every 5 seconds
                print(f"[Parser] Total packets: {parse_count}, Averaged sensors: {avg_count}")
                last_status_time = current_time
        
        # Small sleep to prevent CPU spinning when no data
        if processed_this_cycle == 0:
            time.sleep(0.001)
    
    print(f"Parser process stopped. Total packets processed: {parse_count}")

if __name__ == "__main__":
    print("This is the parser process module.")
    print("Run umyo_main.py to start the complete system.")