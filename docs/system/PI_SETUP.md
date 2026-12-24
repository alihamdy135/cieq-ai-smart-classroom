# Raspberry Pi setup and commissioning notes

This is an operator procedure for the already-installed Raspberry Pi OS Lite 32-bit image. It was not run against a physical Pi during this work. Keep Ethernet or local console available before changing wireless settings so the only SSH path is not cut off.

## Inventory and access checks

From the laptop, use the actual known host and account. Do not guess credentials or repeatedly retry an unknown password.

```bash
getent hosts cieq-pi.local pi.local
ssh -o BatchMode=yes <known-user>@<known-host> 'uname -m; cat /etc/os-release; df -h /; date -u; timedatectl status'
```

On the Pi, record the SSH username/host, `armv7l` architecture, OS release, free disk, synchronized UTC time, and (if available) `vcgencmd get_throttled`. Confirm SSH is key-authenticated and restricted to the trusted network. Do not expose port 22 publicly. Keep a record of the actual results in the hardware test report.

## Wi-Fi `Shepl` and Egypt regulatory country

Only do this while Ethernet/console access is available. First confirm NetworkManager is installed and owns the interface (`nmcli general status`, `nmcli device status`). Do not switch network managers or disable the current path based on assumptions.

```bash
sudo raspi-config nonint do_wifi_country EG
sudo nmcli radio wifi on
sudo nmcli --ask device wifi connect 'Shepl' ifname wlan0
nmcli -f NAME,TYPE,AUTOCONNECT connection show
sudo nmcli connection modify 'Shepl' connection.autoconnect yes
nmcli -f GENERAL.STATE,IP4.ADDRESS,IP4.GATEWAY device show wlan0
ip route
getent hosts example.com
curl --fail --silent --show-error https://<approved-api-host>/api/v1/health
```

`--ask` requests the Wi-Fi password interactively; do not place it in a command argument, shell history, log, `.env`, screenshot, or repository. If the SSID profile is named differently, inspect `nmcli connection show` and use that actual profile name. If authentication fails once, stop and confirm the password with the owner before another attempt. Keep Ethernet up through Wi-Fi validation. After a supervised reboot, verify Wi-Fi autoconnect, assigned address, gateway, DNS, and HTTPS health again. Record offline behavior separately by removing only internet access while retaining local access.

## I2C, I2S and sensors

Record current boot configuration and installed overlay documentation before changing it:

```bash
sudo raspi-config nonint get_i2c
ls -l /boot/firmware/overlays/README /boot/overlays/README 2>/dev/null
arecord -l
aplay -l
```

Enable I2C using the supported Raspberry Pi OS configuration tool, reboot, then use `i2cdetect -y 1` only after confirming all connected boards tolerate the bus voltage. Do not assume `dtparam=i2s=on` creates an ALSA card. Choose a dual-microphone overlay only when the installed OS overlay README and the microphone board’s channel-select wiring confirm the supported configuration. Then verify `arecord -l` and a bounded stereo capture to a discarded stream. The app stores only calculated left/right dBFS values; it does not store or transmit PCM. dBFS is not calibrated SPL.

The current code has addresses in `edge/config/hardware.example.json`: BMP280 `0x76` (fallback `0x77`), BH1750 `0x23`, ADS1115 `0x48`, and PCA9685 `0x40`. Confirm actual addresses on the assembled bus. The DHT11, PIR, MQ-135, display, microphone, relay, servo and switch wiring still needs sensor-by-sensor commissioning.

## Software and restricted service

Use Raspberry Pi OS packages for board access and NumPy where required; keep Python dependencies in a versioned virtual environment. The ARM pin list is in `edge/requirements-pi.lock`. Check that every selected package has an armhf wheel or builds cleanly on the Pi before recording installation as passed. No PyTorch installation is needed on the Pi.

Create a dedicated `cieq-edge` service user. Store the hardware configuration under `/etc/cieq/hardware.json` with root ownership and only the service group able to read it. Store credentials in `/etc/cieq/edge.env`, root-owned with mode `0600`; put the raw device token there only on the Pi, not in the repository. Add only the verified `i2c`, `gpio`, and `audio` groups the driver actually needs. See `edge/systemd/cieq-edge.service.example` for filesystem and restart restrictions.

Start with `CIEQ_MODE=mock`. For read-only physical sensor acquisition, first inspect the code and wiring, then set `CIEQ_MODE=physical` and `CIEQ_PHYSICAL_SENSORS=1` only under supervised commissioning. The service still records only shadow proposals. Physical outputs remain disabled, and `cieq test-actuator` intentionally returns blocked.

## Rollback and safety

Preserve the existing boot/network configuration before edits. Keep Ethernet or console until Wi-Fi has survived reboot. Do not change I2S overlays or output wiring by remote guesswork. On any unexpected switch state, output initialization, undervoltage, overheating, repeated sensor timeouts, or unavailable local disable, stop the service and disconnect actuator power safely under supervision. Never repeatedly restart a servo against a blocked mechanism.
