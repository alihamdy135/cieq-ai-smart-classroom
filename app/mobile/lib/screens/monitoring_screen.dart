import 'package:flutter/material.dart';

import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';

/// Read-only display of reported measurements and acknowledged output states.
/// Missing values stay unavailable; commanded states are not physical feedback.
class MonitoringScreen extends StatelessWidget {
  const MonitoringScreen({
    super.key,
    required this.current,
    required this.device,
    required this.cachedAt,
    this.medianDeliveryAgeMs,
    this.p95DeliveryAgeMs,
  });

  final TelemetryReading current;
  final Map<String, dynamic> device;
  final DateTime? cachedAt;
  final int? medianDeliveryAgeMs;
  final int? p95DeliveryAgeMs;

  @override
  Widget build(BuildContext context) {
    final recorded = current.recordedAt;
    final stale = current.stale || !deviceOnline;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        Text(
          'Classroom readings',
          style: Theme.of(context).textTheme.headlineMedium,
        ),
        const SizedBox(height: 6),
        Text(
          recorded == null
              ? 'Waiting for the first Pi telemetry event.'
              : 'Room ${current.roomId} · ${current.source} · measured ${formatTimestampMillis(recorded)}',
          style: const TextStyle(color: Colors.white60, fontSize: 12),
        ),
        if (cachedAt != null)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(
              stale
                  ? 'Cached reading · controls are not available in this monitoring app.'
                  : 'Last app sync ${cachedAt!.toLocal()}',
              style: TextStyle(
                color: stale ? CieqPalette.amber : CieqPalette.mint,
                fontSize: 11,
              ),
            ),
          ),
        if (recorded != null) ...[
          const SizedBox(height: 4),
          Text(
            'Server received ${formatTimestampMillis(current.receivedAt)} · server ingest ${current.serverDeliveryLatencyMs == null ? 'unavailable' : '${current.serverDeliveryLatencyMs!.round()} ms'}',
            style: const TextStyle(color: Colors.white54, fontSize: 10),
          ),
          if (deviceOnline && current.clockSynced)
            Text(
              'Observed-to-app age ${DateTime.now().toUtc().difference(recorded.toUtc()).inMilliseconds.clamp(0, 86400000)} ms · recent median ${medianDeliveryAgeMs == null ? '—' : '$medianDeliveryAgeMs ms'} · P95 ${p95DeliveryAgeMs == null ? '—' : '$p95DeliveryAgeMs ms'}',
              style: const TextStyle(color: Colors.white54, fontSize: 10),
            ),
        ],
        const SizedBox(height: 14),
        LayoutBuilder(
          builder: (context, constraints) {
            final columns = constraints.maxWidth >= 900
                ? 3
                : constraints.maxWidth >= 560
                ? 2
                : 1;
            final width = (constraints.maxWidth - (columns - 1) * 10) / columns;
            return Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                SizedBox(
                  width: width,
                  child: _MetricCard(
                    'Temperature',
                    current.temperatureC,
                    '°C',
                    current.quality['temperature_c'],
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _MetricCard(
                    'Air quality',
                    current.gasIndex,
                    '% relative index',
                    current.quality['gas_index'],
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _MetricCard(
                    'Illuminance',
                    current.illuminanceLux,
                    'lux',
                    current.quality['light_lux'],
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _MetricCard(
                    'Sound level',
                    current.soundPercentage,
                    '% relative index',
                    current.quality['sound_percentage'],
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _MetricCard(
                    'Pressure',
                    current.pressureHpa,
                    'hPa',
                    current.quality['pressure_hpa'],
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _TextCard(
                    'Motion',
                    current.motionRecent == null
                        ? 'Unknown'
                        : current.motionRecent!
                        ? 'Detected'
                        : 'No motion',
                    current.quality['motion_recent'],
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _OutputCard(
                    'Fan',
                    current.actuatorCommandLabel(0),
                    current.isVirtualActuator(0)
                        ? 'Software command only; no physical action.'
                        : 'GPIO command state only; no fan rotation or load feedback.',
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _OutputCard(
                    'LED Strip',
                    current.actuatorCommandLabel(1),
                    current.isVirtualActuator(1)
                        ? 'Software command only; no physical action.'
                        : 'GPIO command state only; no LED load feedback.',
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _OutputCard(
                    'Window 1',
                    current.actuatorCommandLabel(2),
                    current.isVirtualActuator(2)
                        ? 'Software command only; no physical action.'
                        : 'Servo target only; mechanical window position is not measured.',
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _OutputCard(
                    'Window 2',
                    current.actuatorCommandLabel(3),
                    current.isVirtualActuator(3)
                        ? 'Software command only; no physical action.'
                        : 'Servo target only; mechanical window position is not measured.',
                  ),
                ),
              ],
            );
          },
        ),
        const SizedBox(height: 12),
        _StatusCard(device: device, reading: current),
      ],
    );
  }

  bool get deviceOnline => device['online'] == true;
}

class _MetricCard extends StatelessWidget {
  const _MetricCard(this.label, this.value, this.unit, this.quality);
  final String label;
  final double? value;
  final String unit;
  final String? quality;
  @override
  Widget build(BuildContext context) => _Card(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(color: Colors.white70)),
        const SizedBox(height: 12),
        Text(
          value == null ? 'Unavailable' : '${value!.toStringAsFixed(1)} $unit',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        const SizedBox(height: 6),
        Text(
          'Sensor: ${quality ?? 'missing'}',
          style: const TextStyle(color: Colors.white54, fontSize: 11),
        ),
      ],
    ),
  );
}

class _TextCard extends StatelessWidget {
  const _TextCard(this.label, this.value, this.quality);
  final String label, value;
  final String? quality;
  @override
  Widget build(BuildContext context) => _Card(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(color: Colors.white70)),
        const SizedBox(height: 12),
        Text(value, style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 6),
        Text(
          'Sensor: ${quality ?? 'missing'}',
          style: const TextStyle(color: Colors.white54, fontSize: 11),
        ),
      ],
    ),
  );
}

class _OutputCard extends StatelessWidget {
  const _OutputCard(this.label, this.state, this.note);
  final String label, state, note;
  @override
  Widget build(BuildContext context) => _Card(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(color: Colors.white70)),
        const SizedBox(height: 12),
        Text(state, style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 6),
        Text(note, style: const TextStyle(color: Colors.white54, fontSize: 11)),
      ],
    ),
  );
}

class _StatusCard extends StatelessWidget {
  const _StatusCard({required this.device, required this.reading});
  final Map<String, dynamic> device;
  final TelemetryReading reading;
  @override
  Widget build(BuildContext context) => _Card(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'Raspberry Pi status',
          style: Theme.of(context).textTheme.titleMedium,
        ),
        const SizedBox(height: 8),
        Text(
          device['online'] == true
              ? 'Online'
              : 'Offline / not recently heard from',
        ),
        const SizedBox(height: 4),
        Text(
          reading.actuatorRuntimeStatus,
          style: const TextStyle(color: Colors.white54, fontSize: 11),
        ),
        if (device['last_contact_at'] != null)
          Text(
            'Last contact: ${device['last_contact_at']}',
            style: const TextStyle(color: Colors.white54, fontSize: 11),
          ),
      ],
    ),
  );
}

class _Card extends StatelessWidget {
  const _Card({required this.child});
  final Widget child;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(15),
      border: Border.all(color: CieqPalette.border),
    ),
    child: child,
  );
}
