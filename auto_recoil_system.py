#!/usr/bin/env python3
"""
Automatic Recoil System
Automaticky nastavuje recoil patterns na ESP32 na základe detected weapon/attachments
"""

import serial
import time
import threading
from typing import Optional, Dict, List
from weapon_recognition import WeaponRecognition, WeaponInfo, AttachmentInfo

class AutoRecoilSystem:
    def __init__(self, weapon_recognition: WeaponRecognition, serial_connection: Optional[serial.Serial] = None):
        """
        Inicializácia auto recoil systému
        
        Args:
            weapon_recognition: WeaponRecognition objekt
            serial_connection: Serial pripojenie na ESP32
        """
        self.weapon_recognition = weapon_recognition
        self.serial_connection = serial_connection
        
        # Current state
        self.current_weapon_id = -1
        self.current_attachment_id = -1
        self.last_update_time = 0
        self.update_cooldown = 2.0  # 2 sekundy medzi updates
        
        # Threading
        self.running = False
        self.update_thread = None
        
        # Weapon ID mapping (z tvojho Arduino kódu)
        self.weapon_id_mapping = {
            "AK-47": 0,
            "MP5A4": 1,
            "Custom SMG": 2,
            "LR-300": 3,
            "Thompson": 4,
            "HMLMG": 5,
            "M249": 6,
            "Semi Auto Rifle": 7,
            "Revolver": 8,
            "Semi Pistol": 9,
            "M92": 10,
            "M39": 11,
        }
        
        # Attachment ID mapping (must match Arduino attachments array)
        self.attachment_id_mapping = {
            "No Attachment": 0,
            "Muzzle Boost": 1,
            "Muzzle Brake": 2,
            "Silencer": 3,
            "Gas Overload": 4,
            "Laser Sight": 5,
            "Iron Sight": 6,
            "Holosight": 7,
            "8x Scope": 8,
            "Laser+Holo": 9,
        }
        
        print("🎯 Auto Recoil System initialized")
    
    def set_serial_connection(self, serial_connection: serial.Serial):
        """Nastaví serial pripojenie"""
        self.serial_connection = serial_connection
        print("📡 Serial connection set for auto recoil")
    
    def send_weapon_config(self, weapon_id: int, attachment_id: int) -> bool:
        """
        Pošle weapon config na ESP32
        
        Args:
            weapon_id: ID weapon (0-11)
            attachment_id: ID attachment (0-11)
            
        Returns:
            True ak úspešné
        """
        if not self.serial_connection:
            print("❌ No serial connection available")
            return False
        
        try:
            # Pošli weapon command
            weapon_cmd = f"weapon_{weapon_id}\n"
            self.serial_connection.write(weapon_cmd.encode())
            self.serial_connection.flush()
            time.sleep(0.1)
            
            # Pošli attachment command (Arduino expects "att_" not "attachment_")
            attachment_cmd = f"att_{attachment_id}\n"
            self.serial_connection.write(attachment_cmd.encode())
            self.serial_connection.flush()
            time.sleep(0.1)
            
            print(f"📡 Sent to ESP32: Weapon={weapon_id}, Attachment={attachment_id}")
            
            # Čítaj odpoveď
            response_lines = []
            for _ in range(3):  # Max 3 odpovede
                if self.serial_connection.in_waiting:
                    response = self.serial_connection.readline().decode().strip()
                    if response:
                        response_lines.append(response)
                        print(f"🤖 ESP32 response: {response}")
                time.sleep(0.05)
            
            return True
            
        except Exception as e:
            print(f"❌ Failed to send weapon config: {e}")
            return False
    
    def get_weapon_id(self, weapon_name: str) -> int:
        """Vráti weapon ID pre Arduino"""
        if weapon_name in self.weapon_id_mapping:
            weapon_id = self.weapon_id_mapping[weapon_name]
            print(f"🔫 Weapon mapping: '{weapon_name}' -> ID {weapon_id}")
            return weapon_id
        else:
            print(f"❌ Unknown weapon: '{weapon_name}'. Available: {list(self.weapon_id_mapping.keys())}")
            return -1

    def get_attachment_id(self, attachment_name: str) -> int:
        """Vráti attachment ID pre Arduino"""
        if attachment_name in self.attachment_id_mapping:
            attachment_id = self.attachment_id_mapping[attachment_name]
            print(f"🔧 Attachment mapping: '{attachment_name}' -> ID {attachment_id}")
            return attachment_id
        else:
            print(f"❌ Unknown attachment: '{attachment_name}'. Available: {list(self.attachment_id_mapping.keys())}")
            return -1
    
    def get_primary_attachment(self, attachments: List[AttachmentInfo]) -> AttachmentInfo:
        """
        Vráti primary attachment (najvyššia priorita)
        
        Args:
            attachments: List všetkých attachments
            
        Returns:
            Primary attachment
        """
        if not attachments:
            # Default no attachment
            return AttachmentInfo(
                name="No Attachment",
                attachment_id=0,
                type="None",
                rpm_multiplier=1.0
            )
        
        # Priority: Muzzle > Sight > Underbarrel
        priority_order = ["Muzzle", "Sight", "Underbarrel"]
        
        for att_type in priority_order:
            for attachment in attachments:
                if attachment.type == att_type:
                    return attachment
        
        # Fallback na prvý attachment
        return attachments[0]
    
    def update_recoil_config(self):
        """Aktualizuje recoil config na základe detected weapon/attachments"""
        current_time = time.time()

        # Cooldown check
        if current_time - self.last_update_time < self.update_cooldown:
            return

        # Získaj current weapon a attachments
        weapon = self.weapon_recognition.get_current_weapon()
        attachments = self.weapon_recognition.get_current_attachments()

        if not weapon:
            # Debug: Show that no weapon was detected
            if current_time - self.last_update_time > 5.0:  # Only log every 5 seconds
                print("🔍 No weapon detected in current frame")
                self.last_update_time = current_time
            return

        # Check confidence threshold (lowered for beta testing)
        if weapon.confidence < 0.25:
            print(f"🔍 Detected {weapon.name} but confidence too low: {weapon.confidence:.2f}")
            return

        # Získaj IDs
        weapon_id = self.get_weapon_id(weapon.name)
        if weapon_id == -1:
            return  # Unknown weapon

        # Handle attachments
        attachment_id = 0  # Default no attachment
        attachment_name = "No Attachment"

        if attachments:
            primary_attachment = self.get_primary_attachment(attachments)
            if primary_attachment and primary_attachment.confidence > 0.3:
                attachment_id = self.get_attachment_id(primary_attachment.name)
                if attachment_id != -1:
                    attachment_name = primary_attachment.name

        # Check či sa zmenilo
        if weapon_id == self.current_weapon_id and attachment_id == self.current_attachment_id:
            return  # Žiadna zmena

        # Pošli nový config
        print(f"🔄 Auto-detected change: {weapon.name} (conf: {weapon.confidence:.2f}) + {attachment_name}")

        if self.send_weapon_config(weapon_id, attachment_id):
            self.current_weapon_id = weapon_id
            self.current_attachment_id = attachment_id
            self.last_update_time = current_time

            print(f"✅ Auto-configured: {weapon.name} + {attachment_name}")
        else:
            print(f"❌ Failed to configure: {weapon.name} + {attachment_name}")
    
    def start_auto_update(self):
        """Spustí automatické updates"""
        if self.running:
            return
        
        self.running = True
        self.update_thread = threading.Thread(target=self._update_loop, daemon=True)
        self.update_thread.start()
        print("🔄 Auto recoil updates started")
    
    def stop_auto_update(self):
        """Zastaví automatické updates"""
        self.running = False
        if self.update_thread:
            self.update_thread.join()
        print("⏹️ Auto recoil updates stopped")
    
    def _update_loop(self):
        """Hlavný update loop"""
        while self.running:
            try:
                self.update_recoil_config()
                time.sleep(1.0)  # Check každú sekundu
                
            except Exception as e:
                print(f"❌ Auto recoil update error: {e}")
                time.sleep(2.0)
    
    def manual_set_weapon(self, weapon_name: str, attachment_name: str = "No Attachment") -> bool:
        """
        Manuálne nastavenie weapon/attachment

        Args:
            weapon_name: Názov weapon
            attachment_name: Názov attachment

        Returns:
            True ak úspešné
        """
        weapon_id = self.get_weapon_id(weapon_name)
        attachment_id = self.get_attachment_id(attachment_name)

        if weapon_id == -1:
            print(f"❌ Unknown weapon: {weapon_name}")
            return False

        if attachment_id == -1:
            print(f"❌ Unknown attachment: {attachment_name}")
            return False

        if self.send_weapon_config(weapon_id, attachment_id):
            self.current_weapon_id = weapon_id
            self.current_attachment_id = attachment_id
            print(f"🎯 Manually set: {weapon_name} + {attachment_name}")
            return True
        else:
            print(f"❌ Failed to set: {weapon_name} + {attachment_name}")
            return False
    
    def get_current_config(self) -> Dict:
        """Vráti aktuálnu konfiguráciu"""
        weapon_name = "Unknown"
        attachment_name = "Unknown"
        
        # Nájdi názvy podľa ID
        for name, wid in self.weapon_id_mapping.items():
            if wid == self.current_weapon_id:
                weapon_name = name
                break
        
        for name, aid in self.attachment_id_mapping.items():
            if aid == self.current_attachment_id:
                attachment_name = name
                break
        
        return {
            "weapon_id": self.current_weapon_id,
            "weapon_name": weapon_name,
            "attachment_id": self.current_attachment_id,
            "attachment_name": attachment_name
        }
    
    def test_all_weapons(self):
        """Test všetkých weapon configurations"""
        print("🧪 Testing all weapon configurations...")
        
        for weapon_name, weapon_id in self.weapon_id_mapping.items():
            for attachment_name, attachment_id in self.attachment_id_mapping.items():
                print(f"Testing: {weapon_name} + {attachment_name}")
                
                if self.send_weapon_config(weapon_id, attachment_id):
                    print(f"✅ Success: {weapon_name} + {attachment_name}")
                else:
                    print(f"❌ Failed: {weapon_name} + {attachment_name}")
                
                time.sleep(1)  # Delay medzi testami
        
        print("🧪 Weapon configuration test completed")

