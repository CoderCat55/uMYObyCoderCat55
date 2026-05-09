#!/usr/bin/env python3
"""
uMyo sEMG Sensor BLE Data Capture for Raspberry Pi
Captures and parses battery level, IMU, and sEMG data from uMyo sensor
"""

import asyncio
import struct
import time
import logging
from dataclasses import dataclass
from typing import Optional, Callable, Dict, Any
from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@dataclass
class UMyoData:
    """Data structure for uMyo sensor readings"""
    timestamp: float
    device_address: str
    battery_level: Optional[int] = None
    roll: Optional[float] = None
    pitch: Optional[float] = None
    yaw: Optional[float] = None
    emg_value: Optional[float] = None
    emg_channel_1: Optional[int] = None
    emg_channel_2: Optional[int] = None
    sequence_id: Optional[int] = None
    imu_x: Optional[int] = None
    imu_y: Optional[int] = None
    imu_z_or_timestamp: Optional[int] = None
    manufacturer_id: Optional[int] = None
    packet_count: Optional[int] = None
    spectrum_bin1: Optional[float] = None
    spectrum_bin2: Optional[float] = None
    spectrum_bin3: Optional[float] = None
    spectrum_bin4: Optional[float] = None
    rssi: Optional[int] = None
    raw_data: Optional[bytes] = None

class UMyoParser:
    """Parser for uMyo BLE advertisement data"""
    
    # Common uMyo identifiers - updated for uMyo v2
    UMYO_DEVICE_NAMES = ["uMyo", "UMYO", "uMyo_", "uMyo v2"]
    # uMyo v2 uses multiple manufacturer IDs in range ~48000-50000
    UMYO_MANUFACTURER_ID_RANGE = (48000, 50000)
    
    @staticmethod
    def is_umyo_device(device: BLEDevice, advertisement_data: AdvertisementData) -> bool:
        """Check if the device is a uMyo sensor"""
        # Check device name
        if device.name and any(name in device.name for name in UMyoParser.UMYO_DEVICE_NAMES):
            return True
        
        # Check manufacturer data - uMyo v2 uses multiple IDs in specific range
        if advertisement_data.manufacturer_data:
            for mfg_id in advertisement_data.manufacturer_data.keys():
                if UMyoParser.UMYO_MANUFACTURER_ID_RANGE[0] <= mfg_id <= UMyoParser.UMYO_MANUFACTURER_ID_RANGE[1]:
                    return True
        
        return False
    
    @staticmethod
    def parse_manufacturer_data(data: bytes) -> Dict[str, Any]:
        """
        Parse manufacturer-specific data from uMyo v2
        
        Based on analysis of actual uMyo v2 data:
        - Each packet is 12 bytes long
        - Data format appears to be: [val1][val2][val3][val4][val5][val6]
        - Values are likely 16-bit integers (2 bytes each)
        
        Tentative interpretation:
        Bytes 0-1: Value 1 (possibly EMG or sequence)
        Bytes 2-3: Value 2 (possibly EMG channel 1)
        Bytes 4-5: Value 3 (possibly EMG channel 2) 
        Bytes 6-7: Value 4 (possibly IMU X)
        Bytes 8-9: Value 5 (possibly IMU Y)
        Bytes 10-11: Value 6 (possibly IMU Z or timestamp)
        """
        parsed_data = {}
        
        try:
            if len(data) == 12:  # uMyo v2 uses 12-byte packets
                # Parse as 6 unsigned 16-bit integers (little-endian)
                values = struct.unpack('<6H', data)
                
                # Map to meaningful names (these are educated guesses based on typical sEMG sensors)
                parsed_data.update({
                    'sequence_id': values[0],
                    'emg_channel_1': values[1],
                    'emg_channel_2': values[2], 
                    'imu_x': values[3],
                    'imu_y': values[4],
                    'imu_z_or_timestamp': values[5]
                })
                
                # Try to extract meaningful EMG value (average of channels)
                emg_avg = (values[1] + values[2]) / 2.0
                parsed_data['emg_value'] = emg_avg / 1000.0  # Normalize to 0-65 range
                
                # Simple battery estimation based on signal strength patterns
                # This is a rough estimate - actual battery data might be encoded differently
                if values[0] < 100:
                    parsed_data['battery_level'] = max(20, 100 - values[0])
                
        except struct.error as e:
            logger.warning(f"Error parsing uMyo v2 manufacturer data: {e}")
            # Fallback: try to parse as raw hex values
            if len(data) >= 6:
                parsed_data['raw_value_1'] = int.from_bytes(data[0:2], 'little')
                parsed_data['raw_value_2'] = int.from_bytes(data[2:4], 'little') 
                parsed_data['raw_value_3'] = int.from_bytes(data[4:6], 'little')
            
        return parsed_data
    
    @staticmethod
    def parse_service_data(service_uuid: str, data: bytes) -> Dict[str, Any]:
        """Parse service-specific data if uMyo uses service data format"""
        parsed_data = {}
        
        try:
            # Implement service data parsing based on uMyo specifications
            # This is a placeholder - adjust based on actual service data format
            if len(data) >= 8:
                value1, value2 = struct.unpack('<ff', data[:8])
                parsed_data['service_value1'] = value1
                parsed_data['service_value2'] = value2
                
        except struct.error as e:
            logger.warning(f"Error parsing service data: {e}")
            
        return parsed_data

