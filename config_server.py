#!/usr/bin/env python3

# ==============================================================================
#  Phares Motors - Configuration Web Server
# ==============================================================================
#
#  This script runs a Flask web server to provide a simple web interface for
#  configuring the telemetry system, managing assets, and viewing recordings.
#
# ==============================================================================

import os
import subprocess
import configparser
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash # type: ignore

# --- Configuration ---
# NOTE: This assumes it's run from the /opt/racecam directory
ASSETS_DIR = "assets"
# Define the SD card mount point and the recordings directory on it
SD_CARD_MOUNT_POINT = "/run/media/mmcblk1p1"
RECORDINGS_DIRECTORY = os.path.join(SD_CARD_MOUNT_POINT, "recordings")
# The main streaming service that this server will control
import config
STREAM_SERVICE = "racecam.service"
import smbus2 # type: ignore
import logging

# --- Flask App Initialization ---
app = Flask(__name__)
app.secret_key = 'supersecretkey' # Required for flashing messages

def run_command(command):
    """A helper function to run shell commands and return their output."""
    try:
        result = subprocess.run(

            command, shell=True, check=True, capture_output=True, text=True
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        return f"Error: {e.stderr.strip()}"

def set_camera_led_i2c(on=True):
    """
    Controls the camera LED by writing to an I2C register.
    NOTE: The user must find the correct bus, address, register, and values
    from the camera's detailed programming manual.
    """
    # --- PLACEHOLDER VALUES - REPLACE WITH YOUR CAMERA'S ACTUALS ---
    I2C_BUS = 1  # The bus number you found with 'i2cdetect -l'
    CAMERA_I2C_ADDRESS = 0x3c  # The 7-bit address you found with 'i2cdetect'
    LED_CONTROL_REGISTER = 0x01 # The register address for the LED from the manual
    LED_ON_VALUE = 0xFF # The value to write to turn the LED on
    LED_OFF_VALUE = 0x00 # The value to write to turn the LED off
    # -------------------------------------------------------------

    try:
        bus = smbus2.SMBus(I2C_BUS)
        value_to_write = LED_ON_VALUE if on else LED_OFF_VALUE
        bus.write_byte_data(CAMERA_I2C_ADDRESS, LED_CONTROL_REGISTER, value_to_write)
        logging.info(f"Successfully wrote {value_to_write} to register {LED_CONTROL_REGISTER} on I2C device {CAMERA_I2C_ADDRESS}")
        return True
    except (IOError, FileNotFoundError) as e:
        logging.error(f"Failed to communicate on I2C bus {I2C_BUS}: {e}")
        return False

@app.route('/')
def index():
    """The main dashboard page."""
    # Read current config to display it, with error handling
    parser = configparser.ConfigParser()
    
    stream_settings = config.get_stream_settings() or {'service': 'youtube', 'stream_key': '', 'custom_url': ''}
    gear_indicator_status = True
    try:
        gear_indicator_status = config.get_gear_indicator_status()
    except Exception as e:
        flash(f"Error reading config file: {e}")

    # Get the status of the main streaming service
    service_status = run_command(f"systemctl show -p ActiveState --value {STREAM_SERVICE}")

    # Check if the SD card is mounted and get a list of recordings
    sd_card_mounted = os.path.ismount(SD_CARD_MOUNT_POINT)
    recordings = []
    if sd_card_mounted:
        # Ensure the recordings subdirectory exists
        Path(RECORDINGS_DIRECTORY).mkdir(exist_ok=True)
        recordings = sorted(
            [f for f in os.listdir(RECORDINGS_DIRECTORY) if f.endswith('.mkv')],
            reverse=True
        )

    all_gears = config.GEARS
    enabled_gears = config.get_enabled_gears()

    overlay_elements_status = {
        element: config.get_overlay_element_status(element)
        for element in config.OVERLAY_ELEMENTS
    }

    mumble_settings = config.get_mumble_settings()

    return render_template('index.html',
                           stream_settings=stream_settings,
                           gear_indicator_status=gear_indicator_status,
                           service_status=service_status,
                           recordings=recordings,
                           sd_card_mounted=sd_card_mounted,
                           all_gears=all_gears,
                           enabled_gears=enabled_gears,
                           overlay_elements=config.OVERLAY_ELEMENTS,
                           overlay_elements_status=overlay_elements_status,
                           mumble_settings=mumble_settings)

@app.route('/save_config', methods=['POST'])
def save_config():
    """Saves the stream key configuration."""
    service = request.form.get('service')
    stream_key = request.form.get('stream_key')
    custom_url = request.form.get('custom_url')

    parser = configparser.ConfigParser()
    parser.read(config.CONFIG_FILE_PATH)

    if not parser.has_section('streaming'):
        parser.add_section('streaming')
    
    parser.set('streaming', 'service', service)
    parser.set('streaming', 'stream_key', stream_key)
    parser.set('streaming', 'custom_url', custom_url)

    if parser.has_section('youtube'):
        parser.remove_section('youtube')

    try:
        with open(config.CONFIG_FILE_PATH, 'w') as configfile:
            parser.write(configfile)
        flash("Stream settings updated successfully!")
    except Exception as e:
        flash(f"Error saving config file: {e}")
    return redirect(url_for('index'))


@app.route('/upload_asset', methods=['POST'])
def upload_asset():
    """Handles file uploads for assets."""
    if 'file' not in request.files:
        flash('No file part')
        return redirect(url_for('index'))
    file = request.files['file']
    if file.filename == '':
        flash('No selected file')
        return redirect(url_for('index'))
    if file:

        filename = file.filename
        file.save(os.path.join(ASSETS_DIR, filename))
        flash(f"Asset '{filename}' uploaded successfully!")
    return redirect(url_for('index'))

@app.route('/recordings/<filename>')
def download_recording(filename):
    """Provides a download link for a recording."""
    if not os.path.ismount(SD_CARD_MOUNT_POINT):
        flash("Error: SD Card not mounted.")
        return redirect(url_for('index'))
    return send_from_directory(RECORDINGS_DIRECTORY, filename, as_attachment=True)

@app.route('/delete_recording/<filename>')
def delete_recording(filename):
    """Deletes a recording file."""
    if not os.path.ismount(SD_CARD_MOUNT_POINT):
        flash("Error: SD Card not mounted.")
        return redirect(url_for('index'))
    try:
        os.remove(os.path.join(RECORDINGS_DIRECTORY, filename))
        flash(f"Recording '{filename}' deleted.")
    except Exception as e:
        flash(f"Error deleting file: {e}")
    return redirect(url_for('index'))

@app.route('/service/<action>')
def service_control(action):
    """Starts or stops the main streaming service."""
    if action in ['start', 'stop', 'restart']:
        run_command(f"sudo systemctl {action} {STREAM_SERVICE}")
        flash(f"Service command '{action}' sent.")
    else:
        flash("Invalid service action.")
    return redirect(url_for('index'))

@app.route('/camera_led/<action>')
def camera_led_control(action):
    """Turns the camera LED on or off via I2C."""
    if action == 'on':
        if set_camera_led_i2c(on=True):
            flash("Command to turn camera LED ON sent successfully.")
        else:
            flash("Error: Failed to send command to turn camera LED on. Check logs.")
    elif action == 'off':
        if set_camera_led_i2c(on=False):
            flash("Command to turn camera LED OFF sent successfully.")
        else:
            flash("Error: Failed to send command to turn camera LED off. Check logs.")
    else:
        flash("Invalid camera LED action.")
    return redirect(url_for('index'))

@app.route('/connect_wifi', methods=['POST'])
def connect_wifi():
    """Attempts to connect to a Wi-Fi network."""
    ssid = request.form.get('ssid')
    password = request.form.get('password')

    if not ssid:
        flash("Error: No Wi-Fi network selected.")
        return redirect(url_for('index'))

    # First, delete any existing connection profile with the same name to avoid conflicts.
    # We don't need to check the result, as it's okay if it doesn't exist.
    run_command(f"sudo nmcli connection delete '{ssid}'")

    # This command creates a new connection profile without trying to connect immediately.
    # The racecam_network_manager.py script will handle the connection on the next boot.
    command = f"sudo nmcli connection add type wifi con-name '{ssid}' ifname wlan0 ssid '{ssid}' -- wifi-sec.key-mgmt wpa-psk wifi-sec.psk '{password}'"
    result = run_command(command)

    # The "Connection ... successfully added" message is the expected success output.
    if "Error:" not in result:
        flash("Wi-Fi network configured! The device will now reboot to apply the new settings. Please connect to your regular Wi-Fi network and find the device's new IP address.")
        run_command("sudo systemctl reboot")
    else:
        flash(f"Failed to configure Wi-Fi: {result}")
    return redirect(url_for('index'))

@app.route('/save_overlay_settings', methods=['POST'])
def save_overlay_settings():
    """Saves all overlay-related configuration settings from a single form."""
    parser = configparser.ConfigParser()
    parser.read(config.CONFIG_FILE_PATH)

    # --- Handle Gear Indicator Enable/Disable ---
    if not parser.has_section('gear_indicator'):
        parser.add_section('gear_indicator')
    gear_indicator_enabled = request.form.get('gear_indicator_enabled') == 'True'
    parser.set('gear_indicator', 'enabled', str(gear_indicator_enabled))

    # --- Handle Individual Gear Toggles ---
    if not parser.has_section('gears'):
        parser.add_section('gears')
    for gear in config.GEARS:
        is_enabled = gear in request.form
        parser.set('gears', gear, str(is_enabled))

    # --- Handle Other Overlay Element Toggles ---
    if not parser.has_section('overlay_elements'):
        parser.add_section('overlay_elements')
    for element in config.OVERLAY_ELEMENTS:
        is_enabled = element in request.form
        parser.set('overlay_elements', element, str(is_enabled))

    # --- Save to file ---
    try:
        with open(config.CONFIG_FILE_PATH, 'w') as configfile:
            parser.write(configfile)
        flash("Overlay settings updated successfully!")
    except Exception as e:
        flash(f"Error saving config file: {e}")
    return redirect(url_for('index'))

@app.route('/save_mumble_settings', methods=['POST'])
def save_mumble_settings():
    """Saves Mumble client configuration."""
    parser = configparser.ConfigParser()
    parser.read(config.CONFIG_FILE_PATH)
    if not parser.has_section('mumble'):
        parser.add_section('mumble')

    parser.set('mumble', 'enabled', str(request.form.get('mumble_enabled') == 'on'))
    parser.set('mumble', 'host', request.form.get('mumble_host', ''))
    parser.set('mumble', 'port', request.form.get('mumble_port', '64738'))
    parser.set('mumble', 'user', request.form.get('mumble_user', 'Racecam'))
    parser.set('mumble', 'password', request.form.get('mumble_password', ''))

    try:
        with open(config.CONFIG_FILE_PATH, 'w') as configfile:
            parser.write(configfile)
        flash("Mumble settings updated successfully!")
    except Exception as e:
        flash(f"Error saving Mumble config: {e}")
    return redirect(url_for('index'))

if __name__ == '__main__':
    # Ensure necessary directories exist
    Path(ASSETS_DIR).mkdir(exist_ok=True)

    
    # Run the web server
    app.run(host='0.0.0.0', port=5000, debug=True)
