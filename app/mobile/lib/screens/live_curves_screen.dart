import 'package:flutter/material.dart';

import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';
import '../widgets/cieq_charts.dart';

const liveWindowDurations = <String, Duration>{
  '1m': Duration(minutes: 1),
  '5m': Duration(minutes: 5),
  '15m': Duration(minutes: 15),
  '1h': Duration(hours: 1),
  '24h': Duration(hours: 24),
  '7d': Duration(days: 7),
};

class LiveCurvesScreen extends StatelessWidget {
  const LiveCurvesScreen({
    super.key,
    required this.readings,
    required this.window,
    required this.loading,
    required this.onWindowChanged,
  });
  final List<TelemetryReading> readings;
  final String window;
  final bool loading;
  final ValueChanged<String> onWindowChanged;

  @override
  Widget build(BuildContext context) {
    final end = DateTime.now();
    final start = end.subtract(liveWindowDurations[window] ?? const Duration(minutes: 5));
    final visible = readings.where((r) => r.recordedAt != null && !r.recordedAt!.isBefore(start) && !r.recordedAt!.isAfter(end)).toList()
      ..sort((a, b) => a.recordedAt!.compareTo(b.recordedAt!));
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        Text('Live curves', style: Theme.of(context).textTheme.headlineMedium),
        const SizedBox(height: 4),
        const Text('Timestamped physical samples · missing readings remain gaps · actuator curves show commanded states.', style: TextStyle(color: Colors.white60, fontSize: 12)),
        const SizedBox(height: 10),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(children: [
            for (final key in liveWindowDurations.keys)
              Padding(
                padding: const EdgeInsets.only(right: 6),
                child: ChoiceChip(label: Text(key), selected: window == key, onSelected: (_) => onWindowChanged(key)),
              ),
          ]),
        ),
        if (loading) const LinearProgressIndicator(minHeight: 2),
        const SizedBox(height: 8),
        LayoutBuilder(builder: (context, constraints) {
          final columns = constraints.maxWidth >= 1040 ? 2 : 1;
          final width = (constraints.maxWidth - (columns - 1) * 10) / columns;
          final specs = <({String title, String unit, Color color, bool binary, double? Function(TelemetryReading) read})>[
            (title: 'Temperature', unit: '°C', color: CieqPalette.coral, binary: false, read: (r) => r.temperatureC),
            (title: 'Atmospheric pressure', unit: 'hPa', color: CieqPalette.blue, binary: false, read: (r) => r.pressureHpa),
            (title: 'Illuminance', unit: 'lux', color: CieqPalette.amber, binary: false, read: (r) => r.illuminanceLux),
            (title: 'Relative gas index', unit: '%', color: CieqPalette.mint, binary: false, read: (r) => r.gasIndex),
            (title: 'Relative sound index', unit: '%', color: CieqPalette.lavender, binary: false, read: (r) => r.soundPercentage),
            (title: 'PIR motion', unit: '', color: CieqPalette.sky, binary: true, read: (r) => r.motionRecent == null ? null : r.motionRecent! ? 1 : 0),
            (title: 'Fan commanded state', unit: '', color: CieqPalette.rose, binary: true, read: (r) => r.actualAction.length == 4 && r.actualAction[0] != null ? r.actualAction[0]!.toDouble() : null),
            (title: 'LED Strip commanded state', unit: '', color: CieqPalette.blue, binary: true, read: (r) => r.actualAction.length == 4 && r.actualAction[1] != null ? r.actualAction[1]!.toDouble() : null),
            (title: 'Window 1 commanded state', unit: '', color: CieqPalette.mint, binary: true, read: (r) => r.actualAction.length == 4 && r.actualAction[2] != null ? r.actualAction[2]!.toDouble() : null),
            (title: 'Window 2 commanded state', unit: '', color: CieqPalette.amber, binary: true, read: (r) => r.actualAction.length == 4 && r.actualAction[3] != null ? r.actualAction[3]!.toDouble() : null),
          ];
          return Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              for (final spec in specs)
                SizedBox(
                  width: width,
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(color: CieqPalette.surface, borderRadius: BorderRadius.circular(15), border: Border.all(color: CieqPalette.border)),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(spec.title, style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 3),
                      Text('${visible.where((r) => spec.read(r) != null).length} valid points in $window', style: const TextStyle(color: Colors.white54, fontSize: 10)),
                      LiveTimelineChart(
                        points: [for (final r in visible) if (r.recordedAt != null) TimeSeriesPoint(r.recordedAt!, spec.read(r))],
                        start: start,
                        end: end,
                        unit: spec.unit,
                        color: spec.color,
                        binary: spec.binary,
                      ),
                    ]),
                  ),
                ),
            ],
          );
        }),
      ],
    );
  }
}