class UMyoCapture:
    """Main class for capturing uMyo sensor data"""
    
    def __init__(self, data_callback: Optional[Callable[[UMyoData], None]] = None):
        self.data_callback = data_callback
        self.running = False
        self.devices_found = set()
        
    def set_data_callback(self, callback: Callable[[UMyoData], None]):
        """Set callback function to handle received data"""
        self.data_callback = callback
        
    def _detection_callback(self, device: BLEDevice, advertisement_data: AdvertisementData):
        """Handle detected BLE advertisements"""
        if not UMyoParser.is_umyo_device(device, advertisement_data):
            return
            
        # Log new device discovery
        if device.address not in self.devices_found:
            logger.info(f"Found uMyo device: {device.name} ({device.address})")
            self.devices_found.add(device.address)
        
        # Create data structure
        umyo_data = UMyoData(
            timestamp=time.time(),
            device_address=device.address,
            rssi=advertisement_data.rssi if hasattr(advertisement_data, 'rssi') else None
        )
        
        # Parse manufacturer data - uMyo v2 sends multiple packets per advertisement
        if advertisement_data.manufacturer_data:
            all_data = []
            for manufacturer_id, data in advertisement_data.manufacturer_data.items():
                if (UMyoParser.UMYO_MANUFACTURER_ID_RANGE[0] <= manufacturer_id <= 
                    UMyoParser.UMYO_MANUFACTURER_ID_RANGE[1]):
                    parsed = UMyoParser.parse_manufacturer_data(data)
                    parsed['manufacturer_id'] = manufacturer_id  # Track which packet this is
                    all_data.append(parsed)
                    
            # Use data from the first valid packet for main readings
            if all_data:
                umyo_data.__dict__.update(all_data[0])
                umyo_data.raw_data = list(advertisement_data.manufacturer_data.values())[0]
                # Store count of packets received in this advertisement
                umyo_data.packet_count = len(all_data)
        
        # Parse service data
        if advertisement_data.service_data:
            for service_uuid, data in advertisement_data.service_data.items():
                parsed = UMyoParser.parse_service_data(service_uuid, data)
                umyo_data.__dict__.update(parsed)
                if not umyo_data.raw_data:
                    umyo_data.raw_data = data
        
        # Call user callback if provided
        if self.data_callback:
            self.data_callback(umyo_data)
    
    async def start_scanning(self, duration: Optional[float] = None):
        """Start scanning for uMyo devices"""
        logger.info("Starting uMyo BLE scan...")
        self.running = True
        
        scanner = BleakScanner(detection_callback=self._detection_callback)
        
        try:
            await scanner.start()
            
            if duration:
                logger.info(f"Scanning for {duration} seconds...")
                await asyncio.sleep(duration)
            else:
                logger.info("Scanning indefinitely... Press Ctrl+C to stop")
                while self.running:
                    await asyncio.sleep(0.1)
                    
        except KeyboardInterrupt:
            logger.info("Stopping scan...")
        finally:
            await scanner.stop()
            self.running = False
            
    def stop_scanning(self):
        """Stop the scanning process"""
        self.running = False

