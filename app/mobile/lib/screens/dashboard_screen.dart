import 'package:flutter/material.dart';
import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';
import '../widgets/cieq_charts.dart';
import '../widgets/mobile_noise_monitor.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({
    super.key,
    required this.current,
    required this.readings,
    required this.online,
    required this.isDemo,
    this.settings = const {},
    this.deviceStatus = const {},
    this.notificationEvents = const [],
    this.onMobileNoiseSample,
  });
  final TelemetryReading current;
  final List<TelemetryReading> readings;
  final bool online;
  final bool isDemo;
  final Map<String, dynamic> settings;
  final Map<String, dynamic> deviceStatus;
  final List<Map<String, dynamic>> notificationEvents;
  final MobileNoiseSender? onMobileNoiseSample;

  @override
  Widget build(BuildContext context) {
    final pad = MediaQuery.sizeOf(context).width > 1000 ? 28.0 : 16.0;
    final sensors = <_SensorValue>[
      _SensorValue(
        'Temperature',
        current.temperatureC,
        '°C',
        Icons.thermostat,
        coral,
        (r) => r.temperatureC,
        'temperature_c',
      ),
      _SensorValue(
        'Pressure',
        current.pressureHpa,
        'hPa',
        Icons.compress,
        mint,
        (r) => r.pressureHpa,
        'pressure_hpa',
      ),
      _SensorValue(
        'Light',
        current.illuminanceLux,
        'lux',
        Icons.wb_sunny_outlined,
        amber,
        (r) => r.illuminanceLux,
        'light_lux',
      ),
      _SensorValue(
        'Gas index',
        current.gasIndex,
        'relative',
        Icons.air_outlined,
        const Color(0xFFD18DFF),
        (r) => r.gasIndex,
        'gas_index',
      ),
      _SensorValue(
        'MQ-135 / ADS voltage',
        current.gasAdcVoltageV,
        'V at ADS input',
        Icons.bolt_outlined,
        amber,
        (r) => r.gasAdcVoltageV,
        'gas_index',
      ),
      _SensorValue(
        'Noise · left',
        current.noiseLeftDbfs,
        'dBFS',
        Icons.graphic_eq,
        blue,
        (r) => r.noiseLeftDbfs,
        'noise_left_dbfs',
      ),
      _SensorValue(
        'Noise · right',
        current.noiseRightDbfs,
        'dBFS',
        Icons.graphic_eq,
        mint,
        (r) => r.noiseRightDbfs,
        'noise_right_dbfs',
      ),
    ];
    final motion = current.motionRecent == null
        ? 'Unknown'
        : current.motionRecent!
        ? 'Recent motion'
        : 'No recent motion';
    final timestamp =
        current.recordedAt?.toLocal().toString().split('.').first ??
        'No reading yet';
    final alerts = _alerts(current, settings, deviceStatus, online, isDemo);
    final noiseThreshold = _setting(settings, 'noise_dbfs_max', -28.0);
    return ListView(
      padding: EdgeInsets.fromLTRB(pad, 10, pad, 28),
      children: [
        Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Room ${current.roomId}',
                    style: const TextStyle(color: Colors.white54, fontSize: 12),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Classroom overview',
                    style: Theme.of(context).textTheme.headlineMedium,
                  ),
                ],
              ),
            ),
            _Badge(
              label: isDemo
                  ? 'SIMULATED'
                  : online
                  ? 'PI ONLINE'
                  : 'PI OFFLINE · READ ONLY',
              good: online && !isDemo,
            ),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          'Last observation: $timestamp · Event ${current.eventId.isEmpty ? '—' : current.eventId}',
          style: const TextStyle(color: Colors.white54, fontSize: 11),
        ),
        if (isDemo)
          const _Notice(
            text:
                'Fixture readings are simulated. They are not live classroom measurements.',
            icon: Icons.science_outlined,
          ),
        if (!isDemo &&
            !online &&
            (current.recordedAt != null || readings.isNotEmpty))
          const _Notice(
            text:
                'Pi is offline. The displayed readings are cached and read-only; control requests are disabled.',
            icon: Icons.cloud_off_outlined,
          ),
        if (!isDemo &&
            !online &&
            current.recordedAt == null &&
            readings.isEmpty)
          const _Notice(
            text:
                'Pi is offline and no readings are cached on this device yet. The classroom dashboard stays available while it reconnects.',
            icon: Icons.cloud_off_outlined,
          ),
        if (!isDemo && current.stale && online)
          const _Notice(
            text:
                'The latest server observation is stale. Sensor values remain visible with their reported quality flags.',
            icon: Icons.schedule,
          ),
        const SizedBox(height: 16),
        _ScoreCard(reading: current, isDemo: isDemo),
        if (current.scoreDimensionsPct.isNotEmpty) ...[
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: ['thermal', 'light', 'gas', 'noise']
                .map(
                  (name) => _DimensionChip(
                    name: name,
                    value: current.scoreDimensionsPct[name],
                  ),
                )
                .toList(),
          ),
        ],
        const SizedBox(height: 14),
        _Panel(
          title: 'Notifications',
          subtitle: alerts.isEmpty && notificationEvents.isEmpty
              ? 'No current alerts'
              : '${alerts.length} current · ${notificationEvents.length} recent synced event${notificationEvents.length == 1 ? '' : 's'}',
          child: alerts.isEmpty && notificationEvents.isEmpty
              ? const Text(
                  'No threshold or device faults are currently reported.',
                  style: TextStyle(color: Colors.white54, fontSize: 11),
                )
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    for (final alert in alerts)
                      _Notice(
                        text: alert,
                        icon: Icons.notifications_active_outlined,
                      ),
                    for (final event in notificationEvents.take(6))
                      _Notice(
                        text:
                            '${event['status'] == 'resolved' ? 'Resolved: ' : ''}${event['message'] ?? event['code'] ?? 'Device notification'}',
                        icon: event['status'] == 'resolved'
                            ? Icons.notifications_none_outlined
                            : Icons.notifications_active_outlined,
                      ),
                  ],
                ),
        ),
        const SizedBox(height: 14),
        LayoutBuilder(
          builder: (context, box) {
            final columns = box.maxWidth > 1050
                ? 4
                : box.maxWidth > 620
                ? 2
                : 1;
            final width = (box.maxWidth - 12 * (columns - 1)) / columns;
            return Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                for (final sensor in sensors)
                  SizedBox(
                    width: width,
                    child: _SensorCard(
                      sensor: sensor,
                      quality: current.quality[sensor.qualityKey] ?? 'missing',
                      values: readings
                          .map(sensor.value)
                          .whereType<double>()
                          .toList(),
                    ),
                  ),
              ],
            );
          },
        ),
        if (!isDemo) ...[
          const SizedBox(height: 12),
          MobileNoiseMonitor(
            thresholdDbfs: noiseThreshold,
            onSample: onMobileNoiseSample,
          ),
        ],
        const SizedBox(height: 14),
        _Panel(
          title: 'Room and output state',
          subtitle:
              'Relay GPIO commands do not confirm load operation. Servo requests do not confirm window position.',
          child: Wrap(
            spacing: 22,
            runSpacing: 12,
            children: [
              _StateItem('Motion', motion, current.motionRecent == true),
              _StateItem(
                'Occupancy',
                _occupancy(current.occupancyState),
                current.occupancyState == 'occupied_recent_motion',
              ),
              _StateItem('Raspberry Pi', online ? 'Online' : 'Offline', online),
              _StateItem(
                'Fan relay GPIO',
                _binary(current.actualAction, 0, 'On', 'Off'),
                current.fanOn == true,
              ),
              _StateItem(
                'LED strip relay GPIO',
                _binary(current.actualAction, 1, 'On', 'Off'),
                current.lightOn == true,
              ),
              _StateItem(
                'Window 1 request',
                _requested(current.requestedAction, 2),
                current.requestedAction.length > 2 &&
                    current.requestedAction[2] == 1,
              ),
              _StateItem(
                'Window 1 position',
                _window(current.actualWindowStates, 0),
                current.actualWindowStates.isNotEmpty &&
                    current.actualWindowStates[0] == 'open',
              ),
              _StateItem(
                'Window 2 request',
                _requested(current.requestedAction, 3),
                current.requestedAction.length > 3 &&
                    current.requestedAction[3] == 1,
              ),
              _StateItem(
                'Window 2 position',
                _window(current.actualWindowStates, 1),
                current.actualWindowStates.length > 1 &&
                    current.actualWindowStates[1] == 'open',
              ),
              if (deviceStatus['last_command_status'] == 'rejected' ||
                  deviceStatus['last_command_status'] == 'fault')
                _StateItem(
                  'Last actuator request',
                  deviceStatus['last_command_status'].toString(),
                  false,
                ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        _Panel(
          title: 'RL and safety trace',
          subtitle:
              'Action order: [fan, light, window1, window2] · model proposal and guarded request are separate.',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _TraceLine(
                'Raw policy action',
                _actionText(current.policyProposal),
              ),
              _TraceLine(
                'Safety-filtered action',
                _actionText(current.requestedAction),
              ),
              _TraceLine(
                'Acknowledged output state',
                _actionText(current.actualAction),
              ),
              _TraceLine('Mode', current.mode),
              _TraceLine(
                'Model version',
                current.modelVersion ?? 'Unavailable',
              ),
              _TraceLine(
                'Inference latency',
                current.inferenceLatencyMs == null
                    ? 'Unavailable'
                    : '${current.inferenceLatencyMs!.toStringAsFixed(3)} ms',
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        _Panel(
          title: 'Recent temperature',
          subtitle: 'Stored observation history',
          child: readings.isEmpty
              ? const Text(
                  'No readings have been received.',
                  style: TextStyle(color: Colors.white54, fontSize: 12),
                )
              : TrendChart(
                  values: readings
                      .map((e) => e.temperatureC)
                      .whereType<double>()
                      .toList(),
                  unit: '°C',
                  color: coral,
                  height: 130,
                ),
        ),
        const SizedBox(height: 12),
        const Text(
          'Gas index is relative and requires calibration. Noise is shown as dBFS, not dBA. PIR indicates recent motion and does not count people.',
          style: TextStyle(color: Colors.white38, fontSize: 10, height: 1.5),
        ),
      ],
    );
  }
}

class _SensorValue {
  const _SensorValue(
    this.title,
    this.number,
    this.unit,
    this.icon,
    this.color,
    this.value,
    this.qualityKey,
  );
  final String title, unit;
  final double? number;
  final IconData icon;
  final Color color;
  final double? Function(TelemetryReading) value;
  final String qualityKey;
}

class _SensorCard extends StatelessWidget {
  const _SensorCard({
    required this.sensor,
    required this.values,
    required this.quality,
  });
  final _SensorValue sensor;
  final List<double> values;
  final String quality;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(15),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(sensor.icon, size: 18, color: sensor.color),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                sensor.title,
                style: const TextStyle(color: Colors.white70, fontSize: 12),
              ),
            ),
            Text(
              sensor.number == null ? '—' : sensor.number!.toStringAsFixed(1),
              style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800),
            ),
          ],
        ),
        const SizedBox(height: 3),
        Text(
          '${sensor.unit} · $quality',
          style: TextStyle(
            color: sensor.color,
            fontSize: 10,
            fontWeight: FontWeight.w700,
          ),
        ),
        if (values.isNotEmpty)
          TrendChart(
            values: values,
            unit: sensor.unit,
            color: sensor.color,
            height: 48,
          ),
      ],
    ),
  );
}

