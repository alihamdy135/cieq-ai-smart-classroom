#!/usr/bin/env python3
"""CIEQ-AI Raspberry Pi 3 B+ telemetry and command bridge.

Local safety policy runs on the Pi even when the Vercel API is unavailable.
Sensor addresses, GPIO pins, active-low relay logic, and microphone calibration
must match the actual wiring before enabling outputs.
"""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request

from adafruit_ads1x15.analog_in import AnalogIn
import adafruit_ads1x15.ads1115 as ADS
import adafruit_bh1750
import adafruit_bme280
import adafruit_ssd1306
import board
from gpiozero import MotionSensor, OutputDevice
from PIL import Image, ImageDraw, ImageFont

API_BASE = os.environ.get("CIEQ_API_BASE_URL", "https://YOUR_VERCEL_PROJECT.vercel.app/api").rstrip("/")
DEVICE_KEY = os.environ.get("DEVICE_API_KEY", "")
ROOM_ID = os.environ.get("CIEQ_ROOM_ID", "classroom-01")
DEVICE_ID = os.environ.get("CIEQ_DEVICE_ID", "pi3b-plus-01")
INTERVAL_SECONDS = int(os.environ.get("CIEQ_INTERVAL_SECONDS", "10"))
EMPTY_GRACE_SECONDS = int(os.environ.get("CIEQ_EMPTY_GRACE_SECONDS", "300"))
NOISE_DB_CALIBRATION_OFFSET = float(os.environ.get("NOISE_DB_CALIBRATION_OFFSET", "0"))
PIR_BCM_PIN = int(os.environ.get("PIR_BCM_PIN", "17"))
RELAY_ACTIVE_LOW = os.environ.get("RELAY_ACTIVE_LOW", "true").lower() == "true"
MODEL_PATH = Path(__file__).with_name("model.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("cieq-agent")


def open_hardware():
    i2c = board.I2C()
    bme = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=int(os.environ.get("BME280_ADDRESS", "0x76"), 0))
    light = adafruit_bh1750.BH1750(i2c, address=int(os.environ.get("BH1750_ADDRESS", "0x23"), 0))
    ads = ADS.ADS1115(i2c, address=int(os.environ.get("ADS1115_ADDRESS", "0x48"), 0))
    ads.gain = 1
    gas = AnalogIn(ads, ADS.P0)
    pir = MotionSensor(PIR_BCM_PIN)
    try:
        oled = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=int(os.environ.get("OLED_ADDRESS", "0x3C"), 0))
        oled.fill(0); oled.show()
    except Exception as exc:
        LOG.warning("OLED unavailable; telemetry continues: %s", exc)
        oled = None
    # Set the GPIOs to match the wiring. Relays are initialized OFF.
    fan = OutputDevice(int(os.environ.get("FAN_RELAY_BCM_PIN", "5")), active_high=not RELAY_ACTIVE_LOW, initial_value=False)
    warm = OutputDevice(int(os.environ.get("WARM_LED_RELAY_BCM_PIN", "6")), active_high=not RELAY_ACTIVE_LOW, initial_value=False)
    cool = OutputDevice(int(os.environ.get("COOL_LED_RELAY_BCM_PIN", "13")), active_high=not RELAY_ACTIVE_LOW, initial_value=False)
    buzzer_pins = [int(x) for x in os.environ.get("BUZZER_BCM_PINS", "22,23,24,25").split(",")]
    buzzers = [OutputDevice(pin, active_high=True, initial_value=False) for pin in buzzer_pins]
    return bme, light, gas, pir, oled, {"fan": fan, "warm": warm, "cool": cool, "buzzers": buzzers, "mute": False}


def load_model() -> dict:
    with MODEL_PATH.open("r", encoding="utf-8") as file:
        model = json.load(file)
    if model.get("features") != ["temperature_c", "humidity_pct", "illuminance_lux", "noise_dba", "mq135_adc_raw", "occupied"]:
        raise ValueError("Model features do not match the Pi sensor payload.")
    return model


