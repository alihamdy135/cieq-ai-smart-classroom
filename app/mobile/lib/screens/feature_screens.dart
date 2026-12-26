import 'dart:math';
import 'package:flutter/material.dart';
import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';

typedef JsonSender =
    Future<Map<String, dynamic>> Function(Map<String, dynamic> body);

class FeedbackScreen extends StatefulWidget {
  const FeedbackScreen({
    super.key,
    required this.current,
    required this.online,
    required this.onSubmit,
  });
  final TelemetryReading current;
  final bool online;
  final JsonSender onSubmit;
  @override
  State<FeedbackScreen> createState() => _FeedbackScreenState();
}

class _FeedbackScreenState extends State<FeedbackScreen> {
  final Map<String, double> ratings = {
    for (final key in const ['thermal', 'light', 'air', 'acoustic']) key: 50,
  };
  double overall = 50;
  String direction = 'comfortable';
  String targetDimension = 'thermal';
  double targetValue = 50;
  bool consent = false;
  bool busy = false;
  String? message;
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(18),
    children: [
      Text(
        'Teacher feedback',
        style: Theme.of(context).textTheme.headlineMedium,
      ),
      const SizedBox(height: 6),
      const Text(
        'Ratings are stored separately from the sensor-derived CIEQ score and linked to the current observation.',
        style: TextStyle(color: Colors.white54, fontSize: 11, height: 1.5),
      ),
      const SizedBox(height: 14),
      _Panel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Current event: ${widget.current.eventId.isEmpty ? 'no event selected' : widget.current.eventId}',
              style: const TextStyle(color: Colors.white60, fontSize: 10),
            ),
            for (final item in ratings.entries)
              _RatingSlider(
                label: item.key,
                value: item.value,
                onChanged: (v) => setState(() => ratings[item.key] = v),
              ),
            _RatingSlider(
              label: 'Overall',
              value: overall,
              onChanged: (v) => setState(() => overall = v),
            ),
            DropdownButtonFormField<String>(
              value: direction,
              decoration: const InputDecoration(
                labelText: 'Feedback direction',
              ),
              items: const [
                DropdownMenuItem(
                  value: 'comfortable',
                  child: Text('Comfortable'),
                ),
                DropdownMenuItem(value: 'too_cold', child: Text('Too cold')),
                DropdownMenuItem(value: 'too_hot', child: Text('Too hot')),
                DropdownMenuItem(value: 'too_dark', child: Text('Too dark')),
                DropdownMenuItem(
                  value: 'too_bright',
                  child: Text('Too bright'),
                ),
                DropdownMenuItem(value: 'too_noisy', child: Text('Too noisy')),
                DropdownMenuItem(value: 'other', child: Text('Other')),
              ],
              onChanged: (v) {
                if (v != null) setState(() => direction = v);
              },
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              value: targetDimension,
              decoration: const InputDecoration(
                labelText: 'Preferred target dimension',
              ),
              items: const [
                DropdownMenuItem(value: 'thermal', child: Text('Thermal')),
                DropdownMenuItem(value: 'light', child: Text('Light')),
                DropdownMenuItem(value: 'air', child: Text('Air')),
                DropdownMenuItem(value: 'acoustic', child: Text('Acoustic')),
              ],
              onChanged: (v) {
                if (v != null) setState(() => targetDimension = v);
              },
            ),
            _RatingSlider(
              label: 'Target preference',
              value: targetValue,
              onChanged: (v) => setState(() => targetValue = v),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: consent,
              onChanged: (v) => setState(() => consent = v ?? false),
              title: const Text(
                'I consent to save this rating with the current sensor context.',
                style: TextStyle(fontSize: 10),
              ),
            ),
            const SizedBox(height: 13),
            FilledButton.icon(
              onPressed:
                  busy ||
                      !consent ||
                      !widget.online ||
                      widget.current.eventId.isEmpty
                  ? null
                  : _submit,
              icon: busy
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.save_outlined),
              label: const Text('Submit feedback'),
            ),
            if (!widget.online)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text(
                  'Feedback cannot be sent while offline.',
                  style: TextStyle(color: CieqPalette.amber, fontSize: 10),
                ),
              ),
            if (message != null)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Text(
                  message!,
                  style: const TextStyle(color: Colors.white70, fontSize: 11),
                ),
              ),
          ],
        ),
      ),
    ],
  );
  Future<void> _submit() async {
    setState(() {
      busy = true;
      message = null;
    });
    try {
      await widget.onSubmit({
        'feedback_id': _uuid(),
        'event_id': widget.current.eventId,
        'dimensions_pct': {
          for (final e in ratings.entries) e.key: e.value.round(),
        },
        'overall_rating_pct': overall.round(),
        'direction': direction,
        'target_dimension': targetDimension,
        'target_value_pct': targetValue.round(),
        'consent': true,
      });
      if (mounted)
        setState(
          () => message =
              'Feedback saved. It remains separate from the CIEQ score.',
        );
    } catch (error) {
      if (mounted) setState(() => message = 'Feedback was not saved: $error');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }
}

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({
    super.key,
    required this.online,
    required this.value,
    required this.onSave,
  });
  final bool online;
  final Map<String, dynamic> value;
  final Future<Map<String, dynamic>> Function(
    int version,
    Map<String, dynamic> settings,
  )
  onSave;
  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  late Map<String, double> values;
  String occupancyOverride = 'auto';
  bool saving = false;
  String? notice;
  @override
  void initState() {
    super.initState();
    values = _numberSettings(widget.value);
    occupancyOverride = _occupancyOverride(widget.value);
  }

  @override
  void didUpdateWidget(covariant SettingsScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.value != widget.value) {
      values = _numberSettings(widget.value);
      occupancyOverride = _occupancyOverride(widget.value);
    }
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(18),
    children: [
      Text('Room settings', style: Theme.of(context).textTheme.headlineMedium),
      const SizedBox(height: 6),
      const Text(
        'Versioned preferences are validated by the API. The edge device receives the accepted version on its next config poll.',
        style: TextStyle(color: Colors.white54, fontSize: 11, height: 1.5),
      ),
      const SizedBox(height: 14),
      _Panel(
        child: Column(
          children: [
            for (final item in const [
              ('temperature_c', 'Temperature target °C', 16.0, 32.0),
              ('temperature_tolerance_c', 'Temperature tolerance °C', .5, 6.0),
              ('light_lux', 'Light target lux', 50.0, 2000.0),
              ('light_tolerance_lux', 'Light tolerance lux', 10.0, 500.0),
              ('gas_index_max', 'Relative gas index limit', 0.0, 100.0),
              ('noise_dbfs_max', 'Noise threshold dBFS', -100.0, 0.0),
              (
                'occupancy_grace_seconds',
                'Occupancy grace period (seconds)',
                60.0,
                3600.0,
              ),
            ])
              _BoundedSlider(
                keyName: item.$1,
                label: item.$2,
                min: item.$3,
                max: item.$4,
                value: values[item.$1] ?? item.$3,
                onChanged: (v) => setState(() => values[item.$1] = v),
              ),
            DropdownButtonFormField<String>(
              value: occupancyOverride,
              decoration: const InputDecoration(
                labelText: 'Occupancy override',
              ),
              items: const [
                DropdownMenuItem(
                  value: 'auto',
                  child: Text('Automatic · PIR motion history'),
                ),
                DropdownMenuItem(
                  value: 'occupied',
                  child: Text('Teacher says occupied'),
                ),
                DropdownMenuItem(
                  value: 'vacant',
                  child: Text('Teacher says vacant'),
                ),
              ],
              onChanged: (value) {
                if (value != null) setState(() => occupancyOverride = value);
              },
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton.icon(
                onPressed: saving || !widget.online ? null : _save,
                icon: saving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.save_outlined),
                label: const Text('Save settings'),
              ),
            ),
            if (notice != null)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: Text(
                    notice!,
                    style: const TextStyle(color: Colors.white70, fontSize: 11),
                  ),
                ),
              ),
          ],
        ),
      ),
    ],
  );
  Future<void> _save() async {
    setState(() {
      saving = true;
      notice = null;
    });
    try {
      final result = await widget
          .onSave((widget.value['version'] as num?)?.toInt() ?? 0, {
            ...values,
            'occupancy_override': occupancyOverride,
            'occupancy_grace_seconds':
                (values['occupancy_grace_seconds'] ?? 300).round(),
          });
      if (mounted)
        setState(
          () => notice = 'Saved settings version ${result['version'] ?? '—'}.',
        );
    } catch (error) {
      if (mounted) setState(() => notice = 'Settings were not saved: $error');
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }
}

