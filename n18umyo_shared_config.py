#!/usr/bin/env python3
"""
uMyo Shared Configuration and Data Structures
Used by all processes in the multiprocessing system
"""

import numpy as np
import multiprocessing as mp
from multiprocessing import shared_memory
import ctypes
import struct

# Global configuration
TIMEOUT_SECONDS = 1
NUM_SENSORS = 8
NUM_FEATURES = 5  # Only 5 essential features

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

def create_shared_sensor_array():
    """Create a shared memory numpy array for sensor data (8x5)"""
    shared_block = mp.Array(ctypes.c_float, NUM_SENSORS * NUM_FEATURES)
    np_array = np.frombuffer(shared_block.get_obj(), dtype=np.float32)
    np_array = np_array.reshape(NUM_SENSORS, NUM_FEATURES)
    np_array.fill(np.nan)
    return shared_block, np_array

def get_shared_array(shared_block):
    """Get numpy array from shared memory block"""
    np_array = np.frombuffer(shared_block.get_obj(), dtype=np.float32)
    return np_array.reshape(NUM_SENSORS, NUM_FEATURES)

# Data structures
class RawSensorData:
    def __init__(self, mac_address, raw_bytes, rssi, device_name, timestamp=None):
        self.mac_address = mac_address
        self.raw_bytes = raw_bytes
        self.rssi = rssi
        self.device_name = device_name
        self.timestamp = timestamp

class ParsedSensorData:
    def __init__(self, mac_address, parsed_array, rssi, device_name, timestamp=None):
        self.mac_address = mac_address
        self.parsed_array = parsed_array  # numpy array (5 features)
        self.rssi = rssi
        self.device_name = device_name
        self.timestamp = timestamp

# Your existing functions
def get_feature_mapping():
    """
    Define which parsed data goes to which column in the array
    """
    return {
        0: 'semg_raw',             # RAW sEMG 
        1: 'qw',                   # Quaternion W 
        2: 'qx',                   # Quaternion X 
        3: 'qy',                   # Quaternion Y 
        4: 'qz',                  # Quaternion Z 
    }

def parse_umyo_packet(data_bytes):
    """
    Parse uMyo sensor packet according to specification
    Returns numpy array with parsed values (psd - parsed sensor data)
    """
    if len(data_bytes) < 15:
        return None
    
    # Initialize parsed sensor data array with NaN values
    psd = np.full(5, np.nan, dtype=np.float32)
    
    # Byte 3: Average muscle level
    semg = data_bytes[3]
    psd[0] = semg  # semg_raw
    
    # Bytes 10-11: Quaternion W (16-bit big-endian)
    psd[1] = struct.unpack('>h', data_bytes[10:12])[0]  # qw
    
    # Byte 12: Quaternion X (8-bit MSB only)
    psd[2] = struct.unpack('>b', bytes([data_bytes[12]]))[0] << 8  # qx
    
    # Byte 13: Quaternion Y (8-bit MSB only)
    psd[3] = struct.unpack('>b', bytes([data_bytes[13]]))[0] << 8  # qy
    
    # Byte 14: Quaternion Z (8-bit MSB only)
    psd[4] = struct.unpack('>b', bytes([data_bytes[14]]))[0] << 8  # qz
  
    return psd

def get_sensor_number_from_mac(mac_address):
    """Find sensor number from MAC address"""
    for sensor_num, mac in sensor_macAdress.items():
        if mac and mac.lower() == mac_address.lower():
            return sensor_num
    return None

if __name__ == "__main__":
    print("uMyo Shared Configuration Module")
    print(f"Features: {list(get_feature_mapping().values())}")