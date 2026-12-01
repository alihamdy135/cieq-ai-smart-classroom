import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../models/telemetry.dart';
import '../widgets/cieq_charts.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key, required this.readings, required this.current, required this.online, required this.isDemo, required this.quality});
  final List<TelemetryReading> readings;
  final TelemetryReading current;
  final bool online, isDemo;
  final String quality;

  @override
  Widget build(BuildContext context) {
    final pad = MediaQuery.sizeOf(context).width > 1000 ? 28.0 : 16.0;
    final readingsRecent = readings.length > 36 ? readings.sublist(readings.length - 36) : readings;
    return ListView(padding: EdgeInsets.fromLTRB(pad, 10, pad, 28), children: [
      Wrap(alignment: WrapAlignment.spaceBetween, crossAxisAlignment: WrapCrossAlignment.center, runSpacing: 12, children: [
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text('Good afternoon', style: TextStyle(color: Colors.white54, fontSize: 12)), const SizedBox(height: 4), Text('Smart classroom', style: Theme.of(context).textTheme.headlineMedium)]),
        Row(mainAxisSize: MainAxisSize.min, children: [Icon(Icons.access_time, size: 15, color: Colors.white38), const SizedBox(width: 6), Text(online ? 'Updating every 5 seconds' : 'Last saved ${_time(current.recordedAt)}', style: const TextStyle(color: Colors.white54, fontSize: 11))]),
      ]),
      if (isDemo) const _Notice(text: 'Demo readings and simulated model results are shown until the Raspberry Pi sends real measurements.', icon: Icons.science_outlined),
      const SizedBox(height: 16),
      _HeroQuality(quality: quality, confidence: current.qualityConfidence, occupied: current.occupied, recordedAt: current.recordedAt, demo: isDemo),
      const SizedBox(height: 16),
      LayoutBuilder(builder: (context, constraints) {
        final columns = constraints.maxWidth > 920 ? 4 : constraints.maxWidth > 580 ? 2 : 2;
        final width = (constraints.maxWidth - (columns - 1) * 12) / columns;
        return Wrap(spacing: 12, runSpacing: 12, children: [
          _SensorCard(width: width, title: 'Temperature', value: current.temperatureC.toStringAsFixed(1), unit: '°C', icon: Icons.thermostat, color: coral, line: readings.map((e) => e.temperatureC).toList()),
          _SensorCard(width: width, title: 'Humidity', value: current.humidityPct.toStringAsFixed(0), unit: '%', icon: Icons.water_drop_outlined, color: blue, line: readings.map((e) => e.humidityPct).toList()),
          _SensorCard(width: width, title: 'Light level', value: current.illuminanceLux.toStringAsFixed(0), unit: 'lux', icon: Icons.wb_sunny_outlined, color: amber, line: readings.map((e) => e.illuminanceLux).toList()),
          _SensorCard(width: width, title: 'Noise', value: current.noiseDbA.toStringAsFixed(0), unit: 'dBA*', icon: Icons.graphic_eq, color: mint, line: readings.map((e) => e.noiseDbA).toList()),
          _SensorCard(width: width, title: 'Air quality input', value: current.mq135AdcRaw.toStringAsFixed(0), unit: 'ADC raw', icon: Icons.air_outlined, color: const Color(0xFFD18DFF), line: readings.map((e) => e.mq135AdcRaw).toList()),
          _SensorCard(width: width, title: 'Occupancy', value: current.occupied ? 'Occupied' : 'Empty', unit: 'PIR', icon: Icons.people_alt_outlined, color: current.occupied ? mint : amber, line: readings.map((e) => e.occupied ? 1.0 : 0.0).toList()),
        ]);
      }),
      const SizedBox(height: 16),
      LayoutBuilder(builder: (context, constraints) {
        final side = constraints.maxWidth > 850;
        return Flex(direction: side ? Axis.horizontal : Axis.vertical, crossAxisAlignment: CrossAxisAlignment.start, children: [
          ExpandedIf(side: side, flex: 1, child: _Panel(title: 'Classroom trends', subtitle: 'Recent sensor readings', action: '5 min', child: Column(children: [
            const Text('Temperature · °C', style: TextStyle(color: coral, fontSize: 10, fontWeight: FontWeight.w700)),
            TrendChart(values: readingsRecent.map((e) => e.temperatureC).toList(), unit: '°C', color: coral, height: 135),
            const SizedBox(height: 5),
            const Text('Humidity · %', style: TextStyle(color: blue, fontSize: 10, fontWeight: FontWeight.w700)),
            TrendChart(values: readingsRecent.map((e) => e.humidityPct).toList(), unit: '%', color: blue, height: 135),
          ]))),
          if (side) const SizedBox(width: 14) else const SizedBox(height: 14),
          ExpandedIf(side: side, flex: 1, child: _Panel(title: 'System activity', subtitle: 'Automatic response status', child: Column(children: [
            _ActivityRow(icon: Icons.people_alt_outlined, label: 'Room occupancy', value: current.occupied ? 'Occupied' : 'Empty', active: current.occupied),
            _ActivityRow(icon: Icons.air, label: 'Fan relay', value: current.fanOn ? 'On' : 'Off', active: current.fanOn),
            _ActivityRow(icon: Icons.light_mode_outlined, label: 'Warm light strip', value: current.warmLedOn ? 'On' : 'Off', active: current.warmLedOn),
            _ActivityRow(icon: Icons.light_outlined, label: 'Cool light strip', value: current.coolLedOn ? 'On' : 'Off', active: current.coolLedOn),
            _ActivityRow(icon: Icons.volume_up_outlined, label: 'Buzzer warning', value: current.buzzersActive ? (current.buzzerCorner == 0 ? 'All corners' : 'Corner ${current.buzzerCorner}') : 'Quiet', active: current.buzzersActive),
            const SizedBox(height: 6),
            const Text('MQ-135 value is displayed as raw ADC counts; calibrate the sensor before interpreting it as gas concentration.', style: TextStyle(color: Colors.white38, fontSize: 10, height: 1.5)),
          ]))),
        ]);
      }),
      const SizedBox(height: 16),
      _Panel(title: 'Sensor-to-action map', subtitle: 'How readings reach the classroom controls', child: SizedBox(height: 150, child: CustomPaint(painter: _FlowPainter(), child: const SizedBox.expand()))),
      const SizedBox(height: 12),
      const Text('*The INMP441 microphone output needs calibration before it can be reported as dBA.', style: TextStyle(color: Colors.white38, fontSize: 10)),
    ]);
  }
}