class DataStatusScreen extends StatelessWidget {
  const DataStatusScreen({
    super.key,
    required this.title,
    required this.subtitle,
    required this.data,
    this.refresh,
    this.children = const [],
  });
  final String title, subtitle;
  final Map<String, dynamic> data;
  final VoidCallback? refresh;
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(18),
    children: [
      Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: Theme.of(context).textTheme.headlineMedium,
            ),
          ),
          if (refresh != null)
            IconButton(onPressed: refresh, icon: const Icon(Icons.refresh)),
        ],
      ),
      const SizedBox(height: 5),
      Text(
        subtitle,
        style: const TextStyle(
          color: Colors.white54,
          fontSize: 11,
          height: 1.5,
        ),
      ),
      const SizedBox(height: 14),
      _Panel(
        child: data.isEmpty
            ? const Text(
                'No server information is available.',
                style: TextStyle(color: Colors.white54),
              )
            : Column(
                children: data.entries
                    .map(
                      (e) => _InfoRow(
                        label: e.key.replaceAll('_', ' '),
                        value: _readable(e.value),
                      ),
                    )
                    .toList(),
              ),
      ),
      ...children,
    ],
  );
}

class ModelApprovalCard extends StatelessWidget {
  const ModelApprovalCard({
    super.key,
    required this.version,
    required this.manifest,
    required this.parity,
    required this.enabled,
    required this.onApprove,
  });
  final String version;
  final Map<String, dynamic> manifest;
  final Map<String, dynamic> parity;
  final bool enabled;
  final VoidCallback onApprove;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'Staged candidate · $version',
          style: const TextStyle(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 8),
        Text(
          'Artifact SHA-256: ${manifest['sha256'] ?? 'missing'}',
          style: const TextStyle(color: Colors.white60, fontSize: 10),
        ),
        Text(
          'Golden parity passed: ${parity['passed'] == true ? 'yes' : 'no'} · vectors checked: ${parity['vectors_checked'] ?? 'unknown'}',
          style: const TextStyle(color: Colors.white60, fontSize: 10),
        ),
        Text(
          'Maximum absolute error: ${parity['max_absolute_error'] ?? 'unknown'}',
          style: const TextStyle(color: Colors.white60, fontSize: 10),
        ),
        const SizedBox(height: 10),
        SizedBox(
          width: double.infinity,
          child: FilledButton.icon(
            onPressed: enabled ? onApprove : null,
            icon: const Icon(Icons.verified_outlined),
            label: const Text('Approve release metadata'),
          ),
        ),
        const SizedBox(height: 6),
        const Text(
          'Approval does not download or activate this policy on the Pi.',
          style: TextStyle(color: CieqPalette.amber, fontSize: 10),
        ),
      ],
    ),
  );
}

