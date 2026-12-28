# CIEQ four-output edge runtime

The edge runtime supports `[fan, light, window1, window2]` in that exact order. The live default is shadow mode: sensors, model proposals, safety-filtered requests, blocked actions, SQLite events and sync are separate from actual output acknowledgements. No automatic actuator mode is enabled.

## Laptop mock run

```bash
export CIEQ_DB_PATH=/tmp/cieq-edge-demo.sqlite3
python3 -m edge.cieq status
python3 -m edge.cieq test-i2c
python3 -m edge.cieq test-sensor bmp280
python3 -m edge.cieq test-sensor bh1750
python3 -m edge.cieq test-sensor ads1115
python3 -m edge.cieq test-sensor mq135
python3 -m edge.cieq test-sensor pir
python3 -m edge.cieq test-sensor sound
python3 -m edge.cieq sample
python3 -m unittest discover -s edge/tests -v
```

Mock sensor outputs and actuators are explicitly simulated and never open GPIO/I2C. The analog sound field is a relative A1 index and not dBA. The candidate PPO artifact is loaded only for shadow inference and is not deployable. The deterministic condition controller records separate rule proposals; its proposals do not enable physical GPIO execution.

## Pi operation and output gates

See [PI_SETUP.md](../docs/system/PI_SETUP.md) for installation and on-device steps. `CIEQ_PHYSICAL_SENSORS=1` enables sensor reads only. Physical outputs also require each channel's local hardware config readiness, `CIEQ_PHYSICAL_OUTPUTS=1`, the exact supervision acknowledgement, and a clean `vcgencmd get_throttled` power check. Relay polarity/interface/external supplies and servo endpoints/power are all false in the checked-in example config. Current targets are fan BCM22, LED BCM27, servo 1 BCM12 and servo 2 BCM16; verify the actual wiring before using them.

Interactive actuator tests are `test-actuator fan|light|window1|window2|both-windows|all`. Relay and servo paths are independently testable; `all` and `test-system` require all four channels ready. Never run those commands remotely. Keep the physical disable and a supervisor beside the hardware. Relay state reports the GPIO command only; a servo angle does not confirm window position.

`run` uses 5-second acquisition, 10-second SQLite telemetry, 60-second shadow inference and 45-second sync/config/command polling by default. Device sync uses authenticated HTTPS and durable retry/outbox events. Use a non-production database and a disposable `CIEQ_DB_PATH` for laptop testing.
