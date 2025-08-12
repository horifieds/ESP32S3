#!/usr/bin/env python3
"""
Weapon Recognition System pre Rust
Rozpoznáva weapons a attachments z obrazovky a automaticky nastavuje recoil
"""

import cv2
import numpy as np
import time
import threading
from typing import Dict, List, Tuple, Optional
import json
from dataclasses import dataclass

@dataclass
class WeaponInfo:
    """Informácie o weapon"""
    name: str
    weapon_id: int
    bullets: int
    rpm: int
    recoil_pattern: str
    confidence: float = 0.0

@dataclass
class AttachmentInfo:
    """Informácie o attachment"""
    name: str
    attachment_id: int
    type: str  # Muzzle, Sight, Underbarrel
    rpm_multiplier: float
    confidence: float = 0.0

class WeaponRecognition:
    def __init__(self, screen_capture=None):
        """
        Inicializácia weapon recognition systému
        
        Args:
            screen_capture: ScreenCapture objekt pre získanie frames
        """
        self.screen_capture = screen_capture
        
        # Weapon templates a data
        self.weapon_templates = {}
        self.attachment_templates = {}
        self.weapon_data = self.load_weapon_data()
        self.attachment_data = self.load_attachment_data()

        # Load templates (create basic ones if not available)
        self.load_weapon_templates()
        self.load_attachment_templates()
        
        # Current state
        self.current_weapon = None
        self.current_attachments = []
        self.last_detection_time = 0
        self.detection_cooldown = 1.0  # 1 sekunda medzi detekciami
        
        # Threading
        self.running = False
        self.recognition_thread = None
        self.detection_lock = threading.Lock()
        
        # UI regions (calibrated from ui_regions.json)
        self.load_ui_regions()

        # Fallback regions if calibration file not found
        if not hasattr(self, 'hotbar_region'):
            self.hotbar_region = (870, 1293, 779, 100)  # x, y, width, height
            self.inventory_region = (870, 727, 774, 555)
            self.weapon_info_region = (870, 133, 783, 584)
        
        # Detection thresholds
        self.weapon_threshold = 0.7
        self.attachment_threshold = 0.6
        
        print("🔫 Weapon Recognition System initialized")

    def load_ui_regions(self):
        """Načíta UI regions z calibration súboru"""
        try:
            import json
            with open('ui_regions.json', 'r') as f:
                regions = json.load(f)

            # Extract regions
            hotbar = regions['hotbar']
            inventory = regions['inventory']
            weapon_info = regions['weapon_info']

            self.hotbar_region = (hotbar['x'], hotbar['y'], hotbar['w'], hotbar['h'])
            self.inventory_region = (inventory['x'], inventory['y'], inventory['w'], inventory['h'])
            self.weapon_info_region = (weapon_info['x'], weapon_info['y'], weapon_info['w'], weapon_info['h'])

            print(f"✅ Loaded calibrated UI regions:")
            print(f"   Hotbar: {self.hotbar_region}")
            print(f"   Inventory: {self.inventory_region}")
            print(f"   Weapon Info: {self.weapon_info_region}")

        except Exception as e:
            print(f"⚠️ Could not load UI regions: {e}")
            print("   Using default regions")

    def load_weapon_templates(self):
        """Načíta weapon templates (vytvorí základné ak neexistujú)"""
        try:
            # Pre teraz vytvoríme základné templates
            # V reálnej implementácii by sme načítali z súborov

            # Vytvor základné templates pre testing
            for weapon_id in range(12):  # 0-11 weapons
                # Vytvor jednoduchý template (placeholder)
                template = np.zeros((32, 64, 3), dtype=np.uint8)
                template[:] = (50 + weapon_id * 15, 100, 150)  # Rôzne farby pre každý weapon
                self.weapon_templates[weapon_id] = template

            print(f"🔫 Loaded {len(self.weapon_templates)} weapon templates")

        except Exception as e:
            print(f"❌ Failed to load weapon templates: {e}")

    def load_attachment_templates(self):
        """Načíta attachment templates"""
        try:
            # Vytvor základné attachment templates
            for att_id in range(10):  # 0-9 attachments
                template = np.zeros((24, 24, 3), dtype=np.uint8)
                template[:] = (100, 50 + att_id * 20, 200)  # Rôzne farby
                self.attachment_templates[att_id] = template

            print(f"🔧 Loaded {len(self.attachment_templates)} attachment templates")

        except Exception as e:
            print(f"❌ Failed to load attachment templates: {e}")

    def load_weapon_data(self) -> Dict:
        """Načíta weapon data"""
        return {
            0: {"name": "AK-47", "bullets": 30, "rpm": 450, "pattern": "ak47"},
            1: {"name": "MP5A4", "bullets": 30, "rpm": 600, "pattern": "mp5"},
            2: {"name": "Custom SMG", "bullets": 23, "rpm": 667, "pattern": "custom_smg"},
            3: {"name": "LR-300", "bullets": 29, "rpm": 500, "pattern": "lr300"},
            4: {"name": "Thompson", "bullets": 20, "rpm": 667, "pattern": "thompson"},
            5: {"name": "HMLMG", "bullets": 60, "rpm": 600, "pattern": "hmlmg"},
            6: {"name": "M249", "bullets": 95, "rpm": 600, "pattern": "m249"},
            7: {"name": "Semi Auto Rifle", "bullets": 1, "rpm": 343, "pattern": "semi_auto"},
            8: {"name": "Revolver", "bullets": 1, "rpm": 343, "pattern": "revolver"},
            9: {"name": "Semi Pistol", "bullets": 1, "rpm": 400, "pattern": "semi_pistol"},
            10: {"name": "M92", "bullets": 1, "rpm": 400, "pattern": "m92"},
            11: {"name": "M39", "bullets": 1, "rpm": 343, "pattern": "m39"},
        }
    
    def load_attachment_data(self) -> Dict:
        """Načíta attachment data"""
        return {
            0: {"name": "No Attachment", "type": "None", "rpm_mult": 1.0},
            1: {"name": "Compensator", "type": "Muzzle", "rpm_mult": 1.0},
            2: {"name": "Muzzle Brake", "type": "Muzzle", "rpm_mult": 1.0},
            3: {"name": "Silencer", "type": "Muzzle", "rpm_mult": 0.9},
            4: {"name": "Holosight", "type": "Sight", "rpm_mult": 1.0},
            5: {"name": "Red Dot Sight", "type": "Sight", "rpm_mult": 1.0},
            6: {"name": "Simple Sight", "type": "Sight", "rpm_mult": 1.0},
            7: {"name": "8x Scope", "type": "Sight", "rpm_mult": 1.0},
            8: {"name": "16x Scope", "type": "Sight", "rpm_mult": 1.0},
            9: {"name": "Laser Sight", "type": "Underbarrel", "rpm_mult": 1.0},
            10: {"name": "Tactical Glove", "type": "Underbarrel", "rpm_mult": 1.1},
            11: {"name": "Weapon Flashlight", "type": "Underbarrel", "rpm_mult": 1.0},
        }
    
    def load_weapon_templates(self):
        """Načíta weapon templates pre template matching"""
        # Tu by sme načítali obrázky weapons z templates/
        # Pre teraz použijeme text-based detection
        pass
    
    def detect_weapon_from_ui(self, frame: np.ndarray) -> Optional[WeaponInfo]:
        """
        Detekuje weapon z UI (hotbar, inventory)
        
        Args:
            frame: Screenshot frame
            
        Returns:
            WeaponInfo alebo None
        """
        try:
            # Extract hotbar region
            x, y, w, h = self.hotbar_region
            hotbar = frame[y:y+h, x:x+w]
            
            # Convert to grayscale for text detection
            gray = cv2.cvtColor(hotbar, cv2.COLOR_BGR2GRAY)
            
            # OCR-based weapon detection (jednoduchá verzia)
            detected_weapon = self.detect_weapon_by_text(gray)
            
            if detected_weapon:
                return detected_weapon
            
            # Template matching fallback
            detected_weapon = self.detect_weapon_by_template(hotbar)
            
            return detected_weapon
            
        except Exception as e:
            print(f"❌ Weapon detection error: {e}")
            return None
    
    def detect_weapon_by_text(self, region: np.ndarray) -> Optional[WeaponInfo]:
        """Detekuje weapon pomocou color/shape analysis"""
        try:
            if region is None or region.size == 0:
                return None

            # Convert to different color spaces for analysis
            if len(region.shape) == 3:
                gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
                hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
            else:
                gray = region
                hsv = None

            # Look for weapon-like shapes and colors
            # Rust weapons have distinctive UI elements

            # Find contours (weapon outlines)
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            if not contours:
                return None

            # Analyze largest contour (likely the weapon)
            largest_contour = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(largest_contour)

            if area < 100:  # Too small to be a weapon
                return None

            # Get bounding rectangle
            x, y, w, h = cv2.boundingRect(largest_contour)
            aspect_ratio = w / h if h > 0 else 0

            # Weapon classification based on aspect ratio and size
            weapon_id = None
            confidence = 0.3  # Base confidence for shape analysis

            if aspect_ratio > 3.0:  # Long weapons (rifles, LMGs)
                if area > 2000:
                    weapon_id = 6  # M249 (large)
                    confidence = 0.4
                elif area > 1500:
                    weapon_id = 5  # HMLMG
                    confidence = 0.4
                elif aspect_ratio > 4.0:
                    weapon_id = 3  # LR-300 (very long)
                    confidence = 0.4
                else:
                    weapon_id = 0  # AK-47 (default rifle)
                    confidence = 0.3
            elif 2.0 < aspect_ratio <= 3.0:  # SMGs
                if area > 1200:
                    weapon_id = 1  # MP5A4
                    confidence = 0.4
                else:
                    weapon_id = 2  # Custom SMG
                    confidence = 0.3
            elif 1.5 < aspect_ratio <= 2.0:  # Pistols/short weapons
                weapon_id = 9  # Semi Pistol
                confidence = 0.3
            else:
                # Default to AK-47 if unsure
                weapon_id = 0
                confidence = 0.2

            if weapon_id is not None and weapon_id in self.weapon_data:
                weapon_data = self.weapon_data[weapon_id]
                return WeaponInfo(
                    name=weapon_data["name"],
                    weapon_id=weapon_id,
                    bullets=weapon_data["bullets"],
                    rpm=weapon_data["rpm"],
                    recoil_pattern=weapon_data["pattern"],
                    confidence=confidence
                )

        except Exception as e:
            print(f"❌ Weapon detection error: {e}")

        return None
    
    def detect_weapon_by_template(self, region: np.ndarray) -> Optional[WeaponInfo]:
        """Detekuje weapon pomocou template matching"""
        best_match = None
        best_confidence = 0
        
        for weapon_id, template in self.weapon_templates.items():
            # Template matching
            result = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, _ = cv2.minMaxLoc(result)
            
            if max_val > best_confidence and max_val > self.weapon_threshold:
                best_confidence = max_val
                weapon_data = self.weapon_data[weapon_id]
                best_match = WeaponInfo(
                    name=weapon_data["name"],
                    weapon_id=weapon_id,
                    bullets=weapon_data["bullets"],
                    rpm=weapon_data["rpm"],
                    recoil_pattern=weapon_data["pattern"],
                    confidence=max_val
                )
        
        return best_match
    
    def detect_attachments_from_ui(self, frame: np.ndarray) -> List[AttachmentInfo]:
        """
        Detekuje attachments z UI
        
        Args:
            frame: Screenshot frame
            
        Returns:
            List AttachmentInfo
        """
        attachments = []
        
        try:
            # Extract weapon info region
            x, y, w, h = self.weapon_info_region
            weapon_info = frame[y:y+h, x:x+w]
            
            # Detect attachments by template matching
            for att_id, template in self.attachment_templates.items():
                result = cv2.matchTemplate(weapon_info, template, cv2.TM_CCOEFF_NORMED)
                _, max_val, _, _ = cv2.minMaxLoc(result)
                
                if max_val > self.attachment_threshold:
                    att_data = self.attachment_data[att_id]
                    attachment = AttachmentInfo(
                        name=att_data["name"],
                        attachment_id=att_id,
                        type=att_data["type"],
                        rpm_multiplier=att_data["rpm_mult"],
                        confidence=max_val
                    )
                    attachments.append(attachment)
            
        except Exception as e:
            print(f"❌ Attachment detection error: {e}")
        
        return attachments
    
    def detect_weapon_and_attachments(self, frame: np.ndarray) -> Tuple[Optional[WeaponInfo], List[AttachmentInfo]]:
        """
        Detekuje weapon a attachments z jedného frame
        
        Args:
            frame: Screenshot frame
            
        Returns:
            (WeaponInfo, List[AttachmentInfo])
        """
        weapon = self.detect_weapon_from_ui(frame)
        attachments = self.detect_attachments_from_ui(frame)
        
        return weapon, attachments
    
    def start_continuous_recognition(self):
        """Spustí continuous weapon recognition"""
        if self.running:
            return
        
        if not self.screen_capture:
            print("❌ Screen capture not available")
            return
        
        self.running = True
        self.recognition_thread = threading.Thread(target=self._recognition_loop, daemon=True)
        self.recognition_thread.start()
        print("🔫 Continuous weapon recognition started")
    
    def stop_continuous_recognition(self):
        """Zastaví continuous weapon recognition"""
        self.running = False
        if self.recognition_thread:
            self.recognition_thread.join()
        print("⏹️ Continuous weapon recognition stopped")
    
    def _recognition_loop(self):
        """Hlavný recognition loop"""
        while self.running:
            try:
                current_time = time.time()
                
                # Cooldown medzi detekciami
                if current_time - self.last_detection_time < self.detection_cooldown:
                    time.sleep(0.1)
                    continue
                
                # Získaj frame
                if self.screen_capture:
                    frame = self.screen_capture.capture_frame(use_roi=False)
                    if frame is not None:
                        weapon, attachments = self.detect_weapon_and_attachments(frame)
                        
                        with self.detection_lock:
                            if weapon and weapon != self.current_weapon:
                                self.current_weapon = weapon
                                print(f"🔫 Weapon detected: {weapon.name} (confidence: {weapon.confidence:.2f})")
                            
                            if attachments != self.current_attachments:
                                self.current_attachments = attachments
                                att_names = [att.name for att in attachments]
                                print(f"🔧 Attachments detected: {att_names}")
                        
                        self.last_detection_time = current_time
                
                time.sleep(0.5)  # 2 FPS pre weapon recognition
                
            except Exception as e:
                print(f"❌ Recognition loop error: {e}")
                time.sleep(1)
    
    def get_current_weapon(self) -> Optional[WeaponInfo]:
        """Vráti aktuálny weapon (thread-safe)"""
        with self.detection_lock:
            return self.current_weapon
    
    def get_current_attachments(self) -> List[AttachmentInfo]:
        """Vráti aktuálne attachments (thread-safe)"""
        with self.detection_lock:
            return self.current_attachments.copy()
    
    def calibrate_ui_regions(self, frame: np.ndarray):
        """Kalibruje UI regions pre lepšiu detekciu"""
        # Tu by sme implementovali UI region detection
        # Pre teraz používame fixed regions
        pass

# Test funkcia
def test_weapon_recognition():
    """Test weapon recognition systému"""
    print("🧪 Testing weapon recognition...")
    
    from screen_capture import ScreenCapture
    
    # Inicializuj screen capture
    screen_capture = ScreenCapture(monitor_index=1, target_fps=30)
    
    # Inicializuj weapon recognition
    weapon_rec = WeaponRecognition(screen_capture)
    
    # Test single detection
    frame = screen_capture.capture_frame(use_roi=False)
    if frame is not None:
        weapon, attachments = weapon_rec.detect_weapon_and_attachments(frame)
        
        if weapon:
            print(f"✅ Weapon detected: {weapon.name}")
        else:
            print("❌ No weapon detected")
        
        if attachments:
            for att in attachments:
                print(f"✅ Attachment detected: {att.name}")
        else:
            print("❌ No attachments detected")
    
    # Test continuous recognition
    weapon_rec.start_continuous_recognition()
    
    try:
        print("🔫 Running continuous recognition for 10 seconds...")
        time.sleep(10)
    finally:
        weapon_rec.stop_continuous_recognition()

if __name__ == "__main__":
    test_weapon_recognition()
