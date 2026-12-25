import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';
import 'dashboard_screen.dart';

/// Public classroom overview. It only calls the explicitly read-only public API.
class PublicDashboardScreen extends StatefulWidget {
  const PublicDashboardScreen({super.key});

  @override
  State<PublicDashboardScreen> createState() => _PublicDashboardScreenState();
}

class _PublicDashboardScreenState extends State<PublicDashboardScreen> {
  static const _apiBase = String.fromEnvironment(
    'CIEQ_API_BASE_URL',
    defaultValue: 'http://127.0.0.1:3000/api',
  );
  static const _roomId = String.fromEnvironment(
    'CIEQ_PUBLIC_ROOM_ID',
    defaultValue: 'room-001',
  );

  final http.Client _client = http.Client();
  Timer? _timer;
  TelemetryReading _current = TelemetryReading.empty();
  List<TelemetryReading> _readings = const [];
  bool _loading = true;
  bool _online = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    unawaited(_refresh());
    _timer = Timer.periodic(const Duration(seconds: 30), (_) {
      if (mounted) unawaited(_refresh());
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _client.close();
    super.dispose();
  }

  Future<void> _refresh() async {
    final root = _apiBase.replaceFirst(RegExp(r'/$'), '');
    final uri = Uri.parse('$root/v1/public/rooms/$_roomId/overview');
    try {
      final response = await _client
          .get(uri, headers: const {'Accept': 'application/json'})
          .timeout(const Duration(seconds: 8));
      if (response.statusCode != 200) {
        throw StateError('The public classroom endpoint returned an error.');
      }
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      final latest = body['latest'];
      final latestItem = latest is Map<String, dynamic> ? latest['item'] : null;
      final current = latestItem is Map<String, dynamic>
          ? TelemetryReading.fromJson({
              ...latestItem,
              '_stale': latest['stale'] == true,
            })
          : TelemetryReading.empty();
      final items = body['items'];
      final readings = items is List
          ? items
                .whereType<Map<String, dynamic>>()
                .map(TelemetryReading.fromJson)
                .toList()
          : <TelemetryReading>[];
      if (!mounted) return;
      setState(() {
        _current = current;
        _readings = readings;
        _online = true;
        _loading = false;
        _error = null;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _online = false;
        _loading = false;
        _error = 'Live classroom data is temporarily unavailable.';
      });
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('CIEQ-AI Smart Classroom'),
      actions: [
        IconButton(
          tooltip: 'Refresh classroom data',
          onPressed: _loading ? null : () => unawaited(_refresh()),
          icon: const Icon(Icons.refresh),
        ),
        const SizedBox(width: 8),
      ],
    ),
    body: Column(
      children: [
        Container(
          width: double.infinity,
          margin: const EdgeInsets.fromLTRB(16, 4, 16, 8),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
          decoration: BoxDecoration(
            color: CieqPalette.surface,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: CieqPalette.border),
          ),
          child: const Text(
            'Public read-only view · Controls, settings, and teacher feedback are unavailable.',
            style: TextStyle(color: Colors.white70, fontSize: 12),
          ),
        ),
        Expanded(child: _content()),
      ],
    ),
  );

  Widget _content() {
    if (_loading && _readings.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (!_online && _readings.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off_outlined, size: 32),
              const SizedBox(height: 12),
              Text(_error ?? 'Could not load classroom data.'),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: () => unawaited(_refresh()),
                icon: const Icon(Icons.refresh),
                label: const Text('Try again'),
              ),
            ],
          ),
        ),
      );
    }
    if (_readings.isEmpty) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Text('No classroom telemetry has reached the API yet.'),
        ),
      );
    }
    return DashboardScreen(
      current: _current,
      readings: _readings,
      online: _online,
      isDemo: _current.isSimulated,
    );
  }
}
