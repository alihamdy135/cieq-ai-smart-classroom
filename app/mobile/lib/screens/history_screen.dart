import 'dart:convert';
import 'dart:typed_data';
import 'package:file_saver/file_saver.dart';
import 'package:flutter/material.dart';
import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({
    super.key,
    required this.readings,
    required this.isDemo,
    required this.onDateRange,
  });
  final List<TelemetryReading> readings;
  final bool isDemo;
  final void Function(DateTime?, DateTime?) onDateRange;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  String? exportNotice;
  @override
  Widget build(BuildContext context) {
    final ordered = widget.readings.reversed.toList();
    return ListView(
      padding: const EdgeInsets.fromLTRB(18, 10, 18, 24),
      children: [
        Text(
          'Reading history',
          style: Theme.of(context).textTheme.headlineMedium,
        ),
        const SizedBox(height: 5),
        Text(
          widget.isDemo
              ? 'Simulated contract fixture · ${ordered.length} samples'
              : 'Server history · newest first · ${ordered.length} samples',
          style: const TextStyle(color: Colors.white54, fontSize: 11),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          children: [
            OutlinedButton.icon(
              onPressed: _chooseRange,
              icon: const Icon(Icons.date_range, size: 16),
              label: const Text('Date range'),
            ),
            TextButton(
              onPressed: () => widget.onDateRange(null, null),
              child: const Text('Clear range'),
            ),
            OutlinedButton.icon(
              onPressed: ordered.isEmpty ? null : _exportCsv,
              icon: const Icon(Icons.download_outlined, size: 16),
              label: const Text('Export CSV'),
            ),
          ],
        ),
        if (exportNotice != null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(
              exportNotice!,
              style: const TextStyle(color: Colors.white54, fontSize: 10),
            ),
          ),
        if (ordered.isEmpty)
          const Padding(
            padding: EdgeInsets.only(top: 40),
            child: Center(
              child: Text(
                'No observations received for this room.',
                style: TextStyle(color: Colors.white54),
              ),
            ),
          ),
        if (ordered.isNotEmpty) ...[
          const SizedBox(height: 16),
          Container(
            decoration: BoxDecoration(
              color: CieqPalette.surface,
              borderRadius: BorderRadius.circular(16),
            ),
            child: LayoutBuilder(
              builder: (context, constraints) {
                if (constraints.maxWidth < 720)
                  return Column(
                    children: ordered
                        .take(100)
                        .map((r) => _ReadingTile(reading: r))
                        .toList(),
                  );
                return SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: DataTable(
                    columns: const [
                      DataColumn(label: Text('TIME')),
                      DataColumn(label: Text('TEMP °C')),
                      DataColumn(label: Text('RH %')),
                      DataColumn(label: Text('PRESSURE')),
                      DataColumn(label: Text('LIGHT LUX')),
                      DataColumn(label: Text('GAS INDEX')),
                      DataColumn(label: Text('NOISE L/R dBFS')),
                      DataColumn(label: Text('MOTION')),
                    ],
                    rows: ordered
                        .take(250)
                        .map(
                          (r) => DataRow(
                            cells: [
                              DataCell(Text(_dateTime(r.recordedAt))),
                              DataCell(Text(_fmt(r.temperatureC))),
                              DataCell(Text(_fmt(r.humidityPct))),
                              DataCell(Text(_fmt(r.pressureHpa))),
                              DataCell(Text(_fmt(r.illuminanceLux))),
                              DataCell(Text(_fmt(r.gasIndex))),
                              DataCell(
                                Text(
                                  '${_fmt(r.noiseLeftDbfs)} / ${_fmt(r.noiseRightDbfs)}',
                                ),
                              ),
                              DataCell(
                                Text(
                                  r.motionRecent == null
                                      ? 'Unknown'
                                      : r.motionRecent!
                                      ? 'Motion'
                                      : 'None',
                                ),
                              ),
                            ],
                          ),
                        )
                        .toList(),
                  ),
                );
              },
            ),
          ),
        ],
        const SizedBox(height: 14),
        const Text(
          'Noise values are dBFS. The gas field is a relative index; neither is an absolute environmental measurement without calibration.',
          style: TextStyle(color: Colors.white38, fontSize: 10),
        ),
      ],
    );
  }

  Future<void> _chooseRange() async {
    final now = DateTime.now();
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(now.year - 5),
      lastDate: now,
      initialDateRange: DateTimeRange(
        start: now.subtract(const Duration(days: 1)),
        end: now,
      ),
    );
    if (picked != null)
      widget.onDateRange(
        DateTime(picked.start.year, picked.start.month, picked.start.day),
        DateTime(picked.end.year, picked.end.month, picked.end.day, 23, 59, 59),
      );
  }

  Future<void> _exportCsv() async {
    final rows = <List<String>>[
      [
        'schema_version',
        'room_id',
        'event_id',
        'observed_at_utc',
        'source',
        'temperature_c',
        'humidity_pct',
        'pressure_hpa',
        'light_lux',
        'gas_index_relative',
        'noise_left_dbfs',
        'noise_right_dbfs',
        'motion_recent',
        'score_pct',
        'score_coverage_pct',
        'thermal_pct',
        'humidity_pct_score',
        'light_pct_score',
        'gas_pct',
        'noise_pct',
      ],
      for (final item in widget.readings)
        [
          '1.0',
          item.roomId,
          item.eventId,
          item.recordedAt?.toUtc().toIso8601String() ?? '',
          item.source,
          _csvNum(item.temperatureC),
          _csvNum(item.humidityPct),
          _csvNum(item.pressureHpa),
          _csvNum(item.illuminanceLux),
          _csvNum(item.gasIndex),
          _csvNum(item.noiseLeftDbfs),
          _csvNum(item.noiseRightDbfs),
          item.motionRecent?.toString() ?? '',
          _csvNum(item.scorePct),
          item.scoreCoveragePct.toString(),
          _csvNum(item.scoreDimensionsPct['thermal']),
          _csvNum(item.scoreDimensionsPct['humidity']),
          _csvNum(item.scoreDimensionsPct['light']),
          _csvNum(item.scoreDimensionsPct['gas']),
          _csvNum(item.scoreDimensionsPct['noise']),
        ],
    ];
    final csv = rows.map((row) => row.map(_escapeCsv).join(',')).join('\r\n');
    try {
      await FileSaver.instance.saveAs(
        name: 'cieq_history_${widget.readings.first.roomId}',
        bytes: Uint8List.fromList(utf8.encode(csv)),
        fileExtension: 'csv',
        mimeType: MimeType.custom,
        customMimeType: 'text/csv',
        dialogTitle: 'Export room history',
      );
      if (mounted)
        setState(
          () => exportNotice =
              'CSV export prepared from ${widget.isDemo ? 'simulated' : 'authorized room'} readings.',
        );
    } catch (error) {
      if (mounted) setState(() => exportNotice = 'CSV export failed: $error');
    }
  }
}

