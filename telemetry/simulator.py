# /opt/racecam/telemetry/simulator.py
import threading
import time
import math
import random
import config

class TelemetrySimulator(threading.Thread):
    def __init__(self, data_lock, telemetry_data):
        super().__init__(name="Sim-Worker", daemon=True)
        self.data_lock = data_lock
        self.telemetry_data = telemetry_data

    def run(self):
        """Worker thread to generate changing simulated data."""
        while True:
            with self.data_lock:
                self.telemetry_data['driver_hr'] = 85 + (time.time() * 2) % 40
                self.telemetry_data['codriver_hr'] = 75 + (time.time() * 1.5) % 30
                self.telemetry_data['speed_mph'] += 0.5
                if self.telemetry_data['speed_mph'] > 120: self.telemetry_data['speed_mph'] = 0
                self.telemetry_data['rpm'] = (self.telemetry_data['speed_mph'] / 120) * config.MAX_RPM
                if self.telemetry_data['speed_mph'] == 0:
                    self.telemetry_data['rpm'] = 800 + (time.time() * 100) % 200
                
                self.telemetry_data['throttle_pct'] = int((self.telemetry_data['speed_mph'] / 120) * 100)
                self.telemetry_data['brake_pct'] = 100 - self.telemetry_data['throttle_pct']
                
                rpm_factor = self.telemetry_data['rpm'] / config.MAX_RPM
                throttle_factor = self.telemetry_data['throttle_pct'] / 100.0
                self.telemetry_data['boost_psi'] = throttle_factor * rpm_factor * config.MAX_BOOST_PSI
                self.telemetry_data['water_temp_f'] = 180 + (throttle_factor * 40)
                self.telemetry_data['oil_press_psi'] = 40 + (rpm_factor * 40)

                if self.telemetry_data['speed_mph'] < 1: self.telemetry_data['gear'] = "N"
                elif self.telemetry_data['speed_mph'] < 40: self.telemetry_data['gear'] = "1"
                elif self.telemetry_data['speed_mph'] < 70: self.telemetry_data['gear'] = "2"
                else: self.telemetry_data['gear'] = "3"

                self.telemetry_data['g_force_x'] = math.sin(time.time() * 1.5) * config.MAX_G_FORCE * 0.8
                self.telemetry_data['g_force_y'] = math.cos(time.time() * 2.0) * config.MAX_G_FORCE * (self.telemetry_data['speed_mph'] / 120)
                if random.random() > 0.95: self.telemetry_data['g_force_z'] = random.uniform(2.0, 3.5)
                elif random.random() > 0.90: self.telemetry_data['g_force_z'] = random.uniform(0.0, 0.5)
                else: self.telemetry_data['g_force_z'] = 1.0 + (math.sin(time.time() * 20) * 0.2)
            
            time.sleep(0.05)
