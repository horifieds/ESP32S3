#!/usr/bin/env python3
"""
AI detekčný systém pre Rust enemies
Používa ONNX model pre real-time detekciu
"""

import onnxruntime as ort
import numpy as np
import cv2
import time
from typing import List, Tuple, Optional
from screen_capture import ScreenCapture
import threading
from dataclasses import dataclass

@dataclass
class Detection:
    """Reprezentuje jednu detekciu enemy"""
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float
    center_x: int = 0
    center_y: int = 0

    def __post_init__(self):
        self.center_x = (self.x1 + self.x2) // 2
        self.center_y = (self.y1 + self.y2) // 2

class AIDetector:
    def __init__(self, model_path: str = "RustV9Harlan.onnx", confidence_threshold: float = 0.4):
        """
        Inicializácia AI detektora
        
        Args:
            model_path: Cesta k ONNX modelu
            confidence_threshold: Minimálna confidence pre detekciu
        """
        self.model_path = model_path
        self.confidence_threshold = confidence_threshold
        
        # Načítaj ONNX model
        print("🤖 Načítavam AI model...")
        self.session = ort.InferenceSession(model_path)
        
        # Získaj informácie o vstupoch/výstupoch
        self.input_details = self.session.get_inputs()
        self.output_details = self.session.get_outputs()
        
        self.input_name = self.input_details[0].name
        self.input_shape = self.input_details[0].shape
        
        print(f"✅ Model načítaný: {self.input_shape}")
        print(f"🎯 Confidence threshold: {confidence_threshold}")
        
        # Screen capture s vyšším FPS
        self.screen_capture = ScreenCapture(monitor_index=1, target_fps=120)
        
        # Performance tracking
        self.detection_times = []
        self.fps_counter = 0
        self.fps_start_time = time.time()
        self.detection_fps = 0
        
        # Threading pre continuous detection
        self.detection_thread = None
        self.running = False
        self.latest_detections = []
        self.detection_lock = threading.Lock()

        # Enemy tracking pre predikciu
        self.enemy_history = {}  # {enemy_id: [(x, y, timestamp), ...]}
        self.max_history_length = 8  # Kratšia história pre rýchlejšie recovery
        self.prediction_time = 0.15  # Kratšia predikcia 150ms
        self.crosshair_zone_radius = 150  # Rozšírená detekcia okolo crosshairu

        # Movement stability detection
        self.enemy_stability = {}  # {enemy_id: stability_score}
        self.min_stability_threshold = 0.3  # Minimálna stabilita pre predikciu
        self.max_velocity_change = 200  # Max zmena velocity (px/s) pre stabilný pohyb
        
    def detect_enemies(self, frame: np.ndarray) -> List[Detection]:
        """
        Detekuje enemies v danom frame
        
        Args:
            frame: BGR obrázok
            
        Returns:
            List detekovaných enemies
        """
        start_time = time.time()
        
        try:
            # Preprocess frame pre YOLO
            processed_frame, scale, (pad_x, pad_y) = self.screen_capture.preprocess_for_yolo(frame)
            
            # Spusti inferenciu
            outputs = self.session.run(None, {self.input_name: processed_frame})
            
            # Postprocess detekcie
            raw_detections = outputs[0]  # [1, 5, 8400]
            detections = self.screen_capture.postprocess_detections(raw_detections, scale, pad_x, pad_y, use_roi=True)
            
            # Aplikuj NMS (Non-Maximum Suppression)
            filtered_detections = self._apply_nms(detections)

            # Vytvor Detection objekty
            enemy_detections = []
            for det in filtered_detections:
                x1, y1, x2, y2, conf = det
                enemy_detections.append(Detection(x1, y1, x2, y2, conf))

            # Aplikuj tracking a predikciu
            tracked_detections = self._track_enemies(enemy_detections)
            
            # Performance tracking
            detection_time = time.time() - start_time
            self.detection_times.append(detection_time)
            if len(self.detection_times) > 100:
                self.detection_times.pop(0)
            
            return tracked_detections
            
        except Exception as e:
            print(f"❌ Chyba pri detekcii: {e}")
            return []
    
    def _postprocess_detections(self, detections: np.ndarray, scale: float, 
                               pad_x: int, pad_y: int) -> List[Tuple[int, int, int, int, float]]:
        """Postprocess YOLO detekcie"""
        # Reshape detekcie [1, 5, 8400] -> [8400, 5]
        dets = detections[0].transpose()  # [8400, 5]
        
        boxes = []
        for detection in dets:
            x_center, y_center, width, height, confidence = detection
            
            # Filter nízke confidence
            if confidence < self.confidence_threshold:
                continue
            
            # Konvertuj center format na corner format
            x1 = x_center - width / 2
            y1 = y_center - height / 2
            x2 = x_center + width / 2
            y2 = y_center + height / 2
            
            # Odstráň padding a scale
            x1 = (x1 - pad_x) / scale
            y1 = (y1 - pad_y) / scale
            x2 = (x2 - pad_x) / scale
            y2 = (y2 - pad_y) / scale
            
            # Pridaj ROI offset
            x1 += self.screen_capture.roi_x
            y1 += self.screen_capture.roi_y
            x2 += self.screen_capture.roi_x
            y2 += self.screen_capture.roi_y
            
            boxes.append((int(x1), int(y1), int(x2), int(y2), float(confidence)))
        
        return boxes
    
    def _apply_nms(self, detections: List[Tuple], iou_threshold: float = 0.5) -> List[Tuple]:
        """Aplikuje Non-Maximum Suppression"""
        if not detections:
            return []
        
        # Konvertuj na numpy arrays
        boxes = np.array([[x1, y1, x2, y2] for x1, y1, x2, y2, _ in detections])
        scores = np.array([conf for _, _, _, _, conf in detections])
        
        # Vypočítaj plochy boxov
        areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
        
        # Zoraď podľa confidence
        indices = np.argsort(scores)[::-1]
        
        keep = []
        while len(indices) > 0:
            # Vezmi box s najvyššou confidence
            current = indices[0]
            keep.append(current)
            
            if len(indices) == 1:
                break
            
            # Vypočítaj IoU s ostatnými boxmi
            other_indices = indices[1:]
            
            xx1 = np.maximum(boxes[current, 0], boxes[other_indices, 0])
            yy1 = np.maximum(boxes[current, 1], boxes[other_indices, 1])
            xx2 = np.minimum(boxes[current, 2], boxes[other_indices, 2])
            yy2 = np.minimum(boxes[current, 3], boxes[other_indices, 3])
            
            w = np.maximum(0, xx2 - xx1)
            h = np.maximum(0, yy2 - yy1)
            
            intersection = w * h
            union = areas[current] + areas[other_indices] - intersection
            iou = intersection / union
            
            # Ponechaj iba boxy s nízkym IoU
            indices = other_indices[iou <= iou_threshold]
        
        return [detections[i] for i in keep]

    def _track_enemies(self, detections: List[Detection]) -> List[Detection]:
        """Sleduje pohyb enemies a pridáva predikciu"""
        current_time = time.time()
        tracked_detections = []

        for detection in detections:
            # Vytvor jedinečný ID pre enemy (na základe pozície)
            enemy_id = f"{detection.center_x//50}_{detection.center_y//50}"

            # Pridaj aktuálnu pozíciu do histórie
            if enemy_id not in self.enemy_history:
                self.enemy_history[enemy_id] = []

            self.enemy_history[enemy_id].append((detection.center_x, detection.center_y, current_time))

            # Udržuj iba posledných N pozícií
            if len(self.enemy_history[enemy_id]) > self.max_history_length:
                self.enemy_history[enemy_id].pop(0)

            # Vypočítaj predikciu ak máme dostatok histórie
            predicted_detection = self._predict_enemy_position(detection, enemy_id, current_time)
            tracked_detections.append(predicted_detection)

        # Vyčisti starú históriu a reset chaotických enemies
        self._cleanup_old_history(current_time)
        self._reset_chaotic_enemies()

        return tracked_detections

    def _reset_chaotic_enemies(self):
        """Resetuje históriu pre enemies s príliš chaotickým pohybom"""
        for enemy_id, stability in list(self.enemy_stability.items()):
            if stability < 0.1:  # Veľmi chaotický pohyb
                # Vyčisti históriu pre rýchlejšie recovery
                if enemy_id in self.enemy_history:
                    # Ponechaj iba posledné 2 pozície
                    self.enemy_history[enemy_id] = self.enemy_history[enemy_id][-2:]
                # Reset stability
                self.enemy_stability[enemy_id] = 0.5

    def _predict_enemy_position(self, detection: Detection, enemy_id: str, current_time: float) -> Detection:
        """Predikuje budúcu pozíciu enemy na základe histórie pohybu s detekciou stability"""
        history = self.enemy_history.get(enemy_id, [])

        if len(history) < 3:
            # Nedostatok dát pre predikciu
            return detection

        # Vypočítaj stabilitu pohybu
        stability_score = self._calculate_movement_stability(history)
        self.enemy_stability[enemy_id] = stability_score

        # Ak je pohyb príliš chaotický, nepoužívaj predikciu
        if stability_score < self.min_stability_threshold:
            return detection

        # Vypočítaj velocity iba z posledných 2-3 stabilných pozícií
        recent_positions = history[-3:] if stability_score > 0.7 else history[-2:]

        # Vypočítaj velocity (pixely za sekundu)
        velocities = []

        for i in range(1, len(recent_positions)):
            prev_x, prev_y, prev_time = recent_positions[i-1]
            curr_x, curr_y, curr_time = recent_positions[i]

            dt = curr_time - prev_time
            if dt > 0:
                vx = (curr_x - prev_x) / dt
                vy = (curr_y - prev_y) / dt
                velocities.append((vx, vy))

        if not velocities:
            return detection

        # Filtruj extrémne velocity (crouch spam detection)
        filtered_velocities = []
        for vx, vy in velocities:
            speed = (vx**2 + vy**2)**0.5
            if speed < 1000:  # Max 1000 px/s (rozumná rýchlosť)
                filtered_velocities.append((vx, vy))

        if not filtered_velocities:
            return detection

        # Priemerná velocity
        avg_vx = sum(vx for vx, vy in filtered_velocities) / len(filtered_velocities)
        avg_vy = sum(vy for vx, vy in filtered_velocities) / len(filtered_velocities)

        # Adaptívna predikcia - kratšia pre nestabilný pohyb
        prediction_time = self.prediction_time * stability_score

        # Predikcia pozície
        predicted_x = detection.center_x + int(avg_vx * prediction_time)
        predicted_y = detection.center_y + int(avg_vy * prediction_time)

        # Limit predikcie - nesmie byť príliš ďaleko od aktuálnej pozície
        max_prediction_distance = 100  # Max 100px predikcia
        pred_distance = ((predicted_x - detection.center_x)**2 + (predicted_y - detection.center_y)**2)**0.5

        if pred_distance > max_prediction_distance:
            # Skráť predikciu
            scale = max_prediction_distance / pred_distance
            predicted_x = detection.center_x + int((predicted_x - detection.center_x) * scale)
            predicted_y = detection.center_y + int((predicted_y - detection.center_y) * scale)

        # Vytvor nový Detection s predikovanou pozíciou
        predicted_detection = Detection(
            x1=detection.x1 + (predicted_x - detection.center_x),
            y1=detection.y1 + (predicted_y - detection.center_y),
            x2=detection.x2 + (predicted_x - detection.center_x),
            y2=detection.y2 + (predicted_y - detection.center_y),
            confidence=detection.confidence * (0.8 + stability_score * 0.2)  # Confidence podľa stability
        )

        return predicted_detection

    def _calculate_movement_stability(self, history: list) -> float:
        """Vypočíta stabilitu pohybu (0.0 = chaotický, 1.0 = stabilný)"""
        if len(history) < 4:
            return 0.5  # Neutrálna stabilita

        # Vypočítaj velocity pre každý segment
        velocities = []
        for i in range(1, len(history)):
            prev_x, prev_y, prev_time = history[i-1]
            curr_x, curr_y, curr_time = history[i]

            dt = curr_time - prev_time
            if dt > 0:
                vx = (curr_x - prev_x) / dt
                vy = (curr_y - prev_y) / dt
                velocities.append((vx, vy))

        if len(velocities) < 2:
            return 0.5

        # Vypočítaj variance vo velocity (menšia variance = stabilnejší pohyb)
        vx_values = [vx for vx, vy in velocities]
        vy_values = [vy for vx, vy in velocities]

        vx_mean = sum(vx_values) / len(vx_values)
        vy_mean = sum(vy_values) / len(vy_values)

        vx_variance = sum((vx - vx_mean)**2 for vx in vx_values) / len(vx_values)
        vy_variance = sum((vy - vy_mean)**2 for vy in vy_values) / len(vy_values)

        # Kombinovaná variance
        total_variance = (vx_variance + vy_variance)**0.5

        # Konvertuj na stability score (0-1)
        # Vysoká variance = nízka stabilita
        stability = max(0.0, min(1.0, 1.0 - (total_variance / 500)))  # 500 px/s variance threshold

        return stability

    def _cleanup_old_history(self, current_time: float):
        """Vyčistí starú históriu pohybu"""
        cutoff_time = current_time - 1.5  # Kratší čas pre rýchlejšie recovery

        for enemy_id in list(self.enemy_history.keys()):
            # Odstráň staré pozície
            self.enemy_history[enemy_id] = [
                pos for pos in self.enemy_history[enemy_id]
                if pos[2] > cutoff_time
            ]

            # Odstráň prázdne histórie
            if not self.enemy_history[enemy_id]:
                del self.enemy_history[enemy_id]
                # Odstráň aj stability data
                if enemy_id in self.enemy_stability:
                    del self.enemy_stability[enemy_id]

        # Vyčisti aj orphaned stability data
        for enemy_id in list(self.enemy_stability.keys()):
            if enemy_id not in self.enemy_history:
                del self.enemy_stability[enemy_id]
    
    def get_best_target(self, detections: List[Detection], screen_center_x: int, screen_center_y: int) -> Optional[Detection]:
        """
        Vyberie najlepší target pre aimbot s prioritou na crosshair

        Args:
            detections: List detekovaných enemies
            screen_center_x: X súradnica stredu obrazovky
            screen_center_y: Y súradnica stredu obrazovky

        Returns:
            Najlepší target alebo None
        """
        if not detections:
            return None

        # Najprv skontroluj targets v crosshair zone
        crosshair_targets = []
        other_targets = []

        for det in detections:
            distance = np.sqrt((det.center_x - screen_center_x)**2 + (det.center_y - screen_center_y)**2)
            if distance <= self.crosshair_zone_radius:
                crosshair_targets.append(det)
            else:
                other_targets.append(det)

        # Prioritizuj targets v crosshair zone
        priority_targets = crosshair_targets if crosshair_targets else other_targets

        if not priority_targets:
            return None

        # Zoraď podľa kombinovaného skóre
        def target_score(det: Detection) -> float:
            # Vzdialenosť od stredu
            distance = np.sqrt((det.center_x - screen_center_x)**2 + (det.center_y - screen_center_y)**2)

            # Bonus pre crosshair zone
            crosshair_bonus = 2.0 if distance <= self.crosshair_zone_radius else 1.0

            # Normalizuj vzdialenosť
            max_distance = np.sqrt(screen_center_x**2 + screen_center_y**2)
            normalized_distance = distance / max_distance

            # Kombinuj confidence, vzdialenosť a crosshair bonus
            score = det.confidence * crosshair_bonus * (1.0 - normalized_distance * 0.3)
            return score

        best_target = max(priority_targets, key=target_score)
        return best_target
    
    def start_continuous_detection(self):
        """Spustí continuous detection v separátnom threade"""
        if self.running:
            return
        
        self.running = True
        self.screen_capture.start_continuous_capture()
        self.detection_thread = threading.Thread(target=self._detection_loop, daemon=True)
        self.detection_thread.start()
        print("🎯 Continuous AI detection spustený")
    
    def stop_continuous_detection(self):
        """Zastaví continuous detection"""
        self.running = False
        self.screen_capture.stop_continuous_capture()
        if self.detection_thread:
            self.detection_thread.join()
        print("⏹️  Continuous AI detection zastavený")
    
    def _detection_loop(self):
        """Hlavný loop pre continuous detection"""
        while self.running:
            frame = self.screen_capture.get_frame_from_queue()
            if frame is not None:
                detections = self.detect_enemies(frame)
                
                with self.detection_lock:
                    self.latest_detections = detections
                
                # FPS tracking
                self.fps_counter += 1
                if time.time() - self.fps_start_time >= 1.0:
                    self.detection_fps = self.fps_counter
                    self.fps_counter = 0
                    self.fps_start_time = time.time()
            
            time.sleep(0.005)  # Menšia pauza pre vyšší FPS
    
    def get_latest_detections(self) -> List[Detection]:
        """Získa najnovšie detekcie (thread-safe)"""
        with self.detection_lock:
            return self.latest_detections.copy()
    
    def get_detection_fps(self) -> int:
        """Vráti aktuálny detection FPS"""
        return self.detection_fps
    
    def get_average_detection_time(self) -> float:
        """Vráti priemernú dobu detekcie v ms"""
        if not self.detection_times:
            return 0.0
        return np.mean(self.detection_times) * 1000

# Test funkcia
def test_ai_detection():
    """Test AI detection systému"""
    print("🧪 Testujem AI detection...")
    
    detector = AIDetector()
    
    # Test single detection
    frame = detector.screen_capture.capture_frame()
    if frame is not None:
        detections = detector.detect_enemies(frame)
        print(f"✅ Single detection: {len(detections)} enemies found")
        
        for i, det in enumerate(detections):
            print(f"  Enemy {i+1}: confidence={det.confidence:.3f}, center=({det.center_x}, {det.center_y})")
    
    # Test continuous detection
    detector.start_continuous_detection()
    
    try:
        for i in range(10):  # Test 10 sekúnd
            time.sleep(1)
            detections = detector.get_latest_detections()
            fps = detector.get_detection_fps()
            avg_time = detector.get_average_detection_time()
            
            print(f"Sekunda {i+1}: {len(detections)} enemies, {fps} FPS, {avg_time:.1f}ms avg")
    
    finally:
        detector.stop_continuous_detection()

if __name__ == "__main__":
    test_ai_detection()