# Example usage and data handling
def print_data_callback(data: UMyoData):
    """Example callback to print received data"""
    print(f"\n--- uMyo v2 Data ({data.device_address}) ---")
    print(f"Timestamp: {data.timestamp:.3f}")
    print(f"RSSI: {data.rssi} dBm")
    
    if data.packet_count:
        print(f"Packets in this advertisement: {data.packet_count}")
    
    if data.manufacturer_id:
        print(f"Manufacturer ID: {data.manufacturer_id}")
    
    # Always show the parsed data if we have raw data
    if data.raw_data and len(data.raw_data) == 12:
        values = struct.unpack('<6H', data.raw_data)
        print(f"Raw Data: {data.raw_data.hex()}")
        print(f"Raw Values: {values}")
        print(f"Parsed Data:")
        print(f"  Sequence ID: {values[0]}")
        print(f"  EMG Channel 1: {values[1]}")
        print(f"  EMG Channel 2: {values[2]}")
        print(f"  EMG Average: {(values[1] + values[2]) / 2:.1f}")
        print(f"  IMU/Sensor X: {values[3]}")
        print(f"  IMU/Sensor Y: {values[4]}")
        print(f"  IMU/Sensor Z: {values[5]}")
        
        # Show estimated battery (if first value is low, might indicate battery)
        if values[0] < 100:
            battery_est = max(20, 100 - values[0])
            print(f"  Battery (estimated): {battery_est}%")
    
    # Also show the stored parsed values (for verification)
    if data.sequence_id is not None:
        print(f"Stored Sequence ID: {data.sequence_id}")
    if data.emg_channel_1 is not None:
        print(f"Stored EMG Ch1: {data.emg_channel_1}")
    if data.emg_channel_2 is not None:
        print(f"Stored EMG Ch2: {data.emg_channel_2}")
    if data.emg_value is not None:
        print(f"Stored EMG Average: {data.emg_value:.4f}")
    if data.imu_x is not None:
        print(f"Stored IMU X: {data.imu_x}")
    if data.imu_y is not None:
        print(f"Stored IMU Y: {data.imu_y}")
    if data.imu_z_or_timestamp is not None:
        print(f"Stored IMU Z: {data.imu_z_or_timestamp}")

class DataLogger:
    """Log uMyo data to file"""
    
    def __init__(self, filename: str):
        self.filename = filename
        self.file = None
        
    def __enter__(self):
        self.file = open(self.filename, 'w')
        # Write CSV header
        self.file.write("timestamp,device_address,battery_level,emg_value,"
                       "emg_channel_1,emg_channel_2,sequence_id,imu_x,imu_y,"
                       "imu_z_or_timestamp,manufacturer_id,packet_count,rssi\n")
        return self
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.file:
            self.file.close()
            
    def log_data(self, data: UMyoData):
        """Log data to CSV file"""
        if not self.file:
            return
            
        self.file.write(f"{data.timestamp},{data.device_address},"
                       f"{data.battery_level},{data.emg_value},"
                       f"{data.emg_channel_1},{data.emg_channel_2},{data.sequence_id},"
                       f"{data.imu_x},{data.imu_y},{data.imu_z_or_timestamp},"
                       f"{data.manufacturer_id},{data.packet_count},{data.rssi}\n")
        self.file.flush()

async def main():
    """Main function to run uMyo capture"""
    
    # Option 1: Simple data printing
    capture = UMyoCapture(data_callback=print_data_callback)
    
    # Option 2: Data logging to file
    # with DataLogger("umyo_data.csv") as logger:
    #     capture = UMyoCapture(data_callback=logger.log_data)
    #     await capture.start_scanning()
    
    # Start scanning
    try:
        await capture.start_scanning()  # Scan indefinitely
        # await capture.start_scanning(duration=30)  # Scan for 30 seconds
    except KeyboardInterrupt:
        logger.info("Scan interrupted by user")

if __name__ == "__main__":
    # Check if bleak is installed
    try:
        import bleak
    except ImportError:
        print("Error: 'bleak' library not found. Install it with:")
        print("pip install bleak")
        exit(1)
    
    # Run the main function
    asyncio.run(main())