class _ScoreCard extends StatelessWidget {
  const _ScoreCard({required this.reading, required this.isDemo});
  final TelemetryReading reading;
  final bool isDemo;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(18),
    decoration: BoxDecoration(
      gradient: const LinearGradient(
        colors: [Color(0xFFEF626A), Color(0xFF9E3E54)],
      ),
      borderRadius: BorderRadius.circular(18),
    ),
    child: Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'CLASSROOM ENVIRONMENT SCORE',
                style: TextStyle(
                  fontSize: 10,
                  fontWeight: FontWeight.w800,
                  letterSpacing: .8,
                ),
              ),
              const SizedBox(height: 7),
              Text(
                reading.scorePct == null
                    ? 'Not available'
                    : '${reading.scorePct!.toStringAsFixed(1)}%',
                style: const TextStyle(
                  fontSize: 28,
                  fontWeight: FontWeight.w800,
                ),
              ),
              Text(
                'Coverage ${reading.scoreCoveragePct.toStringAsFixed(0)}% · ${isDemo ? 'simulated fixture' : 'sensor-derived score'}',
                style: const TextStyle(fontSize: 11, color: Colors.white70),
              ),
            ],
          ),
        ),
        if (reading.teacherRatingPct != null)
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              const Text('TEACHER RATING', style: TextStyle(fontSize: 9)),
              const SizedBox(height: 5),
              Text(
                '${reading.teacherRatingPct!.toStringAsFixed(0)}%',
                style: const TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ],
          ),
      ],
    ),
  );
}

