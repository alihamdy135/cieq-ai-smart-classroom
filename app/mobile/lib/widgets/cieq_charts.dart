import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../theme/cieq_palette.dart';

const coral = CieqPalette.coral;
const amber = CieqPalette.amber;
const blue = CieqPalette.blue;
const mint = CieqPalette.mint;
const chartGrid = CieqPalette.border;

class TrendChart extends StatelessWidget {
  const TrendChart({
    super.key,
    required this.values,
    required this.unit,
    this.color = coral,
    this.height = 190,
  });
  final List<double> values;
  final String unit;
  final Color color;
  final double height;
  @override
  Widget build(BuildContext context) => SizedBox(
    height: height,
    width: double.infinity,
    child: CustomPaint(
      painter: _TrendPainter(
        values,
        unit,
        color,
        Theme.of(context).colorScheme.onSurfaceVariant,
      ),
    ),
  );
}

class _TrendPainter extends CustomPainter {
  _TrendPainter(this.values, this.unit, this.color, this.labelColor);
  final List<double> values;
  final String unit;
  final Color color;
  final Color labelColor;
  @override
  void paint(Canvas canvas, Size size) {
    const left = 42.0, right = 10.0, top = 14.0, bottom = 25.0;
    final plot = Rect.fromLTRB(
      left,
      top,
      size.width - right,
      size.height - bottom,
    );
    if (plot.width <= 0 || plot.height <= 0) return;
    final list = values.isEmpty ? [0.0] : values;
    final minV = list.reduce((a, b) => math.min(a, b).toDouble()),
        maxV = list.reduce((a, b) => math.max(a, b).toDouble());
    final pad = math.max((maxV - minV) * .22, .5).toDouble();
    final lo = minV - pad, hi = maxV + pad;
    final grid = Paint()
      ..color = chartGrid
      ..strokeWidth = 1;
    final textStyle = TextStyle(color: labelColor, fontSize: 10);
    for (var i = 0; i < 4; i++) {
      final y = plot.top + plot.height * i / 3;
      canvas.drawLine(Offset(plot.left, y), Offset(plot.right, y), grid);
      final value = hi - (hi - lo) * i / 3;
      final tp =
          TextPainter(
              text: TextSpan(
                text: '${value.toStringAsFixed(0)} $unit',
                style: textStyle,
              ),
            )
            ..textDirection = TextDirection.ltr
            ..layout(maxWidth: left - 3);
      tp.paint(canvas, Offset(0, y - 7));
    }
    final path = Path();
    final fill = Path();
    for (var i = 0; i < list.length; i++) {
      final x =
          plot.left +
          (list.length == 1 ? .5 : i / (list.length - 1)) * plot.width;
      final y = plot.bottom - ((list[i] - lo) / (hi - lo)) * plot.height;
      if (i == 0) {
        path.moveTo(x, y);
        fill.moveTo(x, plot.bottom);
        fill.lineTo(x, y);
      } else {
        path.lineTo(x, y);
        fill.lineTo(x, y);
      }
    }
    fill.lineTo(plot.right, plot.bottom);
    fill.close();
    canvas.drawPath(
      fill,
      Paint()
        ..shader = LinearGradient(
          colors: [color.withValues(alpha: .28), color.withValues(alpha: .01)],
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
        ).createShader(plot),
    );
    canvas.drawPath(
      path,
      Paint()
        ..color = color
        ..strokeWidth = 2.5
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round,
    );
    final last = list.last;
    final y = plot.bottom - ((last - lo) / (hi - lo)) * plot.height;
    final x = plot.right;
    canvas.drawCircle(Offset(x, y), 4.5, Paint()..color = color);
    final caption =
        TextPainter(
            text: TextSpan(
              text: '${last.toStringAsFixed(1)} $unit',
              style: TextStyle(
                color: color,
                fontSize: 11,
                fontWeight: FontWeight.w700,
              ),
            ),
          )
          ..textDirection = TextDirection.ltr
          ..layout();
    caption.paint(
      canvas,
      Offset(x - caption.width, math.max(0, y - 20).toDouble()),
    );
  }

