# /opt/racecam/overlay/renderer.py
from PIL import Image, ImageDraw, ImageFont
import math
import time
import threading
import config
import logging

class OverlayRenderer(threading.Thread):
    def __init__(self, telemetry_data, data_lock, graphics_buffers, graphics_lock, active_buffer_idx):
        super().__init__(name="Gfx-Worker", daemon=True)
        
        self.telemetry_data = telemetry_data
        self.data_lock = data_lock
        self.graphics_buffers = graphics_buffers
        self.graphics_lock = graphics_lock
        self.active_buffer_idx = active_buffer_idx

        self._load_assets()

    def _load_assets(self):
        self.face_pil = Image.open(config.GAUGE_FACE_IMAGE).convert('RGBA')
        self.needle_pil = Image.open(config.GAUGE_NEEDLE_IMAGE).convert('RGBA')
        self.hub_pil = Image.open(config.GAUGE_HUB_IMAGE).convert('RGBA')
        self.driver_headshot_pil = Image.open(config.DRIVER_HEADSHOT_IMAGE).convert('RGBA')
        self.heart_icon_pil = Image.open(config.HEART_ICON_IMAGE).convert('RGBA')
        self.g_force_bg_pil = Image.open(config.G_FORCE_BG_IMAGE).convert('RGBA')
        try:
            self.codriver_headshot_pil = Image.open(config.CODRIVER_HEADSHOT_IMAGE).convert('RGBA')
        except FileNotFoundError:
            self.codriver_headshot_pil = self.driver_headshot_pil

        self.face_pil = self.face_pil.resize((config.GAUGE_ASSET_SIZE, config.GAUGE_ASSET_SIZE), Image.Resampling.LANCZOS)
        self.needle_pil = self.needle_pil.resize((config.GAUGE_ASSET_SIZE, config.GAUGE_ASSET_SIZE), Image.Resampling.LANCZOS)
        self.hub_pil = self.hub_pil.resize((config.GAUGE_ASSET_SIZE, config.GAUGE_ASSET_SIZE), Image.Resampling.LANCZOS)
        self.driver_headshot_pil = self.driver_headshot_pil.resize((config.HEADSHOT_SIZE, config.HEADSHOT_SIZE), Image.Resampling.LANCZOS)
        self.codriver_headshot_pil = self.codriver_headshot_pil.resize((config.HEADSHOT_SIZE, config.HEADSHOT_SIZE), Image.Resampling.LANCZOS)
        self.heart_icon_pil = self.heart_icon_pil.resize((config.HEART_ICON_SIZE, config.HEART_ICON_SIZE), Image.Resampling.LANCZOS)
        self.g_force_bg_pil = self.g_force_bg_pil.resize((config.G_FORCE_METER_SIZE, config.G_FORCE_METER_SIZE), Image.Resampling.LANCZOS)
        
        try:
            self.font_speed = ImageFont.truetype(config.GAUGE_FONT_PATH, 34); self.font_speed_unit = ImageFont.truetype(config.GAUGE_FONT_PATH, 16)
            self.font_gear_indicator = ImageFont.truetype(config.GAUGE_FONT_PATH, 28); self.font_gear_indicator_active = ImageFont.truetype(config.GAUGE_FONT_PATH, 34)
            self.font_rpm_numbers = ImageFont.truetype(config.GAUGE_FONT_PATH, 16); self.font_driver_name = ImageFont.truetype(config.GAUGE_FONT_PATH, 24)
            self.font_driver_hr = ImageFont.truetype(config.GAUGE_FONT_PATH, 22)
        except IOError as e:
            raise IOError(f"FATAL: Font not found at {config.GAUGE_FONT_PATH}.") from e
            
        self._draw_rpm_numbers_on_face()

    def _draw_rpm_numbers_on_face(self):
        draw = ImageDraw.Draw(self.face_pil)
        asset_center = config.GAUGE_ASSET_SIZE // 2; radius = asset_center * 0.72
        for i in range(1, 6):
            rpm = i * 1000; rpm_percentage = rpm / config.MAX_RPM
            angle_deg = config.RPM_ANGLE_START + (rpm_percentage * config.RPM_ANGLE_RANGE) - 40
            angle_rad = math.radians(angle_deg)
            x = asset_center + radius * math.cos(angle_rad); y = asset_center + radius * math.sin(angle_rad)
            draw.text((x, y), str(i), font=self.font_rpm_numbers, anchor="mm", fill="white")

    def draw_frame(self, telemetry):
        canvas = Image.new('RGBA', (config.SCREEN_WIDTH, config.SCREEN_HEIGHT))
        draw = ImageDraw.Draw(canvas)
        
        draw.rectangle([(0, config.BOTTOM_BAR_Y), (config.SCREEN_WIDTH, config.SCREEN_HEIGHT)], fill=(0, 0, 0, 153))

        self._render_center_box(canvas)
        self._render_vertical_bars(canvas, telemetry)
        self._render_driver_info(canvas, telemetry)
        self._render_gear_indicator(canvas, telemetry)
        self._render_gauge(canvas, telemetry)
        self._render_g_force(canvas, telemetry)

        return canvas.tobytes()

    def _render_center_box(self, canvas):
        """Draws the darker background box for the central telemetry."""
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([
            (config.CENTER_BOX_X, config.CENTER_BOX_Y),
            (config.CENTER_BOX_X + config.CENTER_BOX_WIDTH, config.CENTER_BOX_Y + config.CENTER_BOX_HEIGHT)
        ], fill=config.V_BAR_BG_COLOR)

    def _render_gauge(self, canvas, data):
        if not config.get_overlay_element_status('rpm_gauge'):
            return

        temp_gauge_canvas = Image.new('RGBA', (config.GAUGE_CANVAS_SIZE, config.GAUGE_CANVAS_SIZE))
        temp_draw = ImageDraw.Draw(temp_gauge_canvas)
        canvas_center = config.GAUGE_CANVAS_SIZE // 2
        face_x = canvas_center - (self.face_pil.width // 2); face_y = canvas_center - (self.face_pil.height // 2)
        temp_gauge_canvas.paste(self.face_pil, (face_x, face_y), self.face_pil)
        clamped_rpm = max(0, min(data['rpm'], config.MAX_RPM)); rpm_percentage = clamped_rpm / config.MAX_RPM
        angle = -(config.RPM_ANGLE_START + (rpm_percentage * config.RPM_ANGLE_RANGE))
        rotated_needle = self.needle_pil.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
        paste_x = canvas_center - (rotated_needle.width // 2); paste_y = canvas_center - (rotated_needle.height // 2)
        temp_gauge_canvas.paste(rotated_needle, (paste_x, paste_y), rotated_needle)
        temp_gauge_canvas.paste(self.hub_pil, (face_x, face_y), self.hub_pil)
        temp_draw.text((canvas_center, canvas_center), f"{data['speed_mph']:.0f}", font=self.font_speed, anchor="ms", fill="white")
        temp_draw.text((canvas_center, canvas_center + 30), "MPH", font=self.font_speed_unit, anchor="ms", fill="white")
        gauge_paste_x = config.GAUGE_CENTER_X - canvas_center; gauge_paste_y = config.GAUGE_CENTER_Y - canvas_center
        canvas.paste(temp_gauge_canvas, (gauge_paste_x, gauge_paste_y), temp_gauge_canvas)

    def _render_g_force(self, canvas, data):
        if not config.get_overlay_element_status('g_force_meter'):
            return

        draw = ImageDraw.Draw(canvas)
        bg_x = config.G_FORCE_METER_CENTER_X - (self.g_force_bg_pil.width // 2)
        bg_y = config.G_FORCE_METER_CENTER_Y - (self.g_force_bg_pil.height // 2)
        canvas.paste(self.g_force_bg_pil, (bg_x, bg_y), self.g_force_bg_pil)
        meter_radius = config.G_FORCE_METER_SIZE / 2 - 10
        dot_x_offset = (data['g_force_x'] / config.MAX_G_FORCE) * meter_radius
        dot_y_offset = -(data['g_force_y'] / config.MAX_G_FORCE) * meter_radius
        dot_center_x = config.G_FORCE_METER_CENTER_X + dot_x_offset
        dot_center_y = config.G_FORCE_METER_CENTER_Y + dot_y_offset
        dot_radius = max(2, min(8 * (data['g_force_z']**0.5), 20))
        draw.ellipse([(dot_center_x - dot_radius, dot_center_y - dot_radius), (dot_center_x + dot_radius, dot_center_y + dot_radius)], fill="white")

    def _render_vertical_bars(self, canvas, data):
        draw = ImageDraw.Draw(canvas)

        pedals_enabled = config.get_overlay_element_status('pedal_bars')
        aux_enabled = config.get_overlay_element_status('aux_bars')

        bars = [
            {'key': 'brake_pct', 'enabled': pedals_enabled, 'max_val': 100.0, 'x_pos': config.BRAKE_BAR_X, 'width': config.V_BAR_WIDTH_WIDE, 'color': "#da291c"},
            {'key': 'throttle_pct', 'enabled': pedals_enabled, 'max_val': 100.0, 'x_pos': config.THROTTLE_BAR_X, 'width': config.V_BAR_WIDTH_WIDE, 'color': "#236E48"},
            {'key': 'boost_psi', 'enabled': aux_enabled, 'max_val': config.MAX_BOOST_PSI, 'x_pos': config.BOOST_BAR_X, 'width': config.V_BAR_WIDTH_NARROW, 'color': "#0018a8"},
            {'key': 'water_temp_f', 'enabled': aux_enabled, 'max_val': config.MAX_WATER_TEMP_F, 'min_val': 150.0, 'x_pos': config.WATER_BAR_X, 'width': config.V_BAR_WIDTH_NARROW, 'color': "#0018a8"},
            {'key': 'oil_press_psi', 'enabled': aux_enabled, 'max_val': config.MAX_OIL_PRESS_PSI, 'x_pos': config.OIL_BAR_X, 'width': config.V_BAR_WIDTH_NARROW, 'color': "#0018a8"},
        ]

        for bar in bars:
            if not bar['enabled']:
                continue
            # Draw the white border first (full height)
            border_x1 = bar['x_pos'] - config.V_BAR_BORDER
            border_y1 = config.V_BAR_BASE_Y - config.MAX_V_BAR_HEIGHT
            border_x2 = bar['x_pos'] + bar['width'] + config.V_BAR_BORDER
            border_y2 = config.V_BAR_BASE_Y
            draw.rectangle([(border_x1, border_y1), (border_x2, border_y2)], outline=config.V_BAR_BORDER_COLOR, width=config.V_BAR_BORDER)

            # Calculate height of the colored bar
            min_val = bar.get('min_val', 0)
            val_range = bar['max_val'] - min_val
            percentage = (data[bar['key']] - min_val) / val_range
            height = max(1, int(percentage * config.MAX_V_BAR_HEIGHT))
            
            y1 = config.V_BAR_BASE_Y - height
            x1 = bar['x_pos']
            x2 = bar['x_pos'] + bar['width']
            y2 = config.V_BAR_BASE_Y
            draw.rectangle([(x1, y1), (x2, y2)], fill=bar['color'])

    def _render_driver_info(self, canvas, data):
        draw = ImageDraw.Draw(canvas)
        headshot_y_pos = config.SCREEN_HEIGHT - config.HEADSHOT_SIZE
        name_y_pos = config.SCREEN_HEIGHT - 80
        hr_icon_y_pos = config.SCREEN_HEIGHT - 40 - config.HEART_ICON_SIZE
        hr_text_y_pos = hr_icon_y_pos + config.HEART_ICON_SIZE - (self.font_driver_hr.getbbox("1")[1]) - 10
        hr_icon_spacing = 8

        # Driver Info (Left)
        if config.get_overlay_element_status('driver_info'):
            headshot_x_left = 0
            canvas.paste(self.driver_headshot_pil, (headshot_x_left, headshot_y_pos), self.driver_headshot_pil)
            text_x_left = self.driver_headshot_pil.width + hr_icon_spacing
            draw.text((text_x_left, name_y_pos), config.DRIVER_NAME, font=self.font_driver_name, anchor="ls", fill="white")
            hr_text_x_left = int(text_x_left + self.heart_icon_pil.width + hr_icon_spacing)
            canvas.paste(self.heart_icon_pil, (text_x_left, hr_icon_y_pos), self.heart_icon_pil)
            draw.text((hr_text_x_left, hr_text_y_pos), f"{int(data['driver_hr'])}", font=self.font_driver_hr, anchor="ls", fill="white")

        # Co-driver Info (Right)
        if config.get_overlay_element_status('codriver_info'):
            headshot_x_right = config.SCREEN_WIDTH - self.codriver_headshot_pil.width
            canvas.paste(self.codriver_headshot_pil, (headshot_x_right, headshot_y_pos), self.codriver_headshot_pil)
            text_x_right = headshot_x_right - hr_icon_spacing
            draw.text((text_x_right, name_y_pos), config.CODRIVER_NAME, font=self.font_driver_name, anchor="rs", fill="white")
            codriver_hr_text_width = draw.textlength(f"{int(data['codriver_hr'])}", font=self.font_driver_hr)
            hr_icon_x_right = int(text_x_right - codriver_hr_text_width - hr_icon_spacing)
            canvas.paste(self.heart_icon_pil, (text_x_right - self.heart_icon_pil.width, hr_icon_y_pos), self.heart_icon_pil)
            draw.text(((text_x_right - self.heart_icon_pil.width - hr_icon_spacing), hr_text_y_pos), f"{int(data['codriver_hr'])}", font=self.font_driver_hr, anchor="rs", fill="white")

    def _render_gear_indicator(self, canvas, data):
        draw = ImageDraw.Draw(canvas)
        # Check if the entire gear indicator is disabled
        if not config.get_gear_indicator_status():
            return

        enabled_gears = config.get_enabled_gears()
        if not enabled_gears:
            return

        active_gear = data['gear']
        y_pos = config.GEAR_INDICATOR_Y_POS

        # Dynamically calculate starting position based on which gears are enabled
        num_gears_to_show = len(enabled_gears)
        total_width_of_gears = (num_gears_to_show - 1) * config.GEAR_INDICATOR_SPACING
        start_x = config.CENTER_BOX_X + (config.CENTER_BOX_WIDTH // 2) - (total_width_of_gears // 2)

        for i, gear in enumerate(enabled_gears):
            x_pos = start_x + (i * config.GEAR_INDICATOR_SPACING)
            font = self.font_gear_indicator_active if gear == active_gear else self.font_gear_indicator
            color = "red" if gear == active_gear else "white"
            y_offset = 1 if gear == active_gear else 0
            stroke_width = 1 if gear == active_gear else 0
            draw.text((x_pos, y_pos + y_offset), gear, font=font, anchor="mm", fill=color, stroke_width=stroke_width, stroke_fill="black")

    def run(self):
        """The main loop for the graphics rendering thread."""
        while True:
            with self.data_lock:
                current_telemetry = self.telemetry_data.copy()
            
            rendered_frame_data = self.draw_frame(current_telemetry)
            
            with self.graphics_lock:
                back_buffer_idx = 1 - self.active_buffer_idx[0]
                self.graphics_buffers[back_buffer_idx] = rendered_frame_data
                self.active_buffer_idx[0] = back_buffer_idx
            
            time.sleep(1.0 / config.GRAPHICS_UPDATE_RATE_HZ)