def _tree_probability(tree: dict, features: list[float]) -> list[float]:
    node = tree
    while "feature" in node:
        node = node["left"] if features[node["feature"]] <= node["threshold"] else node["right"]
    counts = node["counts"]
    total = sum(counts) + len(counts)
    return [(count + 1) / total for count in counts]


def classify(model: dict, reading: dict) -> tuple[str, float, dict]:
    features = [reading["temperatureC"], reading["humidityPct"], reading["illuminanceLux"],
                reading["noiseDbA"], reading["mq135AdcRaw"], 1 if reading["occupied"] else 0]
    probabilities = [0.0] * len(model["classes"])
    for tree in model["trees"]:
        values = _tree_probability(tree, features)
        for index, value in enumerate(values):
            probabilities[index] += value / len(model["trees"])
    predicted = max(range(len(probabilities)), key=probabilities.__getitem__)
    return model["classes"][predicted], probabilities[predicted], dict(zip(model["classes"], probabilities))


def update_oled(display, reading: dict) -> None:
    if display is None:
        return
    image = Image.new("1", (display.width, display.height))
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    lines = [
        f"CIEQ-AI  {reading.get('qualityLabel', 'No model')}",
        f"Temp {reading['temperatureC']:.1f} C  RH {reading['humidityPct']:.0f}%",
        f"Light {reading['illuminanceLux']:.0f} lux",
        f"Noise {reading['noiseDbA']:.0f} dB*",
        f"Air ADC {reading['mq135AdcRaw']:.0f}",
        "Room occupied" if reading["occupied"] else "Room empty",
    ]
    for row, text in enumerate(lines):
        draw.text((0, row * 10), text, font=font, fill=255)
    display.image(image)
    display.show()