# Test funkcia
def test_auto_recoil_system():
    """Test auto recoil systému"""
    print("🧪 Testing auto recoil system...")
    
    from screen_capture import ScreenCapture
    import serial
    
    # Inicializuj komponenty
    screen_capture = ScreenCapture(monitor_index=1, target_fps=30)
    weapon_recognition = WeaponRecognition(screen_capture)
    
    # Skús pripojiť ESP32
    try:
        ser = serial.Serial('COM5', 115200, timeout=1)
        time.sleep(2)
        print("✅ ESP32 connected")
    except:
        print("❌ ESP32 not connected - using mock")
        ser = None
    
    # Inicializuj auto recoil system
    auto_recoil = AutoRecoilSystem(weapon_recognition, ser)
    
    # Test manual set
    auto_recoil.manual_set_weapon("AK-47", "Compensator")
    time.sleep(2)
    
    auto_recoil.manual_set_weapon("MP5A4", "Holosight")
    time.sleep(2)
    
    # Test current config
    config = auto_recoil.get_current_config()
    print(f"Current config: {config}")
    
    # Start auto updates
    weapon_recognition.start_continuous_recognition()
    auto_recoil.start_auto_update()
    
    try:
        print("🔄 Running auto recoil for 30 seconds...")
        time.sleep(30)
    finally:
        auto_recoil.stop_auto_update()
        weapon_recognition.stop_continuous_recognition()
        if ser:
            ser.close()

if __name__ == "__main__":
    test_auto_recoil_system()
