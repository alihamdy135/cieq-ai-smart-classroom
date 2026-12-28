# Raspberry Pi setup and commissioning

This procedure is for the supplied Raspberry Pi OS Lite 32-bit Pi 3B+ and the current final profile. The supplied SSH target is `new@10.42.0.55`; the code directory is `/home/new/cieq-integration`; the requested venv is `/home/new/cieq-ai-smart-classroom/.venv`. This environment could not open an SSH socket to that host, so all Pi facts and physical tests remain unverified.

## 1. Verify the Pi before changing it

From a laptop on the same network:

```bash
ssh new@10.42.0.55 'hostname; id; uname -m; cat /etc/os-release; df -h /; date -u; timedatectl status; command -v nmcli; command -v vcgencmd && vcgencmd get_throttled'
```

Record the actual host/user, architecture (`armv7l` expected for 32-bit), Raspberry Pi OS release, free space, UTC synchronization, NetworkManager state and power flags. Do not infer these from the laptop. Do not expose SSH publicly. Keep Ethernet or local console available before Wi-Fi changes.

If the command cannot connect, stop here and verify the host, routing and Pi power locally. Do not repeatedly try unknown passwords or change the Pi network remotely without another access path.

## 2. Wi-Fi `Shepl`, country `EG`, and recovery

On the Pi, first confirm NetworkManager is present and owns `wlan0`:

```bash
nmcli general status
nmcli device status
```

With Ethernet/console still connected, set country and connect with an interactive prompt:

```bash
sudo raspi-config nonint do_wifi_country EG
sudo nmcli radio wifi on
sudo nmcli --ask device wifi connect 'Shepl' ifname wlan0
nmcli -f NAME,TYPE,AUTOCONNECT connection show
sudo nmcli connection modify 'Shepl' connection.autoconnect yes
nmcli -f GENERAL.STATE,IP4.ADDRESS,IP4.GATEWAY device show wlan0
ip route
getent hosts cieq-ai-backend.vercel.app
curl --fail --silent --show-error https://cieq-ai-backend.vercel.app/api/v1/health
```

If the connection profile name differs from `Shepl`, inspect it and use the actual name. `--ask` prompts for the Wi-Fi password; do not paste it in the shell command or record it in logs, screenshots, `.env`, or Git. After one authentication failure, stop and confirm the password with the owner before trying again. Reboot only while Ethernet/console remains available, then verify autoconnect, address, gateway, DNS and HTTPS again. Check offline queueing by disconnecting only internet access while preserving local access.

## 3. Enable I2C and check the ADS1115 sound input

Before changing overlays, inspect the installed OS documentation and actual cards:

```bash
sudo raspi-config nonint do_i2c 0
ls -l /boot/firmware/overlays/README /boot/overlays/README 2>/dev/null
arecord -l
aplay -l
```

Reboot if I2C was newly enabled, then run `i2cdetect -y 1`. Confirm expected addresses `0x76` (BMP280), `0x23` (BH1750) and `0x48` (ADS1115). Check board voltage compatibility before scanning a bus with connected devices.

The final profile in the attached brief uses an analog sound module connected to ADS1115 A1. The existing runtime reports a relative 0–100 index from 0.14–3.8 V only after the external divider ratio is verified. It does not record PCM or claim calibrated dBA. If the physical installation instead uses an INMP441/I2S microphone, this analog A1 path does not verify it; the installed Pi overlay and ALSA capture path need separate commissioning before changing the driver profile.

## 4. Install edge dependencies

Use OS packages for board and system components, then the provided pip pins in the existing venv. Verify ARM package installation on the Pi itself:

```bash
sudo apt update
sudo apt install -y python3-venv python3-numpy python3-gpiozero i2c-tools alsa-utils
python3 -m venv --system-site-packages /home/new/cieq-ai-smart-classroom/.venv
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m pip install --upgrade pip
cd /home/new/cieq-integration
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m pip install -r edge/requirements-pi.lock
```

No PyTorch installation is needed on the Pi. Keep credentials out of the source tree. Prepare the service account and config only after reviewing the actual board and connected wiring:

```bash
sudo useradd --system --home /var/lib/cieq --create-home --shell /usr/sbin/nologin cieq-edge
sudo usermod -aG i2c,gpio,audio cieq-edge
sudo install -d -o root -g cieq-edge -m 0750 /etc/cieq
sudo install -o root -g cieq-edge -m 0640 edge/config/hardware.example.json /etc/cieq/hardware.json
sudo install -o root -g root -m 0600 /dev/null /etc/cieq/edge.env
```