class _ReadingTile extends StatelessWidget {
  const _ReadingTile({required this.reading});
  final TelemetryReading reading;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(13),
    decoration: const BoxDecoration(
      border: Border(bottom: BorderSide(color: CieqPalette.border)),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          _dateTime(reading.recordedAt),
          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 11),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 12,
          runSpacing: 6,
          children:
              [
                    'Temp ${_fmt(reading.temperatureC)} °C',
                    'RH ${_fmt(reading.humidityPct)}%',
                    'Pressure ${_fmt(reading.pressureHpa)} hPa',
                    'Light ${_fmt(reading.illuminanceLux)} lux',
                    'Gas ${_fmt(reading.gasIndex)}',
                    'Noise ${_fmt(reading.noiseLeftDbfs)} / ${_fmt(reading.noiseRightDbfs)} dBFS',
                  ]
                  .map(
                    (text) => Text(
                      text,
                      style: const TextStyle(
                        color: Colors.white70,
                        fontSize: 10,
                      ),
                    ),
                  )
                  .toList(),
        ),
      ],
    ),
  );
}

String _fmt(double? value) => value == null ? '—' : value.toStringAsFixed(1);
String _dateTime(DateTime? value) => value == null
    ? 'Timestamp unavailable'
    : value.toLocal().toString().split('.').first;
String _csvNum(double? value) => value?.toString() ?? '';
String _escapeCsv(String value) => '"${value.replaceAll('"', '""')}"';