class _DimensionChip extends StatelessWidget {
  const _DimensionChip({required this.name, required this.value});
  final String name;
  final double? value;
  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
      decoration: BoxDecoration(
        color: CieqPalette.surface,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Text(
        '${name[0].toUpperCase()}${name.substring(1)}: ${value == null ? '—' : '${value!.toStringAsFixed(0)}%'}',
        style: const TextStyle(color: Colors.white70, fontSize: 10),
      ),
    );
  }
}

class _StateItem extends StatelessWidget {
  const _StateItem(this.label, this.value, this.active);
  final String label, value;
  final bool active;
  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Icon(Icons.circle, size: 8, color: active ? mint : Colors.white30),
      const SizedBox(width: 7),
      Text(
        '$label: ',
        style: const TextStyle(color: Colors.white54, fontSize: 11),
      ),
      Text(
        value,
        style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700),
      ),
    ],
  );
}

class _Panel extends StatelessWidget {
  const _Panel({required this.title, this.subtitle, required this.child});
  final String title;
  final String? subtitle;
  final Widget child;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(16),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
        ),
        if (subtitle != null)
          Padding(
            padding: const EdgeInsets.only(top: 3),
            child: Text(
              subtitle!,
              style: const TextStyle(color: Colors.white38, fontSize: 10),
            ),
          ),
        const SizedBox(height: 12),
        child,
      ],
    ),
  );
}

