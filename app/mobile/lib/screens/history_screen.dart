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
    this.hasMore = false,
    this.loadingMore = false,
    this.onLoadMore,
  });
  final List<TelemetryReading> readings;
  final bool isDemo;
  final void Function(DateTime?, DateTime?) onDateRange;
  final bool hasMore;
  final bool loadingMore;
  final VoidCallback? onLoadMore;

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
                      DataColumn(label: Text('PRESSURE')),
                      DataColumn(label: Text('LIGHT LUX')),
                      DataColumn(label: Text('GAS INDEX')),
                      DataColumn(label: Text('SOUND INDEX %')),
                      DataColumn(label: Text('MOTION')),
                      DataColumn(label: Text('FAN GPIO')),
                      DataColumn(label: Text('LED GPIO')),
                      DataColumn(label: Text('WINDOW 1 COMMAND')),
                      DataColumn(label: Text('WINDOW 2 COMMAND')),
                    ],
                    rows: ordered
                        .take(250)
                        .map(
                          (r) => DataRow(
                            cells: [
                              DataCell(Text(_dateTime(r.recordedAt))),
                              DataCell(Text(_fmt(r.temperatureC))),
                              DataCell(Text(_fmt(r.pressureHpa))),
                              DataCell(Text(_fmt(r.illuminanceLux))),
                              DataCell(Text(_fmt(r.gasIndex))),
                              DataCell(Text(_fmt(r.soundPercentage))),
                              DataCell(
                                Text(
                                  r.motionRecent == null
                                      ? 'Unknown'
                                      : r.motionRecent!
                                      ? 'Motion'
                                      : 'None',
                                ),
                              ),
                              DataCell(Text(_state(r.actualAction, 0))),
                              DataCell(Text(_state(r.actualAction, 1))),
                              DataCell(Text(_state(r.actualAction, 2))),
                              DataCell(Text(_state(r.actualAction, 3))),
                            ],
                          ),
                        )
                        .toList(),
                  ),
                );
              },
            ),
          ),
          if (widget.hasMore)
            Padding(
              padding: const EdgeInsets.only(top: 10),
              child: Align(
                alignment: Alignment.center,
                child: OutlinedButton.icon(
                  onPressed: widget.loadingMore ? null : widget.onLoadMore,
                  icon: widget.loadingMore
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.expand_more),
                  label: Text(widget.loadingMore ? 'Loading…' : 'Load older readings'),
                ),
              ),
            ),
        ],
        const SizedBox(height: 14),
        const Text(
          'Gas and sound are relative sensor indexes, not calibrated CO₂ or dBA measurements. Relay states report GPIO commands; window state is not position feedback.',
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
        'pressure_hpa',
        'light_lux',
        'gas_index_relative',
        'sound_percentage_relative',
        'motion_recent',
        'fan_gpio_command',
        'led_gpio_command',
        'window1_reported_state',
        'window2_reported_state',
      ],
      for (final item in widget.readings)
        [
          '1.0',
          item.roomId,
          item.eventId,
          item.recordedAt?.toUtc().toIso8601String() ?? '',
          item.source,
          _csvNum(item.temperatureC),
          _csvNum(item.pressureHpa),
          _csvNum(item.illuminanceLux),
          _csvNum(item.gasIndex),
          _csvNum(item.soundPercentage),
          item.motionRecent?.toString() ?? '',
          _state(item.actualAction, 0),
          _state(item.actualAction, 1),
          _window(item.actualWindowStates, 0),
          _window(item.actualWindowStates, 1),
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
                    'Pressure ${_fmt(reading.pressureHpa)} hPa',
                    'Light ${_fmt(reading.illuminanceLux)} lux',
                    'Gas ${_fmt(reading.gasIndex)}',
                    'Sound ${_fmt(reading.soundPercentage)} % relative',
                    'Fan ${_state(reading.actualAction, 0)}',
                    'LED ${_state(reading.actualAction, 1)}',
                    'Window 1 ${_window(reading.actualWindowStates, 0)}',
                    'Window 2 ${_window(reading.actualWindowStates, 1)}',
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
    : formatTimestampMillis(value);
String _csvNum(double? value) => value?.toString() ?? '';
String _state(List<int?> action, int index) =>
    action.length <= index || action[index] == null
    ? 'unknown'
    : action[index] == 1
    ? 'on'
    : 'off';
String _window(List<String> states, int index) =>
    states.length <= index ? 'unknown' : states[index];
String _escapeCsv(String value) => '"${value.replaceAll('"', '""')}"';
