#!/usr/bin/env python3
"""
Rust UI Detection System
Rozpoznáva weapons a attachments z Rust UI pomocou color detection a pattern matching
"""

import cv2
import numpy as np
from typing import Dict, List, Tuple, Optional
import json

class RustUIDetection:
    def __init__(self):
        """Inicializácia Rust UI detection systému"""
        
        # UI regions pre 2560x1440 rozlíšenie
        self.hotbar_region = (1080, 1380, 400, 60)  # x, y, width, height - spodný hotbar
        self.inventory_region = (800, 400, 960, 640)  # Inventory window
        self.weapon_info_region = (50, 1300, 400, 140)  # Weapon info v ľavom dolnom rohu
        
        # Color ranges pre weapon detection (HSV)
        self.weapon_colors = {
            # Weapon rarity colors
            "common": ([0, 0, 100], [180, 30, 255]),      # Sivá/biela
            "uncommon": ([35, 50, 50], [85, 255, 255]),   # Zelená
            "rare": ([100, 50, 50], [130, 255, 255]),     # Modrá
            "epic": ([130, 50, 50], [160, 255, 255]),     # Fialová
            "legendary": ([10, 50, 50], [25, 255, 255])   # Oranžová
        }
        
        # Weapon detection patterns (charakteristické tvary)
        self.weapon_patterns = {
            "rifle": {"aspect_ratio": (3.0, 5.0), "size_range": (80, 200)},
            "smg": {"aspect_ratio": (2.0, 3.5), "size_range": (60, 120)},
            "pistol": {"aspect_ratio": (1.5, 2.5), "size_range": (40, 80)},
            "lmg": {"aspect_ratio": (4.0, 6.0), "size_range": (100, 250)}
        }
        
        # Attachment detection areas (relatívne k weapon)
        self.attachment_areas = {
            "muzzle": (0.8, 0.3, 0.2, 0.4),      # Pravá strana weapon
            "sight": (0.3, 0.0, 0.4, 0.3),       # Vrch weapon
            "underbarrel": (0.3, 0.7, 0.4, 0.3)  # Spodok weapon
        }
        
        print("🎮 Rust UI Detection System initialized")
    
    def detect_hotbar_weapon(self, frame: np.ndarray) -> Optional[Dict]:
        """
        Detekuje active weapon z hotbaru
        
        Args:
            frame: Screenshot frame
            
        Returns:
            Dict s weapon info alebo None
        """
        try:
            # Extract hotbar region
            x, y, w, h = self.hotbar_region
            hotbar = frame[y:y+h, x:x+w]
            
            # Convert to HSV pre color detection
            hsv = cv2.cvtColor(hotbar, cv2.COLOR_BGR2HSV)
            
            # Nájdi active slot (zvýraznený)
            active_slot = self.find_active_hotbar_slot(hotbar, hsv)
            
            if active_slot:
                # Analyzuj weapon v active slot
                weapon_info = self.analyze_weapon_in_slot(active_slot)
                return weapon_info
            
        except Exception as e:
            print(f"❌ Hotbar weapon detection error: {e}")
        
        return None
    
    def find_active_hotbar_slot(self, hotbar: np.ndarray, hsv: np.ndarray) -> Optional[np.ndarray]:
        """Nájde active slot v hotbari"""
        # Active slot má zvyčajne svetlejší border alebo highlight
        gray = cv2.cvtColor(hotbar, cv2.COLOR_BGR2GRAY)
        
        # Threshold pre highlight detection
        _, thresh = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
        
        # Nájdi contours
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # Nájdi najväčší rectangular contour (active slot)
        best_contour = None
        max_area = 0
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if area > max_area and area > 500:  # Min area threshold
                # Check či je rectangular
                approx = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
                if len(approx) == 4:  # Rectangle
                    max_area = area
                    best_contour = contour
        
        if best_contour is not None:
            # Extract region
            x, y, w, h = cv2.boundingRect(best_contour)
            return hotbar[y:y+h, x:x+w]
        
        return None
    
    def analyze_weapon_in_slot(self, slot_image: np.ndarray) -> Optional[Dict]:
        """Analyzuje weapon v slot image"""
        if slot_image is None or slot_image.size == 0:
            return None
        
        # Convert to HSV
        hsv = cv2.cvtColor(slot_image, cv2.COLOR_BGR2HSV)
        
        # Detect weapon shape
        weapon_type = self.detect_weapon_type_by_shape(slot_image)
        
        # Detect weapon rarity by color
        rarity = self.detect_weapon_rarity(hsv)
        
        # Detect attachments
        attachments = self.detect_attachments_on_weapon(slot_image)
        
        return {
            "type": weapon_type,
            "rarity": rarity,
            "attachments": attachments,
            "confidence": 0.7  # Base confidence
        }
    
    def detect_weapon_type_by_shape(self, weapon_image: np.ndarray) -> str:
        """Detekuje typ weapon podľa tvaru"""
        gray = cv2.cvtColor(weapon_image, cv2.COLOR_BGR2GRAY)
        
        # Edge detection
        edges = cv2.Canny(gray, 50, 150)
        
        # Find contours
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        if not contours:
            return "unknown"
        
        # Nájdi najväčší contour (weapon outline)
        main_contour = max(contours, key=cv2.contourArea)
        
        # Calculate bounding rect
        x, y, w, h = cv2.boundingRect(main_contour)
        
        if w == 0 or h == 0:
            return "unknown"
        
        # Calculate aspect ratio
        aspect_ratio = w / h
        
        # Classify by aspect ratio a size
        for weapon_type, pattern in self.weapon_patterns.items():
            min_ratio, max_ratio = pattern["aspect_ratio"]
            min_size, max_size = pattern["size_range"]
            
            if (min_ratio <= aspect_ratio <= max_ratio and 
                min_size <= max(w, h) <= max_size):
                return weapon_type
        
        return "unknown"
    
    def detect_weapon_rarity(self, hsv_image: np.ndarray) -> str:
        """Detekuje rarity weapon podľa farby"""
        best_rarity = "common"
        max_pixels = 0
        
        for rarity, (lower, upper) in self.weapon_colors.items():
            # Create mask
            lower = np.array(lower)
            upper = np.array(upper)
            mask = cv2.inRange(hsv_image, lower, upper)
            
            # Count pixels
            pixel_count = cv2.countNonZero(mask)
            
            if pixel_count > max_pixels:
                max_pixels = pixel_count
                best_rarity = rarity
        
        return best_rarity
    
    def detect_attachments_on_weapon(self, weapon_image: np.ndarray) -> List[str]:
        """Detekuje attachments na weapon"""
        attachments = []
        h, w = weapon_image.shape[:2]
        
        for att_type, (rel_x, rel_y, rel_w, rel_h) in self.attachment_areas.items():
            # Calculate absolute coordinates
            x = int(rel_x * w)
            y = int(rel_y * h)
            att_w = int(rel_w * w)
            att_h = int(rel_h * h)
            
            # Extract attachment area
            if x + att_w <= w and y + att_h <= h:
                att_area = weapon_image[y:y+att_h, x:x+att_w]
                
                # Check pre attachment (non-empty area)
                if self.has_attachment_in_area(att_area):
                    attachments.append(att_type)
        
        return attachments
    
    def has_attachment_in_area(self, area: np.ndarray) -> bool:
        """Skontroluje či je attachment v danej oblasti"""
        if area.size == 0:
            return False
        
        # Convert to grayscale
        gray = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
        
        # Calculate variance (attachment má viac detailov)
        variance = np.var(gray)
        
        # Threshold pre attachment detection
        return variance > 100  # Experimentálna hodnota
    
    def detect_weapon_from_inventory(self, frame: np.ndarray) -> Optional[Dict]:
        """Detekuje weapon z inventory window"""
        try:
            # Extract inventory region
            x, y, w, h = self.inventory_region
            inventory = frame[y:y+h, x:x+w]
            
            # Detect selected item (highlighted)
            selected_item = self.find_selected_inventory_item(inventory)
            
            if selected_item:
                return self.analyze_weapon_in_slot(selected_item)
            
        except Exception as e:
            print(f"❌ Inventory weapon detection error: {e}")
        
        return None
    
    def find_selected_inventory_item(self, inventory: np.ndarray) -> Optional[np.ndarray]:
        """Nájde selected item v inventory"""
        # Similar to hotbar detection but for inventory grid
        gray = cv2.cvtColor(inventory, cv2.COLOR_BGR2GRAY)
        
        # Threshold pre selection highlight
        _, thresh = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
        
        # Find contours
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # Find largest rectangular contour
        best_contour = None
        max_area = 0
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if area > max_area and area > 1000:  # Larger threshold for inventory
                approx = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
                if len(approx) == 4:
                    max_area = area
                    best_contour = contour
        
        if best_contour is not None:
            x, y, w, h = cv2.boundingRect(best_contour)
            return inventory[y:y+h, x:x+w]
        
        return None
    
    def detect_weapon_info_panel(self, frame: np.ndarray) -> Optional[Dict]:
        """Detekuje weapon info z info panelu"""
        try:
            # Extract weapon info region
            x, y, w, h = self.weapon_info_region
            info_panel = frame[y:y+h, x:x+w]
            
            # Tu by sme implementovali OCR pre čítanie textu
            # Pre teraz vrátime None
            return None
            
        except Exception as e:
            print(f"❌ Weapon info panel detection error: {e}")
        
        return None
    
    def map_detected_weapon_to_id(self, detected_weapon: Dict) -> Tuple[int, int]:
        """
        Mapuje detected weapon na weapon_id a attachment_id
        
        Args:
            detected_weapon: Dict s detected weapon info
            
        Returns:
            (weapon_id, attachment_id)
        """
        weapon_type = detected_weapon.get("type", "unknown")
        rarity = detected_weapon.get("rarity", "common")
        attachments = detected_weapon.get("attachments", [])
        
        # Mapping logic (zjednodušená verzia)
        weapon_mapping = {
            ("rifle", "legendary"): 0,    # AK-47
            ("rifle", "rare"): 3,         # LR-300
            ("rifle", "common"): 7,       # Semi Auto Rifle
            ("smg", "rare"): 1,           # MP5A4
            ("smg", "uncommon"): 2,       # Custom SMG
            ("smg", "common"): 4,         # Thompson
            ("lmg", "epic"): 5,           # HMLMG
            ("lmg", "legendary"): 6,      # M249
            ("pistol", "common"): 8,      # Revolver
        }
        
        weapon_id = weapon_mapping.get((weapon_type, rarity), 0)  # Default AK-47
        
        # Attachment mapping (zjednodušená)
        attachment_id = 0  # Default no attachment
        if "muzzle" in attachments:
            attachment_id = 1  # Compensator
        elif "sight" in attachments:
            attachment_id = 4  # Holosight
        
        return weapon_id, attachment_id
    
    def calibrate_ui_regions(self, frame: np.ndarray):
        """Kalibruje UI regions pre aktuálne rozlíšenie"""
        height, width = frame.shape[:2]
        
        # Scale regions based on resolution
        scale_x = width / 2560
        scale_y = height / 1440
        
        # Update regions
        self.hotbar_region = (
            int(1080 * scale_x),
            int(1380 * scale_y),
            int(400 * scale_x),
            int(60 * scale_y)
        )
        
        self.inventory_region = (
            int(800 * scale_x),
            int(400 * scale_y),
            int(960 * scale_x),
            int(640 * scale_y)
        )
        
        self.weapon_info_region = (
            int(50 * scale_x),
            int(1300 * scale_y),
            int(400 * scale_x),
            int(140 * scale_y)
        )
        
        print(f"🎮 UI regions calibrated for {width}x{height}")

