#!/usr/bin/env python3
"""
Optimalizovaný screen capture systém pre AI detekciu v Rust
Rozlíšenie: 2560x1440
"""

import mss
import numpy as np
import cv2
import time
from threading import Thread, Lock
import queue
from typing import Tuple, Optional

class ScreenCapture:
    def __init__(self, monitor_index: int = 1, target_fps: int = 60):
        """
        Inicializácia screen capture systému

        Args:
            monitor_index: Index monitora (1 = primárny)
            target_fps: Cieľový FPS pre capture
        """
        self.monitor_index = monitor_index
        self.target_fps = target_fps
        self.frame_time = 1.0 / target_fps

        # Získaj informácie o monitore (vytvor dočasný MSS objekt)
        with mss.mss() as sct:
            self.monitor = sct.monitors[monitor_index]
            self.width = self.monitor["width"]
            self.height = self.monitor["height"]

        print(f"🖥️  Monitor {monitor_index}: {self.width}x{self.height}")

        # Threading pre continuous capture
        self.capture_thread = None
        self.running = False
        self.frame_queue = queue.Queue(maxsize=3)  # Malý buffer
        self.frame_lock = Lock()
        self.latest_frame = None

        # Performance tracking
        self.fps_counter = 0
        self.fps_start_time = time.time()
        self.actual_fps = 0

        # ROI pre gaming (stred obrazovky)
        self.setup_gaming_roi()
        
    def setup_gaming_roi(self):
        """Nastaví ROI (Region of Interest) pre gaming"""
        # Pre Rust - zameranie na stred kde sú najčastejšie enemies
        # Menší ROI pre vyšší FPS - 70% šírky a 60% výšky zo stredu
        roi_width = int(self.width * 0.7)
        roi_height = int(self.height * 0.6)
        
        self.roi_x = (self.width - roi_width) // 2
        self.roi_y = (self.height - roi_height) // 2
        self.roi_width = roi_width
        self.roi_height = roi_height
        
        print(f"🎯 Gaming ROI: {self.roi_width}x{self.roi_height} at ({self.roi_x}, {self.roi_y})")
        
    def capture_frame(self, use_roi: bool = True) -> Optional[np.ndarray]:
        """
        Zachytí jeden frame z obrazovky

        Args:
            use_roi: Použiť ROI pre gaming optimalizáciu

        Returns:
            BGR obrázok ako numpy array alebo None
        """
        try:
            with mss.mss() as sct:
                if use_roi:
                    # Capture iba ROI
                    roi_monitor = {
                        "top": self.monitor["top"] + self.roi_y,
                        "left": self.monitor["left"] + self.roi_x,
                        "width": self.roi_width,
                        "height": self.roi_height
                    }
                    screenshot = sct.grab(roi_monitor)
                else:
                    # Capture celú obrazovku
                    screenshot = sct.grab(self.monitor)

                # Konvertuj na numpy array (BGRA -> BGR)
                frame = np.array(screenshot)
                frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

                return frame

        except Exception as e:
            print(f"❌ Chyba pri capture: {e}")
            return None
    
    def preprocess_for_yolo(self, frame: np.ndarray) -> Tuple[np.ndarray, float, Tuple[int, int]]:
        """
        Preprocess frame pre YOLO model (640x640)
        
        Args:
            frame: BGR obrázok
            
        Returns:
            (preprocessed_frame, scale_factor, (pad_x, pad_y))
        """
        original_height, original_width = frame.shape[:2]
        
        # Vypočítaj scale factor pre zachovanie aspect ratio
        scale = min(640 / original_width, 640 / original_height)
        
        # Nové rozmery
        new_width = int(original_width * scale)
        new_height = int(original_height * scale)
        
        # Resize
        resized = cv2.resize(frame, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
        
        # Padding na 640x640
        pad_x = (640 - new_width) // 2
        pad_y = (640 - new_height) // 2
        
        padded = cv2.copyMakeBorder(
            resized, pad_y, 640 - new_height - pad_y, 
            pad_x, 640 - new_width - pad_x, 
            cv2.BORDER_CONSTANT, value=(114, 114, 114)
        )
        
        # Konvertuj na RGB a normalizuj
        rgb_frame = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
        normalized = rgb_frame.astype(np.float32) / 255.0
        
        # Transpose pre YOLO (HWC -> CHW)
        transposed = np.transpose(normalized, (2, 0, 1))
        
        # Pridaj batch dimension
        batch_frame = np.expand_dims(transposed, axis=0)
        
        return batch_frame, scale, (pad_x, pad_y)
    
    def postprocess_detections(self, detections: np.ndarray, scale: float, 
                             pad_x: int, pad_y: int, use_roi: bool = True) -> list:
        """
        Postprocess YOLO detekcie späť na originálne súradnice
        
        Args:
            detections: YOLO výstup [1, 5, 8400]
            scale: Scale factor z preprocessing
            pad_x, pad_y: Padding z preprocessing
            use_roi: Či sa použil ROI
            
        Returns:
            List detekčných boxov [(x1, y1, x2, y2, confidence), ...]
        """
        # Reshape detekcie [1, 5, 8400] -> [8400, 5]
        dets = detections[0].transpose()  # [8400, 5]
        
        boxes = []
        for detection in dets:
            x_center, y_center, width, height, confidence = detection
            
            # Filter nízke confidence
            if confidence < 0.3:  # Threshold môžeš upraviť
                continue
            
            # Konvertuj center format na corner format
            x1 = x_center - width / 2
            y1 = y_center - height / 2
            x2 = x_center + width / 2
            y2 = y_center + height / 2
            
            # Odstráň padding
            x1 = (x1 - pad_x) / scale
            y1 = (y1 - pad_y) / scale
            x2 = (x2 - pad_x) / scale
            y2 = (y2 - pad_y) / scale
            
            # Ak sa použil ROI, pridaj ROI offset
            if use_roi:
                x1 += self.roi_x
                y1 += self.roi_y
                x2 += self.roi_x
                y2 += self.roi_y
            
            boxes.append((int(x1), int(y1), int(x2), int(y2), float(confidence)))
        
        return boxes
    
    def start_continuous_capture(self):
        """Spustí continuous capture v separátnom threade"""
        if self.running:
            return
            
        self.running = True
        self.capture_thread = Thread(target=self._capture_loop, daemon=True)
        self.capture_thread.start()
        print("🎬 Continuous capture spustený")
    
    def stop_continuous_capture(self):
        """Zastaví continuous capture"""
        self.running = False
        if self.capture_thread:
            self.capture_thread.join()
        print("⏹️  Continuous capture zastavený")
    
    def _capture_loop(self):
        """Hlavný loop pre continuous capture"""
        while self.running:
            start_time = time.time()
            
            frame = self.capture_frame(use_roi=True)
            if frame is not None:
                with self.frame_lock:
                    self.latest_frame = frame
                
                # Pridaj do queue (non-blocking)
                try:
                    self.frame_queue.put_nowait(frame)
                except queue.Full:
                    # Odstráň starý frame
                    try:
                        self.frame_queue.get_nowait()
                        self.frame_queue.put_nowait(frame)
                    except queue.Empty:
                        pass
            
            # FPS tracking
            self.fps_counter += 1
            if time.time() - self.fps_start_time >= 1.0:
                self.actual_fps = self.fps_counter
                self.fps_counter = 0
                self.fps_start_time = time.time()
            
            # Frame rate limiting
            elapsed = time.time() - start_time
            sleep_time = max(0, self.frame_time - elapsed)
            if sleep_time > 0:
                time.sleep(sleep_time)
    
    def get_latest_frame(self) -> Optional[np.ndarray]:
        """Získa najnovší frame (thread-safe)"""
        with self.frame_lock:
            return self.latest_frame.copy() if self.latest_frame is not None else None
    
    def get_frame_from_queue(self) -> Optional[np.ndarray]:
        """Získa frame z queue (non-blocking)"""
        try:
            return self.frame_queue.get_nowait()
        except queue.Empty:
            return None
    
    def get_fps(self) -> int:
        """Vráti aktuálny FPS"""
        return self.actual_fps

# Test funkcia
def test_screen_capture():
    """Test screen capture systému"""
    print("🧪 Testujem screen capture...")
    
    capture = ScreenCapture(monitor_index=1, target_fps=60)
    
    # Test single capture
    frame = capture.capture_frame()
    if frame is not None:
        print(f"✅ Single capture: {frame.shape}")
        
        # Test preprocessing
        processed, scale, padding = capture.preprocess_for_yolo(frame)
        print(f"✅ Preprocessing: {processed.shape}, scale: {scale:.3f}, padding: {padding}")
    
    # Test continuous capture
    capture.start_continuous_capture()
    
    start_time = time.time()
    frame_count = 0
    
    try:
        while time.time() - start_time < 5:  # Test 5 sekúnd
            frame = capture.get_frame_from_queue()
            if frame is not None:
                frame_count += 1
            time.sleep(0.01)
        
        print(f"✅ Continuous capture: {frame_count} frames za 5s")
        print(f"✅ Aktuálny FPS: {capture.get_fps()}")
        
    finally:
        capture.stop_continuous_capture()

if __name__ == "__main__":
    test_screen_capture()