  @override
  bool shouldRepaint(covariant _TrendPainter oldDelegate) =>
      oldDelegate.values != values || oldDelegate.color != color;
}

class LearningChart extends StatelessWidget {
  const LearningChart({
    super.key,
    required this.fractions,
    required this.train,
    required this.validation,
    this.height = 190,
  });
  final List<double> fractions;
  final List<double> train;
  final List<double> validation;
  final double height;
  @override
  Widget build(BuildContext context) => SizedBox(
    height: height,
    width: double.infinity,
    child: CustomPaint(
      painter: _LearningPainter(
        fractions,
        train,
        validation,
        Theme.of(context).colorScheme.onSurfaceVariant,
      ),
    ),
  );
}

class _LearningPainter extends CustomPainter {
  _LearningPainter(this.xs, this.train, this.validation, this.labelColor);
  final List<double> xs, train, validation;
  final Color labelColor;
  @override
  void paint(Canvas canvas, Size size) {
    const left = 36.0, right = 12.0, top = 12.0, bottom = 26.0;
    final plot = Rect.fromLTRB(
      left,
      top,
      size.width - right,
      size.height - bottom,
    );
    if (plot.width <= 0 || plot.height <= 0) return;
    final grid = Paint()
      ..color = chartGrid
      ..strokeWidth = 1;
    final style = TextStyle(color: labelColor, fontSize: 9);
    for (var i = 0; i <= 4; i++) {
      final y = plot.bottom - plot.height * i / 4;
      canvas.drawLine(Offset(plot.left, y), Offset(plot.right, y), grid);
      final text =
          TextPainter(
              text: TextSpan(text: '${(i * 25)}%', style: style),
            )
            ..textDirection = TextDirection.ltr
            ..layout();
      text.paint(canvas, Offset(0, y - 6));
    }
    void series(List<double> values, Color c) {
      if (values.isEmpty) return;
      final path = Path();
      for (var i = 0; i < values.length; i++) {
        final x =
            plot.left +
            (values.length == 1 ? .5 : i / (values.length - 1)) * plot.width;
        final y = plot.bottom - values[i] * plot.height;
        if (i == 0)
          path.moveTo(x, y);
        else
          path.lineTo(x, y);
        canvas.drawCircle(Offset(x, y), 3.5, Paint()..color = c);
      }
      canvas.drawPath(
        path,
        Paint()
          ..color = c
          ..strokeWidth = 2.5
          ..style = PaintingStyle.stroke
          ..strokeCap = StrokeCap.round,
      );
    }

    series(train, coral);
    series(validation, blue);
    for (var i = 0; i < xs.length; i++) {
      final x =
          plot.left + (xs.length == 1 ? .5 : i / (xs.length - 1)) * plot.width;
      final text =
          TextPainter(
              text: TextSpan(text: '${(xs[i] * 100).round()}%', style: style),
            )
            ..textDirection = TextDirection.ltr
            ..layout();
      text.paint(canvas, Offset(x - text.width / 2, plot.bottom + 8));
    }
  }

  @override
  bool shouldRepaint(covariant _LearningPainter oldDelegate) =>
      oldDelegate.train != train || oldDelegate.validation != validation;
}

class MetricCurvesChart extends StatelessWidget {
  const MetricCurvesChart({
    super.key,
    required this.fractions,
    required this.series,
    this.height = 210,
  });
  final List<double> fractions;
  final Map<String, List<double>> series;
  final double height;
  @override
  Widget build(BuildContext context) => SizedBox(
    height: height,
    width: double.infinity,
    child: CustomPaint(
      painter: _MetricCurvesPainter(
        fractions,
        series,
        Theme.of(context).colorScheme.onSurfaceVariant,
      ),
    ),
  );
}

