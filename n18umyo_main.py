#!/usr/bin/env python3
"""
uMyo Multi-Sensor BLE Scanner - Main Process
Starts and manages all 3 processes: Scanner, Parser, Displayer
"""

import multiprocessing as mp
import time
import signal
import sys
from n18umyo_shared_config import *
from n18umyo_scanner import scanner_process
from n18umyo_parser import parser_process
from n18umyo_displayer import displayer_process

def initialize_shared_resources():
    """Initialize all shared resources for multiprocessing"""
    # Shared sensor array (8x5)
    shared_array_block, sensor_array = create_shared_sensor_array()
    
    # Shared last update times
    last_update_block = mp.Array(ctypes.c_double, NUM_SENSORS)
    last_update_array = np.frombuffer(last_update_block.get_obj(), dtype=np.float64)
    last_update_array.fill(0)
    
    # Queues for inter-process communication
    raw_data_queue = mp.Queue(maxsize=200)    # Raw BLE data
    parsed_data_queue = mp.Queue(maxsize=200) # Parsed sensor data  
    command_queue = mp.Queue()                # Process control commands
    
    return {
        'shared_array_block': shared_array_block,
        'sensor_array': sensor_array,
        'last_update_block': last_update_block,
        'last_update_array': last_update_array,
        'raw_data_queue': raw_data_queue,
        'parsed_data_queue': parsed_data_queue,
        'command_queue': command_queue
    }

def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully"""
    print("\nCtrl+C pressed - shutting down...")
    sys.exit(0)

def main():
    """Main function to start and manage all processes"""
    # Register signal handler for graceful shutdown
    signal.signal(signal.SIGINT, signal_handler)
    
    print("=" * 70)
    print("uMyo Multi-Sensor BLE Scanner with Multiprocessing")
    print("=" * 70)
    print(f"Features: {list(get_feature_mapping().values())}")
    print(f"Using {NUM_SENSORS} sensors with {NUM_FEATURES} features each")
    print("Processes: Scanner → Parser (500ms avg) → Displayer")
    print("=" * 70)
    
    # Initialize shared resources
    print("Initializing shared resources...")
    shared_resources = initialize_shared_resources()
    
    # Create process list
    processes = []
    
    try:
        # Start Scanner Process
        print("Starting Scanner process...")
        scanner = mp.Process(
            target=scanner_process,
            args=(
                shared_resources['raw_data_queue'],
                shared_resources['command_queue'],
                0.5  # scan_time
            ),
            name="Scanner"
        )
        processes.append(scanner)
        scanner.start()
        
        # Start Parser Process  
        print("Starting Parser process...")
        parser = mp.Process(
            target=parser_process,
            args=(
                shared_resources['raw_data_queue'],
                shared_resources['parsed_data_queue'], 
                shared_resources['command_queue'],
                0.5  # averaging_interval (500ms)
            ),
            name="Parser"
        )
        processes.append(parser)
        parser.start()
        
        # Start Displayer Process
        print("Starting Displayer process...")
        displayer = mp.Process(
            target=displayer_process,
            args=(
                shared_resources['parsed_data_queue'],
                shared_resources,
                shared_resources['command_queue']
            ),
            name="Displayer"
        )
        processes.append(displayer)
        displayer.start()
        
        # Wait for processes to initialize
        time.sleep(2)
        
        print("\n" + "=" * 70)
        print("ALL PROCESSES STARTED SUCCESSFULLY!")
        print("=" * 70)
        print("Scanner  →  Parser (500ms avg)  →  Displayer")
        print(f"Using {len(processes)} CPU cores in parallel")
        print("Press Ctrl+C to stop all processes gracefully")
        print("=" * 70)
        
        # Monitor processes and keep main alive
        while True:
            time.sleep(1)
            
            # Check if any process died unexpectedly
            for p in processes:
                if not p.is_alive():
                    print(f"ERROR: Process {p.name} died unexpectedly!")
                    print("Shutting down system...")
                    raise Exception(f"Process {p.name} terminated")
            
            # Print system status every 30 seconds
            if int(time.time()) % 30 == 0:
                active_processes = sum(1 for p in processes if p.is_alive())
                print(f"[System] Active processes: {active_processes}/3")
                
    except KeyboardInterrupt:
        print("\nShutdown signal received...")
    except Exception as e:
        print(f"\nSystem error: {e}")
    finally:
        # Graceful shutdown
        print("\n" + "=" * 70)
        print("Stopping all processes...")
        print("=" * 70)
        
        # Send stop command to all processes
        for _ in range(5):  # Send multiple to ensure all get it
            try:
                shared_resources['command_queue'].put("STOP", timeout=1)
            except:
                break
        
        # Wait for processes to finish
        for i, p in enumerate(processes):
            if p.is_alive():
                print(f"Waiting for {p.name} to stop...")
                p.join(timeout=3.0)
                if p.is_alive():
                    print(f"Force terminating {p.name}...")
                    p.terminate()
        
        # Clean up queues
        try:
            while not shared_resources['raw_data_queue'].empty():
                shared_resources['raw_data_queue'].get_nowait()
            while not shared_resources['parsed_data_queue'].empty():
                shared_resources['parsed_data_queue'].get_nowait()
        except:
            pass
        
        print("=" * 70)
        print("All processes stopped. System shutdown complete.")
        print("=" * 70)

if __name__ == "__main__":
    # Check if running with sudo (required for BLE)
    import os
    if os.geteuid() != 0:
        print("ERROR: This script must be run with sudo for BLE access!")
        print("Please run: sudo python3 umyo_main.py")
        sys.exit(1)
    
    main()