class _TraceLine extends StatelessWidget {
  const _TraceLine(this.label, this.value);
  final String label;
  final String value;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 170,
          child: Text(
            label,
            style: const TextStyle(color: Colors.white54, fontSize: 11),
          ),
        ),
        Expanded(
          child: SelectableText(value, style: const TextStyle(fontSize: 11)),
        ),
      ],
    ),
  );
}

class _Badge extends StatelessWidget {
  const _Badge({required this.label, required this.good});
  final String label;
  final bool good;
  @override
  Widget build(BuildContext context) {
    final color = good ? mint : amber;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
      decoration: BoxDecoration(
        color: color.withValues(alpha: .1),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        label,
        style: TextStyle(
          color: color,
          fontSize: 9,
          fontWeight: FontWeight.w800,
        ),
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice({required this.text, required this.icon});
  final String text;
  final IconData icon;
  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(top: 12),
    padding: const EdgeInsets.all(11),
    decoration: BoxDecoration(
      color: amber.withValues(alpha: .08),
      borderRadius: BorderRadius.circular(12),
    ),
    child: Row(
      children: [
        Icon(icon, size: 16, color: amber),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(color: Colors.white70, fontSize: 11),
          ),
        ),
      ],
    ),
  );
}

String _window(List<String> states, int index) =>
    index >= states.length || states[index] == 'unknown'
    ? 'Unknown'
    : states[index];