class _HeroQuality extends StatelessWidget {
  const _HeroQuality({required this.quality, required this.confidence, required this.occupied, required this.recordedAt, required this.demo});
  final String quality; final double? confidence; final bool occupied, demo; final DateTime recordedAt;
  @override
  Widget build(BuildContext context) => Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(
    borderRadius: BorderRadius.circular(22), gradient: const LinearGradient(colors: [Color(0xFFFF8582), Color(0xFFEF555D)], begin: Alignment.topLeft, end: Alignment.bottomRight),
    boxShadow: [BoxShadow(color: coral.withValues(alpha: .18), blurRadius: 28, offset: const Offset(0, 10))]),
    child: Row(children: [
      Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [const Icon(Icons.auto_awesome, size: 16), const SizedBox(width: 7), Text(demo ? 'MODEL PREVIEW' : 'AI ENVIRONMENT SCORE', style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 1))]),
        const SizedBox(height: 13), Text(demo ? 'Simulation' : quality, style: const TextStyle(fontSize: 27, fontWeight: FontWeight.w800)),
        const SizedBox(height: 4), Text(demo ? 'Replace with measured readings to assess the real room.' : (confidence == null ? 'Latest classification from the local Random Forest.' : 'Random Forest confidence ${(confidence! * 100).toStringAsFixed(0)}%'), style: const TextStyle(fontSize: 11, color: Colors.white70)),
      ])),
      Container(width: 1, height: 72, color: Colors.white24), const SizedBox(width: 18),
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('ROOM STATUS', style: TextStyle(fontSize: 9, color: Colors.white70, letterSpacing: 1)), const SizedBox(height: 8),
        Row(children: [Icon(occupied ? Icons.people_outline : Icons.meeting_room_outlined, size: 16), const SizedBox(width: 6), Text(occupied ? 'Occupied' : 'Empty', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700))]),
        const SizedBox(height: 8), Text(_time(recordedAt), style: const TextStyle(fontSize: 10, color: Colors.white70)),
      ]),
    ]));
}

