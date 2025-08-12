#!/usr/bin/env python3
"""
GUI aplikácia pre Rust AI Aimbot s live preview
"""

import tkinter as tk
from tkinter import ttk, messagebox
import cv2
import numpy as np
from PIL import Image, ImageTk
import threading
import time
import json
import serial
import serial.tools.list_ports
from ai_detection import AIDetector
from screen_capture import ScreenCapture
from weapon_recognition import WeaponRecognition
from auto_recoil_system import AutoRecoilSystem
from rust_ui_detection import RustUIDetection
from pynput import mouse

class RustAimbotGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("🎯 Rust AI Aimbot v2.0")
        self.root.geometry("1400x900")
        self.root.configure(bg='#2b2b2b')
        
        # Stav aplikácie
        self.running = False
        self.ai_detector = None
        self.ser = None
        self.connected = False
        self.ai_enabled = False
        self.aimbot_enabled = False
        self.recoil_enabled = False
        
        # Threading
        self.update_thread = None
        self.detection_thread = None
        self.mouse_thread = None

        # Mouse state pre firing detection
        self.left_pressed = False
        self.right_pressed = False
        self.firing = False

        # Auto-reconnect
        self.auto_reconnect_enabled = True
        self.last_communication = time.time()
        self.reconnect_thread = None

        # Aimbot state tracking
        self.last_target_pos = None
        self.target_stable_count = 0
        
        # Preview
        self.preview_frame = None
        self.preview_label = None

        # Weapon Recognition System
        self.weapon_recognition = None
        self.auto_recoil_system = None
        self.weapon_recognition_enabled = False

        # Konfigurácia
        self.config = self.load_config()
        
        self.setup_gui()
        self.start_update_loop()
        self.start_mouse_listener()
        self.start_reconnect_monitor()
        
    def load_config(self):
        """Načíta konfiguráciu"""
        try:
            with open('ai_config.json', 'r') as f:
                return json.load(f)
        except:
            return {
                "ai_detection": {"confidence_threshold": 0.4},
                "display": {"screen_width": 2560, "screen_height": 1440},
                "aimbot": {"sensitivity_multiplier": 0.8}
            }
    
    def setup_gui(self):
        """Nastaví GUI rozloženie"""
        # Hlavný frame
        main_frame = tk.Frame(self.root, bg='#2b2b2b')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Ľavý panel - ovládanie
        control_frame = tk.Frame(main_frame, bg='#3b3b3b', width=300)
        control_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        control_frame.pack_propagate(False)
        
        # Pravý panel - preview
        preview_frame = tk.Frame(main_frame, bg='#1b1b1b')
        preview_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_control_panel(control_frame)
        self.setup_preview_panel(preview_frame)
    
    def setup_control_panel(self, parent):
        """Nastaví ovládací panel"""
        # Nadpis
        title = tk.Label(parent, text="🎯 RUST AI AIMBOT", 
                        font=('Arial', 16, 'bold'), 
                        fg='#00ff00', bg='#3b3b3b')
        title.pack(pady=10)
        
        # ESP32-S3 sekcia
        esp32_frame = tk.LabelFrame(parent, text="ESP32-S3 Connection",
                                   fg='white', bg='#3b3b3b')
        esp32_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.connection_status = tk.Label(esp32_frame, text="🔴 DISCONNECTED",
                                        fg='red', bg='#3b3b3b')
        self.connection_status.pack(pady=5)

        tk.Button(esp32_frame, text="Connect ESP32-S3",
                 command=self.toggle_esp32_connection,
                 bg='#4CAF50', fg='white').pack(pady=2)

        tk.Button(esp32_frame, text="Force Reconnect",
                 command=self.force_reconnect,
                 bg='#FF9800', fg='white').pack(pady=2)
        
        # AI sekcia
        ai_frame = tk.LabelFrame(parent, text="AI Detection", 
                               fg='white', bg='#3b3b3b')
        ai_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.ai_status = tk.Label(ai_frame, text="🤖 AI OFF", 
                                fg='orange', bg='#3b3b3b')
        self.ai_status.pack(pady=5)
        
        tk.Button(ai_frame, text="Toggle AI Detection", 
                 command=self.toggle_ai_detection,
                 bg='#2196F3', fg='white').pack(pady=2)
        
        # Confidence slider
        tk.Label(ai_frame, text="Confidence Threshold:", 
                fg='white', bg='#3b3b3b').pack()
        self.confidence_var = tk.DoubleVar(value=0.4)
        confidence_scale = tk.Scale(ai_frame, from_=0.1, to=0.9, 
                                  resolution=0.1, orient=tk.HORIZONTAL,
                                  variable=self.confidence_var,
                                  bg='#3b3b3b', fg='white')
        confidence_scale.pack(fill=tk.X, padx=5)
        
        # Aimbot sekcia
        aimbot_frame = tk.LabelFrame(parent, text="Aimbot", 
                                   fg='white', bg='#3b3b3b')
        aimbot_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.aimbot_status = tk.Label(aimbot_frame, text="🎯 AIM OFF", 
                                    fg='orange', bg='#3b3b3b')
        self.aimbot_status.pack(pady=5)
        
        tk.Button(aimbot_frame, text="Toggle Aimbot", 
                 command=self.toggle_aimbot,
                 bg='#FF5722', fg='white').pack(pady=2)
        
        # Sensitivity slider
        tk.Label(aimbot_frame, text="Sensitivity:",
                fg='white', bg='#3b3b3b').pack()
        self.sensitivity_var = tk.DoubleVar(value=0.3)  # Znížená default hodnota
        sensitivity_scale = tk.Scale(aimbot_frame, from_=0.05, to=1.0,
                                   resolution=0.05, orient=tk.HORIZONTAL,
                                   variable=self.sensitivity_var,
                                   bg='#3b3b3b', fg='white')
        sensitivity_scale.pack(fill=tk.X, padx=5)

        # Max distance slider
        tk.Label(aimbot_frame, text="Max Distance (px):",
                fg='white', bg='#3b3b3b').pack()
        self.max_distance_var = tk.IntVar(value=200)
        distance_scale = tk.Scale(aimbot_frame, from_=50, to=500,
                                resolution=25, orient=tk.HORIZONTAL,
                                variable=self.max_distance_var,
                                bg='#3b3b3b', fg='white')
        distance_scale.pack(fill=tk.X, padx=5)

        # Dead zone slider
        tk.Label(aimbot_frame, text="Dead Zone (px):",
                fg='white', bg='#3b3b3b').pack()
        self.dead_zone_var = tk.IntVar(value=15)
        deadzone_scale = tk.Scale(aimbot_frame, from_=5, to=50,
                                resolution=5, orient=tk.HORIZONTAL,
                                variable=self.dead_zone_var,
                                bg='#3b3b3b', fg='white')
        deadzone_scale.pack(fill=tk.X, padx=5)

        # Speed mode
        self.speed_mode_var = tk.BooleanVar(value=True)
        speed_check = tk.Checkbutton(aimbot_frame, text="Speed Mode (Fast Aim)",
                                   variable=self.speed_mode_var,
                                   fg='white', bg='#3b3b3b',
                                   selectcolor='#3b3b3b')
        speed_check.pack(pady=2)

        # Prediction mode
        self.prediction_mode_var = tk.BooleanVar(value=True)
        prediction_check = tk.Checkbutton(aimbot_frame, text="Movement Prediction",
                                        variable=self.prediction_mode_var,
                                        fg='white', bg='#3b3b3b',
                                        selectcolor='#3b3b3b')
        prediction_check.pack(pady=2)

        # Crosshair zone slider
        tk.Label(aimbot_frame, text="Crosshair Zone (px):",
                fg='white', bg='#3b3b3b').pack()
        self.crosshair_zone_var = tk.IntVar(value=150)
        crosshair_scale = tk.Scale(aimbot_frame, from_=50, to=300,
                                 resolution=25, orient=tk.HORIZONTAL,
                                 variable=self.crosshair_zone_var,
                                 bg='#3b3b3b', fg='white')
        crosshair_scale.pack(fill=tk.X, padx=5)
        
        # Recoil sekcia
        recoil_frame = tk.LabelFrame(parent, text="Recoil Control", 
                                   fg='white', bg='#3b3b3b')
        recoil_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.recoil_status = tk.Label(recoil_frame, text="🔫 RECOIL OFF", 
                                    fg='orange', bg='#3b3b3b')
        self.recoil_status.pack(pady=5)
        
        tk.Button(recoil_frame, text="Toggle Recoil", 
                 command=self.toggle_recoil,
                 bg='#9C27B0', fg='white').pack(pady=2)
        
        # Štatistiky
        stats_frame = tk.LabelFrame(parent, text="Statistics",
                                  fg='white', bg='#3b3b3b')
        stats_frame.pack(fill=tk.X, padx=10, pady=5)

        self.fps_label = tk.Label(stats_frame, text="FPS: 0",
                                fg='white', bg='#3b3b3b')
        self.fps_label.pack()

        self.enemies_label = tk.Label(stats_frame, text="Enemies: 0",
                                    fg='white', bg='#3b3b3b')
        self.enemies_label.pack()

        self.target_label = tk.Label(stats_frame, text="Target: None",
                                   fg='white', bg='#3b3b3b')
        self.target_label.pack()

        self.connection_health = tk.Label(stats_frame, text="Connection: OK",
                                        fg='white', bg='#3b3b3b')
        self.connection_health.pack()

        # Test tlačidlá
        test_frame = tk.LabelFrame(parent, text="Test Controls",
                                 fg='white', bg='#3b3b3b')
        test_frame.pack(fill=tk.X, padx=10, pady=5)

        tk.Button(test_frame, text="Test Mouse Right",
                 command=lambda: self.test_mouse_move(50, 0),
                 bg='#607D8B', fg='white').pack(pady=2)

        tk.Button(test_frame, text="Test Mouse Left",
                 command=lambda: self.test_mouse_move(-50, 0),
                 bg='#607D8B', fg='white').pack(pady=2)

        tk.Button(test_frame, text="Test Mouse Down",
                 command=lambda: self.test_mouse_move(0, 50),
                 bg='#607D8B', fg='white').pack(pady=2)

        tk.Button(test_frame, text="Test Mouse Up",
                 command=lambda: self.test_mouse_move(0, -50),
                 bg='#607D8B', fg='white').pack(pady=2)

        tk.Button(test_frame, text="Reset Prediction",
                 command=self.reset_prediction,
                 bg='#FF5722', fg='white').pack(pady=2)

        # === WEAPON RECOGNITION FRAME ===
        weapon_frame = tk.LabelFrame(parent, text="🔫 Weapon Recognition",
                                   fg='white', bg='#3b3b3b')
        weapon_frame.pack(fill=tk.X, padx=10, pady=5)

        # Auto weapon detection (now enabled with calibrated regions)
        self.auto_weapon_var = tk.BooleanVar(value=False)
        auto_weapon_check = tk.Checkbutton(weapon_frame, text="Auto Weapon Detection (BETA)",
                                         variable=self.auto_weapon_var,
                                         command=self.toggle_weapon_recognition,
                                         fg='white', bg='#3b3b3b',
                                         selectcolor='#3b3b3b')
        auto_weapon_check.pack(pady=2)

        # Current weapon display
        self.current_weapon_label = tk.Label(weapon_frame, text="Weapon: None",
                                           fg='yellow', bg='#3b3b3b')
        self.current_weapon_label.pack(pady=2)

        # Current attachment display
        self.current_attachment_label = tk.Label(weapon_frame, text="Attachment: None",
                                                fg='cyan', bg='#3b3b3b')
        self.current_attachment_label.pack(pady=2)

        # Manual weapon selection
        tk.Label(weapon_frame, text="Manual Weapon:",
                fg='white', bg='#3b3b3b').pack()

        self.manual_weapon_var = tk.StringVar(value="AK-47")
        weapon_combo = tk.OptionMenu(weapon_frame, self.manual_weapon_var,
                                   "AK-47", "MP5A4", "Custom SMG", "LR-300",
                                   "Thompson", "HMLMG", "M249", "Semi Auto Rifle",
                                   "Revolver", "Semi Pistol", "M92", "M39")
        weapon_combo.config(bg='#607D8B', fg='white')
        weapon_combo.pack(fill=tk.X, padx=5, pady=2)

        # Manual attachment selection
        tk.Label(weapon_frame, text="Manual Attachment:",
                fg='white', bg='#3b3b3b').pack()

        self.manual_attachment_var = tk.StringVar(value="No Attachment")
        attachment_combo = tk.OptionMenu(weapon_frame, self.manual_attachment_var,
                                       "No Attachment", "Muzzle Boost", "Muzzle Brake",
                                       "Silencer", "Gas Overload", "Laser Sight",
                                       "Iron Sight", "Holosight", "8x Scope", "Laser+Holo")
        attachment_combo.config(bg='#607D8B', fg='white')
        attachment_combo.pack(fill=tk.X, padx=5, pady=2)

        # Apply manual settings button
        tk.Button(weapon_frame, text="Apply Manual Settings",
                 command=self.apply_manual_weapon,
                 bg='#4CAF50', fg='white').pack(pady=2)

        # Test weapon system button
        tk.Button(weapon_frame, text="Test Weapon System",
                 command=self.test_weapon_system,
                 bg='#FF9800', fg='white').pack(pady=2)
    
    def setup_preview_panel(self, parent):
        """Nastaví preview panel"""
        # Nadpis
        title = tk.Label(parent, text="📺 LIVE PREVIEW", 
                        font=('Arial', 14, 'bold'), 
                        fg='#00ff00', bg='#1b1b1b')
        title.pack(pady=10)
        
        # Preview label
        self.preview_label = tk.Label(parent, bg='#1b1b1b', 
                                    text="Preview sa načítava...", 
                                    fg='white', font=('Arial', 12))
        self.preview_label.pack(expand=True, fill=tk.BOTH, padx=10, pady=10)
    
    def find_esp32_port(self):
        """Nájde ESP32-S3 port"""
        ports = serial.tools.list_ports.comports()

        # Najprv skús COM5 (tvoj ESP32)
        for port in ports:
            if port.device == 'COM5':
                return port.device

        # Potom hľadaj ESP32 alebo podobné
        for port in ports:
            desc = port.description.lower()
            if any(keyword in desc for keyword in ['esp32', 'ch340', 'cp210', 'usb serial']):
                return port.device
        return None
    
    def toggle_esp32_connection(self):
        """Prepne ESP32-S3 pripojenie"""
        if not self.connected:
            port = self.find_esp32_port()
            if port:
                try:
                    print(f"🔌 Pripájam sa na ESP32-S3 na {port}...")
                    self.ser = serial.Serial(port, 115200, timeout=2)
                    time.sleep(3)  # Longer wait for ESP32 initialization

                    # Validate connection properly
                    if self.validate_esp32_connection():
                        self.connected = True
                        self.last_communication = time.time()
                        self.connection_status.config(text=f"🟢 CONNECTED ({port})", fg='green')
                        messagebox.showinfo("Success", f"ESP32-S3 connected on {port}")
                        print(f"✅ ESP32-S3 pripojený na {port}")

                        # Update auto recoil system with new serial connection
                        if self.auto_recoil_system:
                            self.auto_recoil_system.set_serial_connection(self.ser)
                    else:
                        print("❌ Connection validation failed")
                        self.safely_close_serial()
                        messagebox.showerror("Error", f"ESP32-S3 connection validation failed on {port}")
                        return

                except Exception as e:
                    messagebox.showerror("Error", f"ESP32-S3 connection failed: {e}")
                    print(f"❌ Chyba pripojenia: {e}")
            else:
                # Zobraz dostupné porty
                ports = serial.tools.list_ports.comports()
                available_ports = [f"{p.device} ({p.description})" for p in ports]
                port_list = "\n".join(available_ports) if available_ports else "Žiadne porty nenájdené"

                messagebox.showerror("Error", f"ESP32-S3 not found!\n\nDostupné porty:\n{port_list}")
                print(f"❌ ESP32-S3 nenájdený. Dostupné porty: {available_ports}")
        else:
            # Manual disconnect
            print("🔌 Manually disconnecting ESP32-S3...")
            self.safely_close_serial()
            self.connection_status.config(text="🔴 DISCONNECTED", fg='red')
            print("🔌 ESP32-S3 odpojený")

    def force_reconnect(self):
        """Force reconnect ESP32-S3"""
        print("🔄 Force reconnecting ESP32-S3...")

        # Disable auto-reconnect temporarily to avoid conflicts
        old_auto_reconnect = self.auto_reconnect_enabled
        self.auto_reconnect_enabled = False

        try:
            # Force disconnect first
            self.safely_close_serial()
            self.connection_status.config(text="🔄 FORCE RECONNECTING...", fg='yellow')

            # Wait a moment
            time.sleep(1)

            # Try to reconnect
            if self.try_reconnect_esp32(max_retries=5):
                messagebox.showinfo("Success", "Force reconnect successful!")
            else:
                messagebox.showerror("Error", "Force reconnect failed!")

        finally:
            # Restore auto-reconnect setting
            self.auto_reconnect_enabled = old_auto_reconnect

    def toggle_ai_detection(self):
        """Prepne AI detekciu"""
        if not self.ai_enabled:
            try:
                if not self.ai_detector:
                    confidence = self.confidence_var.get()
                    self.ai_detector = AIDetector(confidence_threshold=confidence)
                
                self.ai_detector.start_continuous_detection()
                self.ai_enabled = True
                self.ai_status.config(text="🤖 AI ON", fg='green')
                
                # Spusti detection thread
                if not self.detection_thread or not self.detection_thread.is_alive():
                    self.detection_thread = threading.Thread(target=self.detection_loop, daemon=True)
                    self.detection_thread.start()
                    
            except Exception as e:
                messagebox.showerror("Error", f"AI Detection failed: {e}")
        else:
            if self.ai_detector:
                self.ai_detector.stop_continuous_detection()
            self.ai_enabled = False
            self.aimbot_enabled = False  # Vypni aj aimbot
            self.ai_status.config(text="🤖 AI OFF", fg='orange')
            self.aimbot_status.config(text="🎯 AIM OFF", fg='orange')
    
    def toggle_aimbot(self):
        """Prepne aimbot"""
        if not self.ai_enabled:
            messagebox.showwarning("Warning", "Enable AI Detection first!")
            return

        if not self.connected:
            messagebox.showwarning("Warning", "Connect ESP32-S3 first!")
            return

        self.aimbot_enabled = not self.aimbot_enabled

        # Pošli príkaz na ESP32-S3
        if self.ser:
            try:
                self.ser.write(b'aimbot_toggle\n')
                self.ser.flush()
                print(f"📡 Sent aimbot_toggle to ESP32-S3")
            except Exception as e:
                print(f"❌ Error sending aimbot_toggle: {e}")

        if self.aimbot_enabled:
            self.aimbot_status.config(text="🎯 AIM ON", fg='green')
            print("🎯 Aimbot ENABLED")
        else:
            self.aimbot_status.config(text="🎯 AIM OFF", fg='orange')
            print("🎯 Aimbot DISABLED")
    
    def toggle_recoil(self):
        """Prepne recoil"""
        if not self.connected:
            messagebox.showwarning("Warning", "Connect ESP32-S3 first!")
            return

        self.recoil_enabled = not self.recoil_enabled

        # Pošli príkaz na ESP32-S3
        if self.ser:
            try:
                self.ser.write(b'toggle\n')
                self.ser.flush()
                print(f"📡 Sent recoil toggle to ESP32-S3")
            except Exception as e:
                print(f"❌ Error sending recoil toggle: {e}")

        if self.recoil_enabled:
            self.recoil_status.config(text="🔫 RECOIL ON", fg='green')
            print("🔫 Recoil ENABLED")
        else:
            self.recoil_status.config(text="🔫 RECOIL OFF", fg='orange')
            print("🔫 Recoil DISABLED")
    
    def detection_loop(self):
        """Hlavný detection loop"""
        print("🎯 Detection loop started")

        while self.ai_enabled and self.running:
            try:
                if self.ai_detector:
                    # Aktualizuj nastavenia
                    self.ai_detector.confidence_threshold = self.confidence_var.get()
                    self.ai_detector.crosshair_zone_radius = self.crosshair_zone_var.get()

                    # Zapni/vypni predikciu
                    if not self.prediction_mode_var.get():
                        # Vypni predikciu - vyčisti históriu
                        self.ai_detector.enemy_history.clear()

                    # Získaj detekcie
                    detections = self.ai_detector.get_latest_detections()

                    # Debug info
                    if detections:
                        print(f"🎯 Found {len(detections)} enemies")

                    # Ak je aimbot zapnutý a máme detekcie
                    if self.aimbot_enabled and detections and self.connected:
                        center_x = 2560 // 2  # 1280
                        center_y = 1440 // 2  # 720

                        # Nájdi najbližší target
                        closest_target = None
                        min_distance = float('inf')

                        for detection in detections:
                            # Vypočítaj vzdialenosť od stredu
                            distance = ((detection.center_x - center_x)**2 + (detection.center_y - center_y)**2)**0.5

                            # Iba ak je target v rozumnej vzdialenosti
                            max_distance = self.max_distance_var.get()
                            if distance < max_distance and distance < min_distance:
                                min_distance = distance
                                closest_target = detection

                        if closest_target:
                            # Zamer na hlavu (posun target vyššie)
                            target_x = closest_target.center_x
                            target_y = closest_target.y1 + (closest_target.y2 - closest_target.y1) * 0.25  # 25% od vrchu = hlava

                            # Vypočítaj movement
                            raw_delta_x = target_x - center_x
                            raw_delta_y = target_y - center_y

                            # Dead zone - ak je target príliš blízko stredu, nerob nič
                            dead_zone = self.dead_zone_var.get()
                            if abs(raw_delta_x) < dead_zone and abs(raw_delta_y) < dead_zone:
                                continue

                            # Aplikuj sensitivity s rýchlosťou podľa vzdialenosti
                            sensitivity = self.sensitivity_var.get()

                            # Speed mode - rýchlejšie zameranie
                            if self.speed_mode_var.get():
                                # Agresívnejšia sensitivity pre rýchle zameranie
                                if min_distance > 100:
                                    # Ďaleké targets - veľký boost
                                    speed_boost = 2.5
                                elif min_distance > 50:
                                    # Stredné targets - stredný boost
                                    speed_boost = 1.8
                                else:
                                    # Blízke targets - malý boost
                                    speed_boost = 1.3

                                adaptive_sensitivity = sensitivity * speed_boost

                                # Väčšie limity pre rýchle pohyby
                                max_move = min(150, int(min_distance * 0.5))
                            else:
                                # Normálny mode - plynulejšie
                                distance_factor = min(min_distance / 100, 1.5)
                                adaptive_sensitivity = sensitivity * (1.0 + distance_factor * 0.3)
                                max_move = min(80, int(min_distance * 0.3))

                            delta_x = int(raw_delta_x * adaptive_sensitivity)
                            delta_y = int(raw_delta_y * adaptive_sensitivity)

                            # Aplikuj limity
                            delta_x = max(-max_move, min(max_move, delta_x))
                            delta_y = max(-max_move, min(max_move, delta_y))

                            # Burst mode pre rýchle zameranie
                            current_target_pos = (int(target_x), int(target_y))

                            # Ak je target nový alebo sa pohol, pošli viac príkazov
                            burst_count = 1
                            if self.speed_mode_var.get():
                                if self.last_target_pos != current_target_pos:
                                    # Nový target - burst mode
                                    if min_distance > 80:
                                        burst_count = 3  # Ďaleký target - 3 príkazy
                                    elif min_distance > 40:
                                        burst_count = 2  # Stredný target - 2 príkazy
                                    self.target_stable_count = 0
                                else:
                                    # Stabilný target
                                    self.target_stable_count += 1
                                    if self.target_stable_count < 3:
                                        burst_count = 1  # Pokračuj v jemnom dolaďovaní

                            # Pošli príkazy na ESP32
                            if self.ser:
                                try:
                                    for i in range(burst_count):
                                        # Pre burst mode rozdeľ movement
                                        burst_delta_x = delta_x // burst_count if burst_count > 1 else delta_x
                                        burst_delta_y = delta_y // burst_count if burst_count > 1 else delta_y

                                        command = f"aimbot_{burst_delta_x}_{burst_delta_y}_\n"
                                        self.ser.write(command.encode())
                                        self.ser.flush()

                                        if burst_count > 1:
                                            time.sleep(0.005)  # 5ms medzi burst príkazmi

                                    self.last_target_pos = current_target_pos
                                    self.last_communication = time.time()

                                    mode_text = f"BURST x{burst_count}" if burst_count > 1 else "SINGLE"
                                    print(f"🎯 Aimbot {mode_text}: ({delta_x}, {delta_y}) to head | distance: {min_distance:.0f}px")

                                except Exception as e:
                                    print(f"❌ Aimbot failed: {e}")
                                    self.try_reconnect_esp32()

                time.sleep(0.033)  # 30 FPS pre aimbot

            except Exception as e:
                print(f"❌ Detection loop error: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(0.5)
    
    def update_preview(self):
        """Aktualizuje preview obrázok"""
        if not self.ai_detector or not self.ai_enabled:
            # Zobraz prázdny frame s info
            try:
                # Vytvor prázdny frame s rozlíšením 2560x1440
                empty_frame = np.zeros((1440, 2560, 3), dtype=np.uint8)

                # Pridaj text
                text = "AI Detection OFF - Enable to see preview"
                cv2.putText(empty_frame, text, (800, 720),
                          cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)

                # Resize pre GUI
                scale = min(1000/2560, 700/1440)
                new_width = int(2560 * scale)
                new_height = int(1440 * scale)

                resized_frame = cv2.resize(empty_frame, (new_width, new_height))
                rgb_frame = cv2.cvtColor(resized_frame, cv2.COLOR_BGR2RGB)
                pil_image = Image.fromarray(rgb_frame)
                tk_image = ImageTk.PhotoImage(pil_image)

                self.preview_label.config(image=tk_image, text="")
                self.preview_label.image = tk_image
            except:
                pass
            return

        try:
            # Získaj frame z celej obrazovky (nie ROI)
            frame = self.ai_detector.screen_capture.capture_frame(use_roi=False)
            if frame is None:
                return

            # Removed spammy frame size logging

            # Získaj detekcie
            detections = self.ai_detector.get_latest_detections()

            # Nakresli bounding boxy
            display_frame = frame.copy()

            center_x = 2560 // 2
            center_y = 1440 // 2
            max_distance = self.max_distance_var.get()
            dead_zone = self.dead_zone_var.get()
            crosshair_zone = self.crosshair_zone_var.get()

            for detection in detections:
                # Vypočítaj vzdialenosť
                distance = ((detection.center_x - center_x)**2 + (detection.center_y - center_y)**2)**0.5

                # Farba podľa vzdialenosti a crosshair zone
                if distance <= dead_zone:
                    color = (128, 128, 128)  # Sivá - dead zone
                elif distance <= crosshair_zone:
                    color = (0, 255, 255)    # Cyan - crosshair priority zone
                elif distance <= max_distance:
                    color = (0, 255, 0)      # Zelená - active target
                else:
                    color = (0, 165, 255)    # Oranžová - príliš ďaleko

                # Bounding box
                cv2.rectangle(display_frame,
                            (detection.x1, detection.y1),
                            (detection.x2, detection.y2),
                            color, 3)

                # Head targeting area (červený obdĺžnik v hornej časti)
                head_y1 = detection.y1
                head_y2 = detection.y1 + int((detection.y2 - detection.y1) * 0.4)  # 40% výšky
                cv2.rectangle(display_frame,
                            (detection.x1, head_y1),
                            (detection.x2, head_y2),
                            (0, 0, 255), 2)

                # Head target point
                head_x = detection.center_x
                head_y = detection.y1 + int((detection.y2 - detection.y1) * 0.25)  # 25% od vrchu
                cv2.circle(display_frame, (head_x, head_y), 6, (0, 0, 255), -1)

                # Confidence text s stability info
                enemy_id = f"{detection.center_x//50}_{detection.center_y//50}"
                stability = 0.5  # Default
                if hasattr(self.ai_detector, 'enemy_stability') and enemy_id in self.ai_detector.enemy_stability:
                    stability = self.ai_detector.enemy_stability[enemy_id]

                conf_text = f"{detection.confidence:.2f} | {distance:.0f}px | S:{stability:.1f}"
                cv2.putText(display_frame, conf_text,
                          (detection.x1, detection.y1 - 15),
                          cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

                # Center point (modrý)
                cv2.circle(display_frame,
                         (detection.center_x, detection.center_y),
                         8, (255, 0, 0), -1)

                # Target line od stredu k head targetu (iba ak je v dosahu)
                if distance <= max_distance and distance > dead_zone:
                    line_color = (0, 255, 255) if distance <= crosshair_zone else (0, 255, 0)
                    cv2.line(display_frame,
                            (center_x, center_y),
                            (head_x, head_y),
                            line_color, 2)

                # Ak je zapnutá predikcia, zobraz trajectory iba pre stabilné enemies
                if self.prediction_mode_var.get() and hasattr(self.ai_detector, 'enemy_history'):
                    enemy_id = f"{detection.center_x//50}_{detection.center_y//50}"
                    stability = 0.5

                    # Získaj stability score
                    if hasattr(self.ai_detector, 'enemy_stability') and enemy_id in self.ai_detector.enemy_stability:
                        stability = self.ai_detector.enemy_stability[enemy_id]

                    # Zobraz trajectory iba pre stabilné enemies (stability > 0.3)
                    if stability > 0.3 and enemy_id in self.ai_detector.enemy_history:
                        history = self.ai_detector.enemy_history[enemy_id]
                        if len(history) >= 2:
                            # Farba trajectory podľa stability
                            if stability > 0.7:
                                trajectory_color = (255, 0, 255)  # Fialová - stabilný
                            elif stability > 0.5:
                                trajectory_color = (255, 100, 255)  # Svetlo fialová - stredne stabilný
                            else:
                                trajectory_color = (200, 0, 200)  # Tmavo fialová - menej stabilný

                            # Nakresli históriu pohybu
                            for i in range(1, len(history)):
                                prev_x, prev_y, _ = history[i-1]
                                curr_x, curr_y, _ = history[i]
                                cv2.line(display_frame, (prev_x, prev_y), (curr_x, curr_y), trajectory_color, 1)

                            # Predikovaná pozícia iba pre stabilné enemies (stability > 0.5)
                            if len(history) >= 3 and stability > 0.5:
                                last_x, last_y, last_time = history[-1]
                                prev_x, prev_y, prev_time = history[-2]
                                dt = last_time - prev_time
                                if dt > 0:
                                    vx = (last_x - prev_x) / dt
                                    vy = (last_y - prev_y) / dt

                                    # Adaptívna predikcia podľa stability
                                    pred_time = 0.15 * stability  # Kratšia predikcia pre menej stabilné
                                    pred_x = int(last_x + vx * pred_time)
                                    pred_y = int(last_y + vy * pred_time)

                                    # Limit predikcie
                                    pred_distance = ((pred_x - last_x)**2 + (pred_y - last_y)**2)**0.5
                                    if pred_distance <= 100:  # Max 100px predikcia
                                        cv2.circle(display_frame, (pred_x, pred_y), 6, trajectory_color, 2)
                                        # Šípka k predikcii
                                        cv2.arrowedLine(display_frame, (last_x, last_y), (pred_x, pred_y), trajectory_color, 1)

            # Nakresli crosshair v strede obrazovky (biely)
            cv2.line(display_frame, (center_x-30, center_y), (center_x+30, center_y), (255, 255, 255), 3)
            cv2.line(display_frame, (center_x, center_y-30), (center_x, center_y+30), (255, 255, 255), 3)

            # Dead zone kruh (sivý)
            cv2.circle(display_frame, (center_x, center_y), dead_zone, (128, 128, 128), 2)

            # Crosshair priority zone (cyan)
            cv2.circle(display_frame, (center_x, center_y), crosshair_zone, (255, 255, 0), 2)

            # Max distance kruh (žltý)
            cv2.circle(display_frame, (center_x, center_y), max_distance, (0, 255, 255), 1)

            # Info text s stability info
            crosshair_enemies = sum(1 for d in detections if ((d.center_x - center_x)**2 + (d.center_y - center_y)**2)**0.5 <= crosshair_zone)
            prediction_status = "ON" if self.prediction_mode_var.get() else "OFF"

            # Počítaj stabilné enemies
            stable_enemies = 0
            if hasattr(self.ai_detector, 'enemy_stability'):
                stable_enemies = sum(1 for stability in self.ai_detector.enemy_stability.values() if stability > 0.5)

            info_text = f"Enemies: {len(detections)} | Crosshair: {crosshair_enemies} | Stable: {stable_enemies} | Prediction: {prediction_status}"
            cv2.putText(display_frame, info_text, (50, 50),
                      cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)

            # Resize pre GUI (zachovaj aspect ratio)
            height, width = display_frame.shape[:2]
            max_width = 1000  # Väčší preview
            max_height = 700

            scale = min(max_width/width, max_height/height)
            new_width = int(width * scale)
            new_height = int(height * scale)

            resized_frame = cv2.resize(display_frame, (new_width, new_height))

            # Konvertuj pre Tkinter
            rgb_frame = cv2.cvtColor(resized_frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb_frame)
            tk_image = ImageTk.PhotoImage(pil_image)

            # Aktualizuj preview
            self.preview_label.config(image=tk_image, text="")
            self.preview_label.image = tk_image  # Keep reference

        except Exception as e:
            print(f"❌ Preview update error: {e}")
            import traceback
            traceback.print_exc()
    
    def test_mouse_move(self, delta_x, delta_y):
        """Test mouse movement"""
        if not self.connected:
            messagebox.showwarning("Warning", "Connect ESP32-S3 first!")
            return

        if self.ser:
            try:
                command = f"aimbot_{delta_x}_{delta_y}_\n"
                print(f"📡 Sending to ESP32-S3: {command.strip()}")
                self.ser.write(command.encode())
                self.ser.flush()

                # Čítaj odpoveď
                time.sleep(0.2)
                responses = []
                while self.ser.in_waiting:
                    try:
                        response = self.ser.readline().decode().strip()
                        if response:
                            responses.append(response)
                    except:
                        break

                if responses:
                    for response in responses:
                        print(f"🤖 ESP32-S3 response: {response}")
                else:
                    print("⚠️  No response from ESP32-S3")

            except Exception as e:
                print(f"❌ Test mouse move error: {e}")
                messagebox.showerror("Error", f"Mouse test failed: {e}")

    def reset_prediction(self):
        """Resetuje predikčnú históriu"""
        if self.ai_detector:
            self.ai_detector.enemy_history.clear()
            if hasattr(self.ai_detector, 'enemy_stability'):
                self.ai_detector.enemy_stability.clear()
            print("🔄 Prediction history reset")
            messagebox.showinfo("Reset", "Prediction history cleared!")

    def toggle_weapon_recognition(self):
        """Zapne/vypne weapon recognition"""
        self.weapon_recognition_enabled = self.auto_weapon_var.get()

        if self.weapon_recognition_enabled:
            self.start_weapon_recognition()
        else:
            self.stop_weapon_recognition()

    def start_weapon_recognition(self):
        """Spustí weapon recognition systém"""
        try:
            if not self.weapon_recognition:
                # Inicializuj weapon recognition
                screen_capture = None
                if hasattr(self, 'ai_detector') and self.ai_detector:
                    screen_capture = self.ai_detector.screen_capture

                self.weapon_recognition = WeaponRecognition(screen_capture)
                self.auto_recoil_system = AutoRecoilSystem(self.weapon_recognition, self.ser)

            # Spusti continuous recognition
            self.weapon_recognition.start_continuous_recognition()
            self.auto_recoil_system.start_auto_update()

            print("🔫 Weapon recognition started")

        except Exception as e:
            print(f"❌ Failed to start weapon recognition: {e}")
            messagebox.showerror("Error", f"Weapon recognition failed: {e}")

    def stop_weapon_recognition(self):
        """Zastaví weapon recognition systém"""
        try:
            if self.weapon_recognition:
                self.weapon_recognition.stop_continuous_recognition()

            if self.auto_recoil_system:
                self.auto_recoil_system.stop_auto_update()

            print("⏹️ Weapon recognition stopped")

        except Exception as e:
            print(f"❌ Failed to stop weapon recognition: {e}")

    def apply_manual_weapon(self):
        """Aplikuje manuálne nastavenie weapon/attachment"""
        weapon_name = self.manual_weapon_var.get()
        attachment_name = self.manual_attachment_var.get()

        print(f"🎯 Applying manual weapon: {weapon_name} + {attachment_name}")

        if not self.connected:
            print("❌ ESP32 not connected!")
            messagebox.showwarning("Warning", "Connect ESP32-S3 first!")
            return

        if not self.ser:
            print("❌ No serial connection!")
            messagebox.showerror("Error", "No serial connection to ESP32!")
            return

        # Initialize auto recoil system if not exists
        if not self.auto_recoil_system:
            try:
                from weapon_recognition import WeaponRecognition
                from auto_recoil_system import AutoRecoilSystem

                weapon_recognition = WeaponRecognition(None)  # No screen capture needed for manual
                self.auto_recoil_system = AutoRecoilSystem(weapon_recognition, self.ser)
                print("🔧 Auto recoil system initialized")
            except Exception as e:
                print(f"❌ Failed to initialize auto recoil system: {e}")
                messagebox.showerror("Error", f"Failed to initialize weapon system: {e}")
                return

        # Apply the weapon setting
        try:
            success = self.auto_recoil_system.manual_set_weapon(weapon_name, attachment_name)
            if success:
                print(f"✅ Manual weapon applied: {weapon_name} + {attachment_name}")

                # Update display immediately
                self.current_weapon_label.config(text=f"Weapon: {weapon_name} (Manual)", fg='lime')
                self.current_attachment_label.config(text=f"Attachment: {attachment_name} (Manual)", fg='cyan')

                messagebox.showinfo("Success", f"Weapon set to: {weapon_name} + {attachment_name}")
            else:
                print(f"❌ Failed to apply weapon setting")
                messagebox.showerror("Error", "Failed to apply weapon setting!")
        except Exception as e:
            print(f"❌ Error applying weapon: {e}")
            messagebox.showerror("Error", f"Error applying weapon: {e}")

    def update_weapon_display(self):
        """Aktualizuje weapon display v GUI"""
        if not self.weapon_recognition:
            return

        try:
            # Získaj current weapon
            weapon = self.weapon_recognition.get_current_weapon()
            attachments = self.weapon_recognition.get_current_attachments()

            # Update weapon label
            if weapon:
                weapon_text = f"Weapon: {weapon.name} ({weapon.confidence:.2f})"
                self.current_weapon_label.config(text=weapon_text, fg='lime')
            else:
                self.current_weapon_label.config(text="Weapon: None", fg='yellow')

            # Update attachment label
            if attachments:
                att_names = [f"{att.name} ({att.confidence:.2f})" for att in attachments]
                att_text = f"Attachments: {', '.join(att_names)}"
                self.current_attachment_label.config(text=att_text, fg='cyan')
            else:
                self.current_attachment_label.config(text="Attachment: None", fg='gray')

        except Exception as e:
            print(f"❌ Failed to update weapon display: {e}")

    def test_weapon_system(self):
        """Test weapon system functionality"""
        if not self.connected:
            messagebox.showwarning("Warning", "Connect ESP32-S3 first!")
            return

        print("🧪 Testing weapon system...")

        # Test AK-47 + No Attachment
        if self.auto_recoil_system:
            print("📡 Testing AK-47 + No Attachment")
            self.auto_recoil_system.manual_set_weapon("AK-47", "No Attachment")
            time.sleep(1)

            print("📡 Testing MP5A4 + Muzzle Brake")
            self.auto_recoil_system.manual_set_weapon("MP5A4", "Muzzle Brake")
            time.sleep(1)

            print("📡 Testing LR-300 + Holosight")
            self.auto_recoil_system.manual_set_weapon("LR-300", "Holosight")

            messagebox.showinfo("Test Complete", "Weapon system test completed! Check console for results.")
        else:
            messagebox.showerror("Error", "Auto recoil system not initialized!")

    def update_stats(self):
        """Aktualizuje štatistiky"""
        if self.ai_detector and self.ai_enabled:
            fps = self.ai_detector.get_detection_fps()
            detections = self.ai_detector.get_latest_detections()

            self.fps_label.config(text=f"FPS: {fps}")
            self.enemies_label.config(text=f"Enemies: {len(detections)}")

            if detections:
                center_x = 2560 // 2
                center_y = 1440 // 2
                max_distance = self.max_distance_var.get()
                dead_zone = self.dead_zone_var.get()

                # Nájdi najbližší valid target
                closest_target = None
                min_distance = float('inf')

                for detection in detections:
                    distance = ((detection.center_x - center_x)**2 + (detection.center_y - center_y)**2)**0.5
                    if distance < max_distance and distance > dead_zone and distance < min_distance:
                        min_distance = distance
                        closest_target = detection

                if closest_target:
                    self.target_label.config(text=f"Target: {min_distance:.0f}px (HEAD)", fg='green')
                else:
                    # Skontroluj či sú targets v dead zone
                    in_dead_zone = any(((d.center_x - center_x)**2 + (d.center_y - center_y)**2)**0.5 <= dead_zone for d in detections)
                    if in_dead_zone:
                        self.target_label.config(text="Target: In Dead Zone", fg='yellow')
                    else:
                        self.target_label.config(text="Target: Too Far", fg='orange')
            else:
                self.target_label.config(text="Target: None", fg='white')

            # Connection health
            if self.connected:
                time_since_comm = time.time() - self.last_communication
                if time_since_comm < 5:
                    self.connection_health.config(text="Connection: Excellent", fg='green')
                elif time_since_comm < 10:
                    self.connection_health.config(text="Connection: Good", fg='yellow')
                else:
                    self.connection_health.config(text="Connection: Poor", fg='orange')
            else:
                self.connection_health.config(text="Connection: Disconnected", fg='red')
        else:
            self.fps_label.config(text="FPS: 0")
            self.enemies_label.config(text="Enemies: 0")
            self.target_label.config(text="Target: None")
    
    def start_update_loop(self):
        """Spustí update loop"""
        self.running = True
        self.update_thread = threading.Thread(target=self.update_loop, daemon=True)
        self.update_thread.start()
    
    def start_mouse_listener(self):
        """Spustí mouse listener pre firing detection"""
        def on_click(x, y, button, pressed):
            try:
                if button == mouse.Button.left:
                    self.left_pressed = pressed
                elif button == mouse.Button.right:
                    self.right_pressed = pressed

                # Dual button firing
                both_pressed = self.left_pressed and self.right_pressed

                if both_pressed and not self.firing:
                    self.firing = True
                    if self.connected and self.recoil_enabled:
                        try:
                            self.ser.write(b'1\n')  # Start firing
                            self.ser.flush()
                            print("🔥 Firing STARTED")
                        except:
                            pass
                elif not both_pressed and self.firing:
                    self.firing = False
                    if self.connected:
                        try:
                            self.ser.write(b'0\n')  # Stop firing
                            self.ser.flush()
                            print("⏹️ Firing STOPPED")
                        except:
                            pass

            except Exception as e:
                print(f"❌ Mouse listener error: {e}")

        # Spusti mouse listener v separátnom threade
        self.mouse_listener = mouse.Listener(on_click=on_click)
        self.mouse_listener.daemon = True
        self.mouse_listener.start()
        print("🖱️ Mouse listener started")

    def try_reconnect_esp32(self, max_retries=3):
        """Pokus o reconnect ESP32-S3 s retry mechanikou"""
        if not self.auto_reconnect_enabled:
            return False

        print("🔄 Trying to reconnect ESP32-S3...")

        # Safely close current connection
        self.safely_close_serial()

        # Update GUI status
        self.root.after(0, lambda: self.connection_status.config(text="🔄 RECONNECTING...", fg='yellow'))

        # Try reconnecting with retries
        for attempt in range(max_retries):
            try:
                print(f"🔄 Reconnect attempt {attempt + 1}/{max_retries}")

                # Wait longer between attempts
                if attempt > 0:
                    time.sleep(2 * attempt)  # Progressive backoff

                # Find port
                port = self.find_esp32_port()
                if not port:
                    print(f"❌ No ESP32 port found on attempt {attempt + 1}")
                    continue

                # Try to connect
                print(f"🔌 Attempting connection to {port}...")
                self.ser = serial.Serial(port, 115200, timeout=2)
                time.sleep(3)  # Longer wait for ESP32 to initialize

                # Validate connection with multiple tests
                if self.validate_esp32_connection():
                    self.connected = True
                    self.last_communication = time.time()

                    # Update GUI
                    self.root.after(0, lambda p=port: self.connection_status.config(
                        text=f"🟢 RECONNECTED ({p})", fg='green'))

                    print(f"✅ ESP32-S3 reconnected on {port}")

                    # Update auto recoil system
                    if self.auto_recoil_system:
                        self.auto_recoil_system.set_serial_connection(self.ser)

                    # Restore states
                    self.restore_esp32_states()

                    return True
                else:
                    print(f"❌ Connection validation failed on attempt {attempt + 1}")
                    self.safely_close_serial()

            except Exception as e:
                print(f"❌ Reconnect attempt {attempt + 1} failed: {e}")
                self.safely_close_serial()

        # All attempts failed
        print(f"❌ All {max_retries} reconnect attempts failed")
        self.root.after(0, lambda: self.connection_status.config(text="🔴 RECONNECT FAILED", fg='red'))
        return False

    def safely_close_serial(self):
        """Safely close serial connection"""
        if self.ser:
            try:
                # Try to send a clean disconnect
                self.ser.write(b'disconnect\n')
                self.ser.flush()
                time.sleep(0.1)
            except:
                pass

            try:
                self.ser.close()
            except:
                pass

            self.ser = None

        self.connected = False

    def validate_esp32_connection(self) -> bool:
        """Validate ESP32 connection with multiple tests"""
        if not self.ser:
            return False

        try:
            # Test 1: Send status command
            self.ser.write(b'status\n')
            self.ser.flush()
            time.sleep(0.3)

            if not self.ser.in_waiting:
                print("❌ No response to status command")
                return False

            # Read response
            response = self.ser.readline().decode().strip()
            if not response.startswith('STATUS:'):
                print(f"❌ Invalid status response: {response}")
                return False

            print(f"✅ Valid status response: {response}")

            # Test 2: Send a simple test command
            self.ser.write(b'test\n')
            self.ser.flush()
            time.sleep(0.2)

            # Clear any remaining responses
            while self.ser.in_waiting:
                self.ser.readline()

            return True

        except Exception as e:
            print(f"❌ Connection validation error: {e}")
            return False

    def restore_esp32_states(self):
        """Restore ESP32 states after reconnection"""
        if not self.ser:
            return

        try:
            time.sleep(0.5)  # Let ESP32 settle

            # Restore aimbot state
            if self.aimbot_enabled:
                self.ser.write(b'aimbot_toggle\n')
                self.ser.flush()
                time.sleep(0.1)
                print("🎯 Restored aimbot state")

            # Restore recoil state
            if self.recoil_enabled:
                self.ser.write(b'toggle\n')
                self.ser.flush()
                time.sleep(0.1)
                print("🔫 Restored recoil state")

        except Exception as e:
            print(f"❌ Failed to restore states: {e}")

    def start_reconnect_monitor(self):
        """Spustí monitoring pripojenia"""
        def monitor_connection():
            consecutive_failures = 0
            last_health_check = 0

            while self.running:
                try:
                    current_time = time.time()

                    # Only monitor if we think we're connected
                    if self.connected and self.ser:
                        # Health check every 15 seconds (less aggressive)
                        if current_time - last_health_check > 15:
                            print("🔍 Performing connection health check...")

                            try:
                                # Test connection
                                self.ser.write(b'status\n')
                                self.ser.flush()
                                time.sleep(0.5)  # Give more time for response

                                if self.ser.in_waiting:
                                    # Connection is alive
                                    response = self.ser.readline().decode().strip()
                                    print(f"💚 Connection healthy: {response}")
                                    self.last_communication = current_time
                                    consecutive_failures = 0
                                else:
                                    # No response
                                    consecutive_failures += 1
                                    print(f"⚠️ No response from ESP32 (failure #{consecutive_failures})")

                                    # Only reconnect after multiple failures
                                    if consecutive_failures >= 2:
                                        print("❌ Multiple failures detected, attempting reconnect...")
                                        if self.try_reconnect_esp32():
                                            consecutive_failures = 0
                                        else:
                                            # Reconnect failed, wait longer before next attempt
                                            time.sleep(10)

                                last_health_check = current_time

                            except serial.SerialException as e:
                                print(f"❌ Serial communication error: {e}")
                                consecutive_failures += 1

                                if consecutive_failures >= 2:
                                    print("❌ Serial error detected, attempting reconnect...")
                                    if self.try_reconnect_esp32():
                                        consecutive_failures = 0
                                    else:
                                        time.sleep(10)

                            except Exception as e:
                                print(f"❌ Unexpected error during health check: {e}")
                                consecutive_failures += 1

                    elif not self.connected and self.auto_reconnect_enabled:
                        # We're disconnected, try to reconnect every 30 seconds
                        if current_time - last_health_check > 30:
                            print("🔄 Attempting periodic reconnect...")
                            if self.try_reconnect_esp32():
                                consecutive_failures = 0
                            last_health_check = current_time

                    # Sleep based on connection status
                    if self.connected:
                        time.sleep(5)  # Check every 5 seconds when connected
                    else:
                        time.sleep(10)  # Check every 10 seconds when disconnected

                except Exception as e:
                    print(f"❌ Connection monitor error: {e}")
                    time.sleep(10)

        self.reconnect_thread = threading.Thread(target=monitor_connection, daemon=True)
        self.reconnect_thread.start()
        print("🔄 Improved connection monitor started")

    def update_loop(self):
        """Hlavný update loop"""
        while self.running:
            try:
                self.root.after(0, self.update_preview)
                self.root.after(0, self.update_stats)

                # Aktualizuj weapon display
                if self.weapon_recognition_enabled:
                    self.root.after(0, self.update_weapon_display)

                time.sleep(1/30)  # 30 FPS pre GUI
            except:
                break
    
    def on_closing(self):
        """Cleanup pri zatváraní"""
        self.running = False

        if self.ai_detector:
            self.ai_detector.stop_continuous_detection()

        # Cleanup weapon recognition
        if self.weapon_recognition:
            self.weapon_recognition.stop_continuous_recognition()

        if self.auto_recoil_system:
            self.auto_recoil_system.stop_auto_update()

        if hasattr(self, 'mouse_listener') and self.mouse_listener:
            self.mouse_listener.stop()

        if self.ser and self.connected:
            self.ser.close()

        self.root.destroy()
    
    def run(self):
        """Spustí GUI"""
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.mainloop()

if __name__ == "__main__":
    app = RustAimbotGUI()
    app.run()
