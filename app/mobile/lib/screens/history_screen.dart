import 'package:flutter/material.dart';
import '../models/telemetry.dart';

class HistoryScreen extends StatelessWidget {
  const HistoryScreen({super.key, required this.readings, required this.isDemo});
  final List<TelemetryReading> readings;
  final bool isDemo;

  @override
  Widget build(BuildContext context) {
    final ordered = readings.reversed.toList();
    return ListView(padding: const EdgeInsets.fromLTRB(18, 10, 18, 24), children: [
      Text('Reading history', style: Theme.of(context).textTheme.headlineMedium),
      const SizedBox(height: 5),
      const Text('Stored MongoDB measurements, newest first. Data is retained locally while offline.', style: TextStyle(color: Colors.white54, fontSize: 11)),
      if (isDemo) const Padding(padding: EdgeInsets.only(top: 14), child: _HistoryNotice()),
      const SizedBox(height: 16),
      Container(decoration: BoxDecoration(color: const Color(0xFF191F28), borderRadius: BorderRadius.circular(18), border: Border.all(color: Colors.white.withValues(alpha: .04))),
        child: LayoutBuilder(builder: (context, constraints) {
          if (constraints.maxWidth < 700) return Column(children: ordered.take(50).map((r) => _ReadingTile(reading: r)).toList());
          return SingleChildScrollView(scrollDirection: Axis.horizontal, child: DataTable(
            headingRowHeight: 44, dataRowMinHeight: 48, dataRowMaxHeight: 58,
            columns: const [DataColumn(label: Text('TIME')), DataColumn(label: Text('TEMP °C')), DataColumn(label: Text('HUMIDITY')), DataColumn(label: Text('LIGHT LUX')), DataColumn(label: Text('NOISE dBA*')), DataColumn(label: Text('MQ-135 ADC')), DataColumn(label: Text('OCCUPANCY'))],
            rows: ordered.take(100).map((r) => DataRow(cells: [
              DataCell(Text(_dateTime(r.recordedAt), style: const TextStyle(fontSize: 11))),
              DataCell(Text(r.temperatureC.toStringAsFixed(1))), DataCell(Text('${r.humidityPct.toStringAsFixed(0)}%')),
              DataCell(Text(r.illuminanceLux.toStringAsFixed(0))), DataCell(Text(r.noiseDbA.toStringAsFixed(1))),
              DataCell(Text(r.mq135AdcRaw.toStringAsFixed(0))), DataCell(Text(r.occupied ? 'Occupied' : 'Empty')),
            ])).toList(),
          ));
        })),
      const SizedBox(height: 14),
      const Text('*INMP441 values require sound-level calibration before being interpreted as dBA.', style: TextStyle(color: Colors.white38, fontSize: 10)),
    ]);
  }
}

class _ReadingTile extends StatelessWidget {
  const _ReadingTile({required this.reading}); final TelemetryReading reading;
  @override
  Widget build(BuildContext context) => Container(padding: const EdgeInsets.all(14), decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: Color(0xFF2B323D)))), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Row(children: [Expanded(child: Text(_dateTime(reading.recordedAt), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12))), Text(reading.occupied ? 'Occupied' : 'Empty', style: TextStyle(color: reading.occupied ? const Color(0xFF70D3BC) : Colors.white54, fontSize: 10))]),
    const SizedBox(height: 9), Wrap(spacing: 14, runSpacing: 7, children: [
      '${reading.temperatureC.toStringAsFixed(1)}°C',
      '${reading.humidityPct.toStringAsFixed(0)}% RH',
      '${reading.illuminanceLux.toStringAsFixed(0)} lux',
      '${reading.noiseDbA.toStringAsFixed(0)} dBA*',
      'ADC ${reading.mq135AdcRaw.toStringAsFixed(0)}',
    ].map((e)=>Text(e,style:const TextStyle(color:Colors.white70,fontSize:10))).toList()),
  ]));
}

class _HistoryNotice extends StatelessWidget {
  const _HistoryNotice();
  @override
  Widget build(BuildContext context)=>Container(padding:const EdgeInsets.all(11),decoration:BoxDecoration(color:const Color(0xFFF6BC74).withValues(alpha:.08),borderRadius:BorderRadius.circular(12)),child:const Row(children:[Icon(Icons.info_outline,color:Color(0xFFF6BC74),size:16),SizedBox(width:8),Expanded(child:Text('Sample history is being used until a Raspberry Pi device is connected.',style:TextStyle(color:Colors.white70,fontSize:11)))]));
}

String _dateTime(DateTime value) {
  final d=value.toLocal();
  return '${d.year}-${d.month.toString().padLeft(2,'0')}-${d.day.toString().padLeft(2,'0')}  ${d.hour.toString().padLeft(2,'0')}:${d.minute.toString().padLeft(2,'0')}';
}