class _SensorCard extends StatelessWidget {
  const _SensorCard({required this.width, required this.title, required this.value, required this.unit, required this.icon, required this.color, required this.line});
  final double width; final String title, value, unit; final IconData icon; final Color color; final List<double> line;
  @override
  Widget build(BuildContext context) => SizedBox(width: width, child: Container(padding: const EdgeInsets.fromLTRB(14, 14, 14, 8), decoration: BoxDecoration(color: const Color(0xFF191F28), borderRadius: BorderRadius.circular(18), border: Border.all(color: Colors.white.withValues(alpha: .035))), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Row(children: [Container(width: 31, height: 31, decoration: BoxDecoration(color: color.withValues(alpha: .12), borderRadius: BorderRadius.circular(10)), child: Icon(icon, color: color, size: 17)), const Spacer(), const Icon(Icons.more_horiz, color: Colors.white30, size: 18)]),
    const SizedBox(height: 12), Text(title, style: const TextStyle(color: Colors.white54, fontSize: 11)), const SizedBox(height: 3),
    Row(crossAxisAlignment: CrossAxisAlignment.end, children: [Text(value, style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w800)), const SizedBox(width: 5), Padding(padding: const EdgeInsets.only(bottom: 3), child: Text(unit, style: TextStyle(color: color, fontSize: 10, fontWeight: FontWeight.w700)))]),
    TrendChart(values: line, unit: unit, color: color, height: 54),
  ])));
}

class _ActivityRow extends StatelessWidget {
  const _ActivityRow({required this.icon, required this.label, required this.value, required this.active});
  final IconData icon; final String label, value; final bool active;
  @override
  Widget build(BuildContext context) => Padding(padding: const EdgeInsets.symmetric(vertical: 8), child: Row(children: [
    Icon(icon, size: 17, color: active ? coral : Colors.white38), const SizedBox(width: 10), Expanded(child: Text(label, style: const TextStyle(fontSize: 12, color: Colors.white70))), Text(value, style: TextStyle(fontSize: 11, color: active ? coral : Colors.white54, fontWeight: FontWeight.w700)),
  ]));
}

class _Panel extends StatelessWidget {
  const _Panel({required this.title, this.subtitle, this.action, required this.child});
  final String title; final String? subtitle, action; final Widget child;
  @override
  Widget build(BuildContext context) => Container(padding: const EdgeInsets.all(17), decoration: BoxDecoration(color: const Color(0xFF191F28), borderRadius: BorderRadius.circular(18), border: Border.all(color: Colors.white.withValues(alpha: .035))), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Row(children: [Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(title, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700)), if (subtitle != null) Padding(padding: const EdgeInsets.only(top: 3), child: Text(subtitle!, style: const TextStyle(color: Colors.white38, fontSize: 10)))])), if (action != null) Text(action!, style: const TextStyle(color: Colors.white38, fontSize: 10))]),
    const SizedBox(height: 13), child,
  ]));
}

class _LegendDot extends StatelessWidget {
  const _LegendDot({required this.color, required this.label}); final Color color; final String label;
  @override
  Widget build(BuildContext context)=>Row(mainAxisSize:MainAxisSize.min,children:[Container(width:7,height:7,decoration:BoxDecoration(color:color,shape:BoxShape.circle)),const SizedBox(width:6),Text(label,style:const TextStyle(fontSize:9,color:Colors.white54))]);
}

