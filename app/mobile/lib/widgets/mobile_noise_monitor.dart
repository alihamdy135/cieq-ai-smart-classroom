import 'dart:async';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:record/record.dart';

import '../theme/cieq_palette.dart';

typedef MobileNoiseSender =
    Future<void> Function(double dbfs, DateTime sampledAt);

/// Captures PCM in memory only, reduces it to one dBFS number, then discards it.
class MobileNoiseMonitor extends StatefulWidget {
  const MobileNoiseMonitor({
    super.key,
    required this.thresholdDbfs,
    this.onSample,
  });

  final double thresholdDbfs;
  final MobileNoiseSender? onSample;

  @override
  State<MobileNoiseMonitor> createState() => _MobileNoiseMonitorState();
}

class _MobileNoiseMonitorState extends State<MobileNoiseMonitor> {
  final AudioRecorder _recorder = AudioRecorder();
  StreamSubscription<Uint8List>? _subscription;
  double _sumSquares = 0;
  int _sampleCount = 0;
  double? _latestDbfs;
  bool _active = false;
  bool _busy = false;
  bool _noiseAlertActive = false;
  DateTime? _lastSentAt;
  String? _notice;

  Future<void> _toggle() async {
    if (_active) {
      await _stop();
      return;
    }
    setState(() {
      _busy = true;
      _notice = null;
      _sumSquares = 0;
      _sampleCount = 0;
      _latestDbfs = null;
    });
    try {
      if (!await _recorder.hasPermission()) {
        throw StateError('Microphone permission was not granted.');
      }
      final stream = await _recorder.startStream(
        const RecordConfig(
          encoder: AudioEncoder.pcm16bits,
          sampleRate: 16000,
          numChannels: 1,
          autoGain: false,
          echoCancel: false,
          noiseSuppress: false,
        ),
      );
      _subscription = stream.listen(
        _consume,
        onError: (Object error) {
          if (mounted)
            setState(() => _notice = 'Microphone stream stopped: $error');
          unawaited(_stop());
        },
      );
      if (mounted) setState(() => _active = true);
    } catch (error) {
      if (mounted) setState(() => _notice = 'Microphone unavailable: $error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _consume(Uint8List bytes) {
    final usableBytes = bytes.length - (bytes.length % 2);
    if (usableBytes == 0) return;
    final data = ByteData.sublistView(bytes, 0, usableBytes);
    for (var offset = 0; offset < usableBytes; offset += 2) {
      final sample = data.getInt16(offset, Endian.little) / 32768.0;
      _sumSquares += sample * sample;
      _sampleCount += 1;
    }
    if (_sampleCount < 16000) return;
    final rms = math.sqrt(_sumSquares / _sampleCount);
    final dbfs = 20 * math.log(math.max(rms, 1 / 32768)) / math.ln10;
    final sampledAt = DateTime.now().toUtc();
    _sumSquares = 0;
    _sampleCount = 0;
    if (mounted) {
      setState(() => _latestDbfs = dbfs);
      final overThreshold = dbfs > widget.thresholdDbfs;
      if (overThreshold && !_noiseAlertActive) {
        _noiseAlertActive = true;
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          SnackBar(
            content: Text(
              'Excessive noise detected: ${dbfs.toStringAsFixed(1)} dBFS',
            ),
          ),
        );
      } else if (!overThreshold) {
        _noiseAlertActive = false;
      }
    }
    if (widget.onSample == null ||
        (_lastSentAt != null &&
            sampledAt.difference(_lastSentAt!).inSeconds < 10)) {
      return;
    }
    _lastSentAt = sampledAt;
    unawaited(_send(dbfs, sampledAt));
  }

  Future<void> _send(double dbfs, DateTime sampledAt) async {
    try {
      await widget.onSample!(dbfs, sampledAt);
      if (mounted)
        setState(
          () =>
              _notice = 'Noise feature synced. No audio was saved or uploaded.',
        );
    } catch (error) {
      if (mounted)
        setState(
          () => _notice = 'Mobile noise is local only; sync failed: $error',
        );
    }
  }

  Future<void> _stop() async {
    await _subscription?.cancel();
    _subscription = null;
    try {
      await _recorder.stop();
    } catch (_) {}
    if (mounted) setState(() => _active = false);
  }

  @override
  void dispose() {
    unawaited(_subscription?.cancel());
    unawaited(_recorder.cancel());
    unawaited(_recorder.dispose());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(Icons.mic_none, color: CieqPalette.blue, size: 19),
            const SizedBox(width: 8),
            const Expanded(
              child: Text(
                'Mobile microphone',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
            ),
            Text(
              _latestDbfs == null
                  ? '— dBFS'
                  : '${_latestDbfs!.toStringAsFixed(1)} dBFS',
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
          ],
        ),
        const SizedBox(height: 5),
        Text(
          _latestDbfs != null && _latestDbfs! > widget.thresholdDbfs
              ? 'Noise threshold exceeded (${widget.thresholdDbfs.toStringAsFixed(0)} dBFS).'
              : _active
              ? 'Monitoring while this screen is open. dBFS is device-relative, not calibrated dBA.'
              : 'Optional source when enabled. Audio is reduced to a noise feature in memory.',
          style: TextStyle(
            color: _latestDbfs != null && _latestDbfs! > widget.thresholdDbfs
                ? CieqPalette.amber
                : Colors.white54,
            fontSize: 10,
            height: 1.4,
          ),
        ),
        const SizedBox(height: 9),
        OutlinedButton.icon(
          onPressed: _busy ? null : _toggle,
          icon: _busy
              ? const SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : Icon(_active ? Icons.stop : Icons.mic),
          label: Text(
            _busy
                ? 'Starting…'
                : _active
                ? 'Stop phone microphone'
                : 'Enable phone microphone',
          ),
        ),
        if (_notice != null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(
              _notice!,
              style: const TextStyle(color: Colors.white38, fontSize: 10),
            ),
          ),
      ],
    ),
  );
}
