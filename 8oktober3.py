import asyncio
import struct
from bleak import BleakScanner
import pandas as pd
from datetime import datetime

# Store all parsed data for later analysis
parsed_data_log = []

def parse_umyo_manufacturer_data(raw_bytes):
    """
    Parse uMyo sensor manufacturer data (13 bytes).
    
    Structure:
    - Bytes 0-1: Spectral bin 1 (uint16, little-endian)
    - Bytes 2-3: Spectral bin 2 (uint16, little-endian)
    - Bytes 4-5: Spectral bin 3 (uint16, little-endian)
    - Bytes 6-7: Spectral bin 4 (uint16, little-endian)
    - Bytes 8-12: Quaternion data (5 bytes)
    
    Returns:
        dict with parsed values or None if invalid
    """
    if len(raw_bytes) != 13:
        return None
    
    try:
        # Parse spectral bins (little-endian uint16)
        bin1 = struct.unpack('<H', raw_bytes[0:2])[0]
        bin2 = struct.unpack('<H', raw_bytes[2:4])[0]
        bin3 = struct.unpack('<H', raw_bytes[4:6])[0]
        bin4 = struct.unpack('<H', raw_bytes[6:8])[0]
        
        # Parse quaternion data (5 bytes)
        quat = list(raw_bytes[8:13])
        
        return {
            'spectral_bin_1': bin1,
            'spectral_bin_2': bin2,
            'spectral_bin_3': bin3,
            'spectral_bin_4': bin4,
            'quaternion_0': quat[0],
            'quaternion_1': quat[1],
            'quaternion_2': quat[2],
            'quaternion_3': quat[3],
            'quaternion_4': quat[4],
            'raw_hex': raw_bytes.hex()
        }
    except Exception as e:
        print(f"Error parsing data: {e}")
        return None


def detection_callback(device, advertisement_data):
    """Callback function for BLE device detection with parsing."""
    
    # Look for any device that might be uMyo
    if device.name and ("umyo" in device.name.lower() or "myo" in device.name.lower()):
        print(f"\n=== DEVICE FOUND ===")
        print(f"Name: {device.name}")
        print(f"Address: {device.address}")
        print(f"RSSI: {advertisement_data.rssi}")
        print(f"Manufacturer Data: {advertisement_data.manufacturer_data}")
        print(f"Service Data: {advertisement_data.service_data}")
        print(f"Service UUIDs: {advertisement_data.service_uuids}")
        print(f"Local Name: {advertisement_data.local_name}")
        
        # Parse manufacturer data if available
        if advertisement_data.manufacturer_data:
            for mfg_id, data in advertisement_data.manufacturer_data.items():
                parsed = parse_umyo_manufacturer_data(data)
                if parsed:
                    print(f"\n  📊 PARSED DATA (Manufacturer ID: {mfg_id}):")
                    print(f"     Spectral Bins: [{parsed['spectral_bin_1']}, {parsed['spectral_bin_2']}, "
                          f"{parsed['spectral_bin_3']}, {parsed['spectral_bin_4']}]")
                    print(f"     Quaternion: [{parsed['quaternion_0']}, {parsed['quaternion_1']}, "
                          f"{parsed['quaternion_2']}, {parsed['quaternion_3']}, {parsed['quaternion_4']}]")
                    
                    # Log for later analysis
                    parsed_data_log.append({
                        'timestamp': datetime.now(),
                        'device_name': device.name,
                        'device_address': device.address,
                        'rssi': advertisement_data.rssi,
                        'manufacturer_id': mfg_id,
                        **parsed
                    })
        
        print("=" * 50)
    
    # Also check your specific device address
    elif device.address == "D7:69:C5:F9:66:D4":
        print(f"\n=== YOUR UMYO DEVICE ===")
        print(f"Name: {device.name}")
        print(f"Address: {device.address}")
        print(f"RSSI: {advertisement_data.rssi}")
        
        if advertisement_data.manufacturer_data:
            print("Manufacturer Data:")
            for mfg_id, data in advertisement_data.manufacturer_data.items():
                print(f"  ID: {mfg_id} (0x{mfg_id:04X})")
                print(f"  Data: {data.hex()}")
                print(f"  Length: {len(data)} bytes")
                
                # Parse the data
                parsed = parse_umyo_manufacturer_data(data)
                if parsed:
                    print(f"\n  📊 PARSED DATA:")
                    print(f"     Spectral Bins:")
                    print(f"       Bin 1: {parsed['spectral_bin_1']}")
                    print(f"       Bin 2: {parsed['spectral_bin_2']}")
                    print(f"       Bin 3: {parsed['spectral_bin_3']}")
                    print(f"       Bin 4: {parsed['spectral_bin_4']}")
                    print(f"     Quaternion:")
                    print(f"       Bytes: [{parsed['quaternion_0']}, {parsed['quaternion_1']}, "
                          f"{parsed['quaternion_2']}, {parsed['quaternion_3']}, {parsed['quaternion_4']}]")
                    
                    # Log for later analysis
                    parsed_data_log.append({
                        'timestamp': datetime.now(),
                        'device_name': device.name,
                        'device_address': device.address,
                        'rssi': advertisement_data.rssi,
                        'manufacturer_id': mfg_id,
                        **parsed
                    })
                else:
                    print(f"  ⚠️  Could not parse data (expected 13 bytes, got {len(data)})")
                
        if advertisement_data.service_data:
            print("\nService Data:")
            for service_uuid, data in advertisement_data.service_data.items():
                print(f"  UUID: {service_uuid}")
                print(f"  Data: {data.hex()}")
                print(f"  Length: {len(data)} bytes")
                
        if advertisement_data.service_uuids:
            print(f"Service UUIDs: {advertisement_data.service_uuids}")
            
        print("=" * 50)


def save_logged_data():
    """Save all logged data to CSV file."""
    if parsed_data_log:
        df = pd.DataFrame(parsed_data_log)
        filename = f"umyo_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        df.to_csv(filename, index=False)
        print(f"\n✅ Saved {len(parsed_data_log)} records to {filename}")
        
        # Print summary statistics
        print("\n📈 SUMMARY STATISTICS:")
        print(f"Total packets captured: {len(df)}")
        print(f"Unique devices: {df['device_address'].nunique()}")
        print(f"\nSpectral Bins Statistics:")
        print(df[['spectral_bin_1', 'spectral_bin_2', 'spectral_bin_3', 'spectral_bin_4']].describe())
        print(f"\nQuaternion Statistics:")
        print(df[['quaternion_0', 'quaternion_1', 'quaternion_2', 'quaternion_3', 'quaternion_4']].describe())
    else:
        print("\n⚠️  No data was logged")


async def main():
    print("=" * 60)
    print("uMyo BLE Scanner with Real-Time Data Parsing")
    print("=" * 60)
    print("\n🔍 Scanning for uMyo devices...")
    print("📊 Parsing manufacturer data in real-time")
    print("💾 All data will be saved to CSV on exit")
    print("\nPress Ctrl+C to stop and save data\n")
    
    scanner = BleakScanner(detection_callback=detection_callback)
    await scanner.start()
    
    try:
        while True:
            await asyncio.sleep(0.1)
    except KeyboardInterrupt:
        print("\n\n🛑 Stopping scan...")
    finally:
        await scanner.stop()
        save_logged_data()
        print("\n✅ Scan complete!")


if __name__ == "__main__":
    asyncio.run(main())