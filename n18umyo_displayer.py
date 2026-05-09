#!/usr/bin/env python3
"""
uMyo Displayer Process
Handles array updates and display output
"""

import time
import numpy as np
from datetime import datetime
from n18umyo_shared_config import *

def print_sensor_array(sensor_array):
    """Display the 8x5 sensor array in a clean format"""
    feature_map = get_feature_mapping()  
    feature_names = [feature_map[i] for i in range(NUM_FEATURES)]
    
    print(f"\n[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] 8x{NUM_FEATURES} SENSOR ARRAY")
    print("-" * 80)
    
    # Header with feature names
    header = "Sensor | " + " | ".join([f"{name:>10}" for name in feature_names])
    print(header)
    print("-" * 80)
    
    # Data rows for each sensor
    for sensor_id in range(8):
        row_data = []
        for col_idx in range(NUM_FEATURES): 
            value = sensor_array[sensor_id, col_idx]
            if np.isnan(value):
                row_data.append("       NaN")
            else:
                row_data.append(f"{value:10.2f}")
        
        row_str = " | ".join(row_data)
        print(f"  {sensor_id}    | {row_str}")
    
    print("=" * 80)

def check_sensor_timeouts(sensor_array, last_update_array, current_time):
    """Clear sensor data if no update received within timeout period"""
    timeout_count = 0
    for sensor_id in range(8):
        if last_update_array[sensor_id] > 0:
            elapsed = current_time - last_update_array[sensor_id]
            if elapsed > TIMEOUT_SECONDS:
                sensor_array[sensor_id, :] = np.nan
                last_update_array[sensor_id] = 0
                timeout_count += 1
    
    if timeout_count > 0:
        print(f"[Displayer] {timeout_count} sensors timed out")

def displayer_process(parsed_data_queue, shared_resources, command_queue):
    """Displayer updates array and shows data whenever averages are ready"""
    sensor_array = get_shared_array(shared_resources['shared_array_block'])
    last_update_array = shared_resources['last_update_array']
    
    update_count = 0
    last_display_time = 0
    display_interval = 0.1  # Minimum time between displays
    
    print("Displayer process started - ready for data")
    
    while True:
        current_time = time.time()
        
        # Check for stop command
        if not command_queue.empty():
            cmd = command_queue.get()
            if cmd == "STOP":
                print("Displayer process stopping...")
                # Final display before exit
                print_sensor_array(sensor_array)
                break
        
        # Process all available parsed data (averaged data)
        processed_count = 0
        while not parsed_data_queue.empty():
            try:
                parsed_data = parsed_data_queue.get_nowait()
                sensor_number = get_sensor_number_from_mac(parsed_data.mac_address)
                if sensor_number is not None:
                    # Update shared array with averaged data
                    sensor_array[sensor_number, :] = parsed_data.parsed_array
                    last_update_array[sensor_number] = parsed_data.timestamp
                    processed_count += 1
                    update_count += 1
            except:
                break  # No more data in queue
        
        # Check timeouts periodically
        if current_time - last_display_time >= 1.0:  # Check timeouts every second
            check_sensor_timeouts(sensor_array, last_update_array, current_time)
        
        # Display whenever we have new averaged data (with minimum interval)
        if processed_count > 0 and (current_time - last_display_time >= display_interval):
            print_sensor_array(sensor_array)
            last_display_time = current_time
            
            # Print status every 10 updates
            if update_count % 10 == 0:
                active_sensors = np.sum(~np.isnan(sensor_array[:, 0]))
                print(f"[Displayer] Updates: {update_count}, Active sensors: {active_sensors}/8")
        
        # Small sleep to prevent CPU spinning when no data
        if processed_count == 0:
            time.sleep(0.005)
    
    print(f"Displayer process stopped. Total updates: {update_count}")

if __name__ == "__main__":
    print("This is the displayer process module.")
    print("Run umyo_main.py to start the complete system.")