# Test funkcia
def test_rust_ui_detection():
    """Test Rust UI detection"""
    print("🧪 Testing Rust UI detection...")
    
    from screen_capture import ScreenCapture
    
    # Inicializuj screen capture
    screen_capture = ScreenCapture(monitor_index=1, target_fps=30)
    
    # Inicializuj UI detection
    ui_detection = RustUIDetection()
    
    # Capture frame
    frame = screen_capture.capture_frame(use_roi=False)
    if frame is not None:
        print(f"Frame size: {frame.shape}")
        
        # Calibrate regions
        ui_detection.calibrate_ui_regions(frame)
        
        # Test hotbar detection
        weapon_info = ui_detection.detect_hotbar_weapon(frame)
        if weapon_info:
            print(f"✅ Hotbar weapon detected: {weapon_info}")
            
            # Map to IDs
            weapon_id, attachment_id = ui_detection.map_detected_weapon_to_id(weapon_info)
            print(f"🎯 Mapped to: weapon_id={weapon_id}, attachment_id={attachment_id}")
        else:
            print("❌ No weapon detected in hotbar")
        
        # Save debug image
        cv2.imwrite("debug_ui_detection.png", frame)
        print("💾 Debug image saved as debug_ui_detection.png")
    
    else:
        print("❌ Failed to capture frame")

if __name__ == "__main__":
    test_rust_ui_detection()