class _RatingSlider extends StatelessWidget {
  const _RatingSlider({
    required this.label,
    required this.value,
    required this.onChanged,
  });
  final String label;
  final double value;
  final ValueChanged<double> onChanged;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 7),
    child: Row(
      children: [
        SizedBox(
          width: 100,
          child: Text(label, style: const TextStyle(fontSize: 11)),
        ),
        Expanded(
          child: Slider(
            min: 0,
            max: 100,
            divisions: 20,
            value: value,
            onChanged: onChanged,
          ),
        ),
        Text('${value.round()}%', style: const TextStyle(fontSize: 10)),
      ],
    ),
  );
}

class _BoundedSlider extends StatelessWidget {
  const _BoundedSlider({
    required this.keyName,
    required this.label,
    required this.min,
    required this.max,
    required this.value,
    required this.onChanged,
  });
  final String keyName, label;
  final double min, max, value;
  final ValueChanged<double> onChanged;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(child: Text(label, style: const TextStyle(fontSize: 11))),
            Text(
              keyName == 'occupancy_grace_seconds'
                  ? '${value.round()}'
                  : value.toStringAsFixed(1),
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 11),
            ),
          ],
        ),
        Slider(
          min: min,
          max: max,
          divisions: 100,
          value: value.clamp(min, max),
          onChanged: onChanged,
        ),
      ],
    ),
  );
}

class _InfoRow extends StatelessWidget {
  const _InfoRow({required this.label, required this.value});
  final String label, value;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 7),
    child: Row(
      children: [
        Expanded(
          child: Text(
            label,
            style: const TextStyle(color: Colors.white54, fontSize: 11),
          ),
        ),
        Flexible(
          child: Text(
            value,
            textAlign: TextAlign.right,
            style: const TextStyle(fontSize: 11),
          ),
        ),
      ],
    ),
  );
}

class _Panel extends StatelessWidget {
  const _Panel({required this.child});
  final Widget child;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(15),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(16),
    ),
    child: child,
  );
}

Map<String, double> _numberSettings(Map<String, dynamic> raw) {
  const defaults = <String, double>{
    'temperature_c': 24,
    'temperature_tolerance_c': 2,
    'light_lux': 400,
    'light_tolerance_lux': 100,
    'gas_index_max': 65,
    'noise_dbfs_max': -28,
    'occupancy_grace_seconds': 300,
  };
  return {
    for (final entry in defaults.entries)
      entry.key: raw[entry.key] is num
          ? (raw[entry.key] as num).toDouble()
          : entry.value,
  };
}

String _occupancyOverride(Map<String, dynamic> raw) =>
    const {'auto', 'occupied', 'vacant'}.contains(raw['occupancy_override'])
    ? raw['occupancy_override'] as String
    : 'auto';

String _readable(dynamic value) => value == null
    ? '—'
    : value is DateTime
    ? value.toIso8601String()
    : value is Map || value is List
    ? value.toString()
    : value.toString();
String _uuid() {
  final r = Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 15) | 64;
  b[8] = (b[8] & 63) | 128;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20)}';
}