class _Notice extends StatelessWidget {
  const _Notice({required this.text, required this.icon}); final String text; final IconData icon;
  @override
  Widget build(BuildContext context)=>Container(margin:const EdgeInsets.only(top:14),padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:amber.withValues(alpha:.08),borderRadius:BorderRadius.circular(13),border:Border.all(color:amber.withValues(alpha:.2))),child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[Icon(icon,color:amber,size:16),const SizedBox(width:9),Expanded(child:Text(text,style:const TextStyle(color:Colors.white70,fontSize:11,height:1.45)))]));
}

class ExpandedIf extends StatelessWidget {
  const ExpandedIf({super.key, required this.side, required this.flex, required this.child}); final bool side; final int flex; final Widget child;
  @override
  Widget build(BuildContext context)=>side?Expanded(flex:flex,child:child):child;
}

class _FlowPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final nodes = [
      _Node(Offset(size.width*.12,size.height*.30),'Sensors','BME280 · BH1750',blue),
      _Node(Offset(size.width*.12,size.height*.76),'Sound + PIR','INMP441 · Motion',amber),
      _Node(Offset(size.width*.43,size.height*.52),'Raspberry Pi','Local model + control',coral),
      _Node(Offset(size.width*.76,size.height*.30),'Dashboard','Charts + history',mint),
      _Node(Offset(size.width*.76,size.height*.76),'Actuators','Fan · LEDs · buzzers',coral),
    ];
    final edge=Paint()..color=Colors.white24..strokeWidth=1.3;
    void connect(int a,int b){canvas.drawLine(nodes[a].at,nodes[b].at,edge);final d=nodes[b].at-nodes[a].at;final angle=math.atan2(d.dy,d.dx);final p1=nodes[b].at-Offset(math.cos(angle-.42)*7,math.sin(angle-.42)*7);final p2=nodes[b].at-Offset(math.cos(angle+.42)*7,math.sin(angle+.42)*7);final path=Path()..moveTo(nodes[b].at.dx,nodes[b].at.dy)..lineTo(p1.dx,p1.dy)..lineTo(p2.dx,p2.dy)..close();canvas.drawPath(path,Paint()..color=coral);}
    connect(0,2);connect(1,2);connect(2,3);connect(2,4);
    for(final n in nodes){canvas.drawCircle(n.at,22,Paint()..color=n.color.withValues(alpha:.12));canvas.drawCircle(n.at,15,Paint()..color=n.color.withValues(alpha:.18));final dot=TextPainter(text:TextSpan(text:'●',style:TextStyle(color:n.color,fontSize:12)),textDirection:TextDirection.ltr)..layout();dot.paint(canvas,n.at-Offset(dot.width/2,dot.height/2));final tp=TextPainter(text:TextSpan(text:n.title,style:const TextStyle(color:Colors.white,fontSize:10,fontWeight:FontWeight.w700)),textDirection:TextDirection.ltr)..layout(maxWidth:132);tp.paint(canvas,Offset(n.at.dx-tp.width/2,n.at.dy+27));final st=TextPainter(text:TextSpan(text:n.sub,style:const TextStyle(color:Colors.white38,fontSize:8)),textDirection:TextDirection.ltr)..layout(maxWidth:146);st.paint(canvas,Offset(n.at.dx-st.width/2,n.at.dy+41));}
  }
  @override
  bool shouldRepaint(covariant _FlowPainter oldDelegate)=>false;
}
class _Node { _Node(this.at,this.title,this.sub,this.color); final Offset at;final String title,sub;final Color color; }

String _time(DateTime value) {
  final local = value.toLocal();
  final hour = local.hour == 0 ? 12 : (local.hour > 12 ? local.hour - 12 : local.hour);
  return '${hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')} ${local.hour >= 12 ? 'PM' : 'AM'}';
}