def read_audio_dbfs() -> float:
    """Return RMS dBFS from ALSA capture; this is not calibrated dBA by itself."""
    device = os.environ.get("ALSA_CAPTURE_DEVICE", "plughw:1,0")
    try:
        raw = subprocess.check_output(
            ["arecord", "-D", device, "-q", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "1", "-t", "raw"],
            timeout=3,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        LOG.warning("INMP441 capture unavailable: %s", exc)
        return -60.0
    count = len(raw) // 2
    if count == 0:
        return -60.0
    samples = [int.from_bytes(raw[i * 2:i * 2 + 2], "little", signed=True) for i in range(count)]
    rms = math.sqrt(sum(float(x * x) for x in samples) / count)
    return 20 * math.log10(max(rms, 1.0) / 32768.0)


def sample(bme, light, gas, pir) -> dict:
    dbfs = read_audio_dbfs()
    # Configure the offset after calibration with a reference sound meter.
    # INMP441 still needs A-weighting/calibration to be a valid dBA reading.
    db_a_estimate = max(0.0, min(130.0, dbfs + NOISE_DB_CALIBRATION_OFFSET))
    return {
        "roomId": ROOM_ID,
        "deviceId": DEVICE_ID,
        "recordedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "temperatureC": round(float(bme.temperature), 2),
        "humidityPct": round(float(bme.relative_humidity), 2),
        "illuminanceLux": round(float(light.lux), 1),
        "noiseDbA": round(db_a_estimate, 1),
        "mq135AdcRaw": max(0, min(32767, int(gas.value))),
        "occupied": bool(pir.is_active),
        "movementDetected": bool(pir.motion_detected),
        "buzzerCorner": 0,
    }


def request_json(path: str, method: str = "GET", body: dict | None = None):
    if not DEVICE_KEY:
        raise RuntimeError("Set DEVICE_API_KEY in the service environment.")
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(API_BASE + path, data=data, method=method,
        headers={"X-Device-Key": DEVICE_KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode())


def apply_local_policy(reading: dict, relays: dict) -> None:
    """Basic fail-safe local behavior; refine thresholds after classroom trials."""
    occupied = reading["occupied"]
    temp = reading["temperatureC"]
    lux = reading["illuminanceLux"]
    override = relays.get("override")
    if override:
        relays["fan"].value = int(override.get("fanPercent", 0)) >= 50
        relays["warm"].value = int(override.get("warmLedPercent", 0)) >= 50
        relays["cool"].value = int(override.get("coolLedPercent", 0)) >= 50
        relays["mute"] = bool(override.get("muteBuzzers", False))
    else:
        relays["fan"].value = bool(occupied and temp >= 26.0)
        # Relay channels are binary. Smooth dimming requires MOSFET/PWM drivers.
        relays["warm"].value = bool(occupied and lux < 300)
        relays["cool"].value = bool(occupied and lux < 180)
    # With one microphone, warn at all corners; directional alerting needs
    # synchronized corner microphones and source localization.
    warn = bool(occupied and not relays.get("mute", False) and reading["noiseDbA"] >= float(os.environ.get("NOISE_WARNING_THRESHOLD_DBA", "65")))
    for buzzer in relays["buzzers"]:
        buzzer.value = warn


def poll_command(relays: dict) -> None:
    response = request_json(f"/device/commands?roomId={ROOM_ID}")
    command = response.get("command")
    if not command:
        return
    # A relay only supports ON/OFF. This prototype thresholds slider settings;
    # it must not be treated as fan speed or LED dimming until drivers are fitted.
    relays["fan"].value = int(command.get("fanPercent", 0)) >= 50
    relays["warm"].value = int(command.get("warmLedPercent", 0)) >= 50
    relays["cool"].value = int(command.get("coolLedPercent", 0)) >= 50
    relays["mute"] = bool(command.get("muteBuzzers", False))
    relays["override"] = command
    try:
        request_json("/device/commands/ack", "POST", {"commandId": command["_id"], "status": "applied", "note": "Relay outputs are binary."})
    except (urllib.error.URLError, TimeoutError, KeyError) as exc:
        LOG.warning("Command applied locally but its acknowledgement failed: %s", exc)
    LOG.info("Applied cloud command %s using binary relay outputs", command.get("_id", ""))


def main() -> None:
    bme, light, gas, pir, oled, relays = open_hardware()
    model = load_model()
    occupied_until = 0.0
    LOG.info("CIEQ-AI agent started for %s; local policy remains active offline", ROOM_ID)
    while True:
        try:
            reading = sample(bme, light, gas, pir)
            if reading["movementDetected"]:
                occupied_until = time.monotonic() + EMPTY_GRACE_SECONDS
            reading["occupied"] = time.monotonic() < occupied_until
            label, confidence, probabilities = classify(model, reading)
            reading["qualityLabel"] = label
            reading["qualityConfidence"] = round(confidence, 4)
            reading["qualityProbabilities"] = probabilities
            reading["modelVersion"] = model.get("version", "unknown")
            apply_local_policy(reading, relays)
            reading["fanOn"] = bool(relays["fan"].value)
            reading["warmLedOn"] = bool(relays["warm"].value)
            reading["coolLedOn"] = bool(relays["cool"].value)
            reading["buzzersActive"] = any(bool(buzzer.value) for buzzer in relays["buzzers"])
            update_oled(oled, reading)
            LOG.info("T %.1f C | RH %.0f%% | Lux %.0f | sound estimate %.1f | ADC %d | occupied=%s",
                     reading["temperatureC"], reading["humidityPct"], reading["illuminanceLux"],
                     reading["noiseDbA"], reading["mq135AdcRaw"], reading["occupied"])
            try:
                request_json("/telemetry", "POST", reading)
                poll_command(relays)
            except (urllib.error.URLError, TimeoutError, RuntimeError) as exc:
                LOG.warning("Cloud unavailable; local automatic control continues: %s", exc)
        except Exception:
            LOG.exception("Sensor loop error; outputs remain at their last safe state")
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()