String _requested(List<int?> action, int index) =>
    index >= action.length || action[index] == null
    ? 'No request'
    : action[index] == 1
    ? 'Open requested'
    : 'Close requested';

String _binary(List<int?> action, int index, String on, String off) =>
    index >= action.length || action[index] == null
    ? 'Unknown'
    : action[index] == 1
    ? on
    : off;

String _actionText(List<int?> action) =>
    '[${action.map((value) => value?.toString() ?? '?').join(', ')}]';

String _occupancy(String value) => switch (value) {
  'occupied_recent_motion' => 'Occupied (recent motion)',
  'no_recent_motion' => 'Vacancy confirmed after grace',
  _ => 'Unknown',
};

double _setting(Map<String, dynamic> settings, String key, double fallback) {
  final value = settings[key];
  return value is num && value.isFinite ? value.toDouble() : fallback;
}

List<String> _alerts(
  TelemetryReading current,
  Map<String, dynamic> settings,
  Map<String, dynamic> device,
  bool online,
  bool isDemo,
) {
  final alerts = <String>[];
  if (current.temperatureC != null &&
      current.temperatureC! >
          _setting(settings, 'temperature_c', 24) +
              _setting(settings, 'temperature_tolerance_c', 2)) {
    alerts.add(
      'High temperature: ${current.temperatureC!.toStringAsFixed(1)} °C exceeds the teacher target.',
    );
  }
  if (current.gasIndex != null &&
      current.quality['gas_index'] == 'ok' &&
      current.gasIndex! > _setting(settings, 'gas_index_max', 65)) {
    alerts.add(
      'Poor relative air quality: the gas index is above the teacher threshold.',
    );
  }
  final threshold = _setting(settings, 'noise_dbfs_max', -28);
  final noise = [
    current.noiseLeftDbfs,
    current.noiseRightDbfs,
  ].whereType<double>();
  if (noise.any((value) => value > threshold)) {
    alerts.add(
      'Excessive noise: a classroom microphone is above the dBFS threshold.',
    );
  }
  const monitored = [
    'temperature_c',
    'pressure_hpa',
    'light_lux',
    'gas_index',
    'motion_recent',
  ];
  if (monitored.any(
    (field) => const {
      'missing',
      'stale',
      'error',
      'out_of_range',
    }.contains(current.quality[field]),
  )) {
    alerts.add(
      'Sensor failure or stale reading: check the affected sensor and its timestamp in Diagnostics.',
    );
  }
  if ((current.quality['noise_left_dbfs'] == 'missing' ||
          current.quality['noise_left_dbfs'] == 'error') &&
      (current.quality['noise_right_dbfs'] == 'missing' ||
          current.quality['noise_right_dbfs'] == 'error')) {
    alerts.add(
      'Noise microphone is unavailable. Enable the mobile microphone or check the Pi ALSA input.',
    );
  }
  if (current.quality['gas_index'] == 'uncalibrated') {
    alerts.add(
      'Relative MQ-135 gas index needs calibration; this is not a CO₂ reading.',
    );
  }
  if (!isDemo &&
      (!online ||
          _piHeartbeatIsStale(
            device['last_contact_at'] ?? device['last_seen_at'],
          ))) {
    alerts.add(
      'Raspberry Pi is offline or its heartbeat is over two minutes old; cached readings may be stale.',
    );
  }
  if (device['last_command_status'] == 'rejected' ||
      device['last_command_status'] == 'fault') {
    final note = device['last_command_note']?.toString();
    alerts.add(
      'Actuator request was ${device['last_command_status']}${note == null ? '' : ': $note'}.',
    );
  }
  return alerts;
}

bool _piHeartbeatIsStale(dynamic raw) {
  if (raw is! String) return true;
  final lastSeen = DateTime.tryParse(raw)?.toUtc();
  return lastSeen == null ||
      DateTime.now().toUtc().difference(lastSeen) > const Duration(minutes: 2);
}