class _MetricCurvesPainter extends CustomPainter {
  _MetricCurvesPainter(this.xs, this.series, this.labelColor);
  final List<double> xs;
  final Map<String, List<double>> series;
  final Color labelColor;
  static const colors = [
    coral,
    blue,
    amber,
    mint,
    CieqPalette.lavender,
    CieqPalette.sky,
    CieqPalette.rose,
  ];
  @override
  void paint(Canvas canvas, Size size) {
    const left = 36.0, right = 10.0, top = 12.0, bottom = 25.0;
    final plot = Rect.fromLTRB(
      left,
      top,
      size.width - right,
      size.height - bottom,
    );
    if (plot.width <= 0 || plot.height <= 0) return;
    final grid = Paint()
      ..color = chartGrid
      ..strokeWidth = 1;
    final style = TextStyle(color: labelColor, fontSize: 9);
    for (var i = 0; i <= 4; i++) {
      final y = plot.bottom - plot.height * i / 4;
      canvas.drawLine(Offset(plot.left, y), Offset(plot.right, y), grid);
      final label =
          TextPainter(
              text: TextSpan(text: '${i * 25}%', style: style),
            )
            ..textDirection = TextDirection.ltr
            ..layout();
      label.paint(canvas, Offset(0, y - 6));
    }
    var colorIndex = 0;
    for (final values in series.values) {
      final path = Path();
      for (var i = 0; i < values.length; i++) {
        final x =
            plot.left +
            (values.length == 1 ? .5 : i / (values.length - 1)) * plot.width;
        final y =
            plot.bottom - values[i].clamp(0.0, 1.0).toDouble() * plot.height;
        if (i == 0)
          path.moveTo(x, y);
        else
          path.lineTo(x, y);
        canvas.drawCircle(
          Offset(x, y),
          2.2,
          Paint()..color = colors[colorIndex % colors.length],
        );
      }
      canvas.drawPath(
        path,
        Paint()
          ..color = colors[colorIndex % colors.length]
          ..strokeWidth = 1.8
          ..style = PaintingStyle.stroke,
      );
      colorIndex++;
    }
    for (var i = 0; i < xs.length; i++) {
      final x =
          plot.left + (xs.length == 1 ? .5 : i / (xs.length - 1)) * plot.width;
      final label =
          TextPainter(
              text: TextSpan(text: '${(xs[i] * 100).round()}%', style: style),
            )
            ..textDirection = TextDirection.ltr
            ..layout();
      label.paint(canvas, Offset(x - label.width / 2, plot.bottom + 7));
    }
  }

  @override
  bool shouldRepaint(covariant _MetricCurvesPainter oldDelegate) =>
      oldDelegate.series != series;
}

class RocChart extends StatelessWidget {
  const RocChart({super.key, required this.curves, this.height = 190});
  final Map<String, dynamic> curves;
  final double height;
  @override
  Widget build(BuildContext context) => SizedBox(
    height: height,
    width: double.infinity,
    child: CustomPaint(painter: _RocPainter(curves)),
  );
}

class TimeSeriesPoint {
  const TimeSeriesPoint(this.at, this.value);
  final DateTime at;
  final double? value;
}

/// Timestamp-scaled chart. Null samples break the line and are never filled.
class LiveTimelineChart extends StatelessWidget {
  const LiveTimelineChart({
    super.key,
    required this.points,
    required this.start,
    required this.end,
    required this.unit,
    required this.color,
    this.binary = false,
    this.height = 178,
  });
  final List<TimeSeriesPoint> points;
  final DateTime start;
  final DateTime end;
  final String unit;
  final Color color;
  final bool binary;
  final double height;

  @override
  Widget build(BuildContext context) => SizedBox(
    height: height,
    width: double.infinity,
    child: CustomPaint(
      painter: _LiveTimelinePainter(
        points,
        start,
        end,
        unit,
        color,
        binary,
        Theme.of(context).colorScheme.onSurfaceVariant,
      ),
    ),
  );
}

class _LiveTimelinePainter extends CustomPainter {
  _LiveTimelinePainter(this.points, this.start, this.end, this.unit, this.color, this.binary, this.labelColor);
  final List<TimeSeriesPoint> points;
  final DateTime start, end;
  final String unit;
  final Color color, labelColor;
  final bool binary;