Fill `/etc/cieq/hardware.json` only with values verified on this hardware. Measure and record separate ADS1115 A0/A1 divider ratios and input ceilings, MQ direction and range calibration, sound module range, relay 3.3 V compatibility/polarity, relay and servo supplies, and safe servo pulse widths/angles. The checked-in example intentionally leaves these unknown. The edge env file must hold the HTTPS API base, room/device ID, raw device token and local SQLite path; keep it root-owned and never commit it. Use a scoped/revocable device credential.

## 5. Read-only sensor checks and 5/10/60/45-second service

All following hardware reads are sensor-only. Run from the repository root. Each command prints values, quality and sample metadata; a missing reading fails or remains explicitly unavailable. Use the combined `sample` once after the independent checks:

```bash
cd /home/new/cieq-integration
export CIEQ_DB_PATH=/var/lib/cieq/edge.sqlite3
export CIEQ_HARDWARE_CONFIG=/etc/cieq/hardware.json
export CIEQ_MODE=physical
export CIEQ_PHYSICAL_SENSORS=1

/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq test-i2c
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq test-sensor bmp280 --physical
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq test-sensor bh1750 --physical
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq test-sensor ads1115 --physical
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq test-sensor mq135 --physical
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq test-sensor pir --physical
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq test-sensor sound --physical
/home/new/cieq-ai-smart-classroom/.venv/bin/python -m edge.cieq sample
```

`bmp280` reports temperature and pressure separately. `mq135` cannot pass relative-index calibration until the divider and direction calibration are verified. `sound` cannot pass until its A1 divider is verified. PIR CLI output shows the instantaneous input only as a diagnostic; the runtime uses motion history and grace. The combined sample writes one local event/outbox entry and reports whether its source is physical.

The service example is `edge/systemd/cieq-edge.service.example`; it starts with mock defaults. Only after successful read-only tests should the Pi operator install a local service override that sets `CIEQ_MODE=physical` and `CIEQ_PHYSICAL_SENSORS=1`. Keep output enable and local manual arming unset. The configured loops are 5-second sensor acquisition, 10-second event storage, 60-second shadow inference/proposal, and 45-second sync/config/command polling.

## 6. Relay and servo power checks, then supervised unloaded tests

The current pins from the attached brief are fan relay BCM22 (physical 15), LED relay BCM27 (physical 13), servo 1 BCM12 (physical 32), and servo 2 BCM16 (physical 36). Verify each against the physical wiring before running anything. Before testing any output, inspect `vcgencmd get_throttled`; active undervoltage blocks driver initialization. Investigate historical undervoltage. Verify that each relay board accepts 3.3 V GPIO signals, identify active-high/active-low polarity with loads disconnected, verify the fan and LED external supply ratings and relay contact ratings, and confirm relays remain inactive at boot. Keep fan, strip and servo loads on correctly rated separate supplies. Verify the local power disconnect.

With a person physically supervising the Pi and fan/LED loads disconnected for polarity checks, use an interactive Pi terminal for each relay check:

```bash
python3 -m edge.cieq test-actuator fan --target on --confirm-physical
python3 -m edge.cieq test-actuator fan --target off --confirm-physical
python3 -m edge.cieq test-actuator light --target on --confirm-physical
python3 -m edge.cieq test-actuator light --target off --confirm-physical
```

For servos, keep horns/linkages unloaded, check clearance, measure safe endpoints, and record pulse widths and angles in the protected Pi configuration. Never assume 0°/180° are safe. Test each window individually:

```bash
export CIEQ_PHYSICAL_OUTPUTS=1
export CIEQ_SUPERVISED_CONFIRMATION=SUPERVISED_HARDWARE_READY
python3 -m edge.cieq test-actuator window1 --target open --unloaded --confirm-physical
```

The CLI asks for exact confirmation text, checks power flags, and requires measured endpoints and external servo power. After each individual test passes, run both servos together with `python3 -m edge.cieq test-actuator both-windows --target open --unloaded --confirm-physical`. Test all four outputs together only after each path is commissioned: `python3 -m edge.cieq test-actuator all --unloaded --confirm-physical`. The combined sensor/output check is `python3 -m edge.cieq test-system --confirm-physical`; remain at the local disconnect throughout. None of these commands was run here. No automatic mode is enabled. GPIO relay state is not proof that a fan/strip load works, and a servo angle is not a confirmed window position.

## 7. Inspect and recover

```bash
python3 -m edge.cieq status
python3 -m edge.cieq diagnose
python3 -m edge.cieq sync --once
journalctl -u cieq-edge --since '1 hour ago' --no-pager
```

The SQLite outbox retains unacknowledged events and retries after network recovery. A command received before a Pi restart is not repeated if execution state is ambiguous; it is acknowledged as fault with unknown window positions. Stop the service and safely isolate servo power if output behavior, heat, rail voltage, sensor timing or emergency disable is unexpected.
