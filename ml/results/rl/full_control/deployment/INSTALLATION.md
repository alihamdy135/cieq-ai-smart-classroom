1. Copy this directory to the Pi 3 Model B+ and install NumPy with python3 -m pip install numpy.
2. Set CIEQ_POLICY_MANIFEST to policy_manifest.json and CIEQ_TIMEZONE to the classroom timezone.
3. Run the edge service in shadow mode. Keep CIEQ_PHYSICAL_OUTPUTS unset; the candidate failed the safety gate.
4. Confirm sensor masks, actuator readiness, manifest version, and parity report in telemetry.
5. Physical commissioning needs relay interface/polarity/supply checks, servo endpoint/power checks, measured pin map, and supervised manual verification.