  @override
  void paint(Canvas canvas, Size size) {
    const left = 45.0, right = 10.0, top = 12.0, bottom = 28.0;
    final plot = Rect.fromLTRB(left, top, size.width - right, size.height - bottom);
    if (plot.width <= 0 || plot.height <= 0) return;
    final valid = points.where((p) => p.value != null && p.at.isAfter(start.subtract(const Duration(milliseconds: 1))) && p.at.isBefore(end.add(const Duration(milliseconds: 1)))).toList();
    double low = binary ? 0 : 0;
    double high = binary ? 1 : 1;
    if (!binary && valid.isNotEmpty) {
      low = valid.map((p) => p.value!).reduce((a, b) => math.min(a, b).toDouble());
      high = valid.map((p) => p.value!).reduce((a, b) => math.max(a, b).toDouble());
      final pad = math.max((high - low) * .12, .5).toDouble();
      low -= pad;
      high += pad;
    }
    final grid = Paint()..color = chartGrid..strokeWidth = 1;
    final style = TextStyle(color: labelColor, fontSize: 9);
    for (var i = 0; i <= 3; i++) {
      final y = plot.bottom - plot.height * i / 3;
      canvas.drawLine(Offset(plot.left, y), Offset(plot.right, y), grid);
      final label = binary ? (i >= 2 ? 'ON' : i == 0 ? 'OFF' : '') : (high - (high - low) * i / 3).toStringAsFixed(1);
      if (label.isNotEmpty) {
        final tp = TextPainter(text: TextSpan(text: label, style: style), textDirection: TextDirection.ltr)..layout(maxWidth: left - 3);
        tp.paint(canvas, Offset(0, y - 6));
      }
    }
    for (var i = 0; i <= 2; i++) {
      final x = plot.left + plot.width * i / 2;
      canvas.drawLine(Offset(x, plot.top), Offset(x, plot.bottom), grid);
      final at = start.add(Duration(milliseconds: ((end.difference(start).inMilliseconds) * i / 2).round())).toLocal();
      final label = '${at.hour.toString().padLeft(2, '0')}:${at.minute.toString().padLeft(2, '0')}:${at.second.toString().padLeft(2, '0')}';
      final tp = TextPainter(text: TextSpan(text: label, style: style), textDirection: TextDirection.ltr)..layout();
      tp.paint(canvas, Offset(x - tp.width / 2, plot.bottom + 8));
    }
    if (valid.isEmpty) {
      final tp = TextPainter(text: TextSpan(text: 'No valid samples in this range', style: style), textDirection: TextDirection.ltr)..layout();
      tp.paint(canvas, Offset(plot.center.dx - tp.width / 2, plot.center.dy - 6));
      return;
    }
    Offset position(TimeSeriesPoint p) {
      final fraction = end.isAfter(start) ? p.at.difference(start).inMicroseconds / end.difference(start).inMicroseconds : 1.0;
      final yValue = (p.value!.clamp(low, high).toDouble() - low) / (high - low == 0 ? 1 : high - low);
      return Offset(plot.left + fraction.clamp(0, 1).toDouble() * plot.width, plot.bottom - yValue * plot.height);
    }
    final path = Path();
    var hasPath = false;
    Offset? previous;
    for (final point in points) {
      if (!point.at.isAfter(start.subtract(const Duration(milliseconds: 1))) || !point.at.isBefore(end.add(const Duration(milliseconds: 1)))) continue;
      if (point.value == null) { previous = null; hasPath = false; continue; }
      final current = position(point);
      if (previous == null) {
        path.moveTo(current.dx, current.dy);
        hasPath = true;
      } else if (binary) {
        path.lineTo(current.dx, previous.dy);
        path.lineTo(current.dx, current.dy);
      } else {
        path.lineTo(current.dx, current.dy);
      }
      canvas.drawCircle(current, 2.5, Paint()..color = color);
      previous = current;
    }
    if (hasPath) canvas.drawPath(path, Paint()..color = color..strokeWidth = 2..style = PaintingStyle.stroke..strokeCap = StrokeCap.round);
    final last = valid.last;
    final point = position(last);
    final valueText = binary ? (last.value! >= .5 ? 'ON' : 'OFF') : '${last.value!.toStringAsFixed(1)} $unit';
    final caption = TextPainter(text: TextSpan(text: valueText, style: TextStyle(color: color, fontWeight: FontWeight.w700, fontSize: 10)), textDirection: TextDirection.ltr)..layout();
    caption.paint(canvas, Offset((point.dx - caption.width).clamp(plot.left, plot.right - caption.width).toDouble(), (point.dy - 19).clamp(plot.top, plot.bottom).toDouble()));
  }

  @override
  bool shouldRepaint(covariant _LiveTimelinePainter oldDelegate) => oldDelegate.points != points || oldDelegate.start != start || oldDelegate.end != end || oldDelegate.color != color || oldDelegate.binary != binary;
}

class _RocPainter extends CustomPainter {
  _RocPainter(this.curves);
  final Map<String, dynamic> curves;
  @override
  void paint(Canvas canvas, Size size) {
    const pad = 22.0;
    final plot = Rect.fromLTRB(pad, pad, size.width - pad, size.height - pad);
    if (plot.width <= 0 || plot.height <= 0) return;
    final grid = Paint()
      ..color = chartGrid
      ..strokeWidth = 1;
    for (var i = 0; i <= 4; i++) {
      final t = i / 4;
      canvas.drawLine(
        Offset(plot.left + t * plot.width, plot.top),
        Offset(plot.left + t * plot.width, plot.bottom),
        grid,
      );
      canvas.drawLine(
        Offset(plot.left, plot.bottom - t * plot.height),
        Offset(plot.right, plot.bottom - t * plot.height),
        grid,
      );
    }
    canvas.drawLine(
      Offset(plot.left, plot.bottom),
      Offset(plot.right, plot.top),
      Paint()
        ..color = Colors.white24
        ..strokeWidth = 1
        ..style = PaintingStyle.stroke,
    );
    final colors = [coral, amber, blue];
    var classIndex = 0;
    for (final entry in curves.entries) {
      final row = entry.value as Map<String, dynamic>;
      final fpr = (row['fpr'] as List<dynamic>? ?? [])
          .map((e) => (e as num).toDouble())
          .toList();
      final tpr = (row['tpr'] as List<dynamic>? ?? [])
          .map((e) => (e as num).toDouble())
          .toList();
      final path = Path();
      for (var i = 0; i < fpr.length; i++) {
        final x = plot.left + fpr[i] * plot.width;
        final y = plot.bottom - tpr[i] * plot.height;
        if (i == 0)
          path.moveTo(x, y);
        else
          path.lineTo(x, y);
      }
      canvas.drawPath(
        path,
        Paint()
          ..color = colors[classIndex % colors.length]
          ..strokeWidth = 2.2
          ..style = PaintingStyle.stroke,
      );
      classIndex++;
    }
  }

  @override
  bool shouldRepaint(covariant _RocPainter oldDelegate) =>
      oldDelegate.curves != curves;
}

class MiniBar extends StatelessWidget {
  const MiniBar({
    super.key,
    required this.label,
    required this.value,
    required this.maxValue,
    required this.color,
    this.suffix = '',
  });
  final String label;
  final double value;
  final double maxValue;
  final Color color;
  final String suffix;
  @override
  Widget build(BuildContext context) {
    final fraction = maxValue <= 0
        ? 0.0
        : (value / maxValue).clamp(0.0, 1.0).toDouble();
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  label,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
              Text(
                '${value.toStringAsFixed(2)}$suffix',
                style: Theme.of(
                  context,
                ).textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w700),
              ),
            ],
          ),
          const SizedBox(height: 6),
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: LinearProgressIndicator(
              value: fraction,
              minHeight: 7,
              backgroundColor: CieqPalette.border,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}
