import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';
import 'control_screen.dart';
import 'dashboard_screen.dart';

/// Room 001 guest UI. The layout remains usable offline and cached values are
/// always read-only. Public commands are short-lived and the Pi still applies
/// its local supervised/manual safety gates.
class PublicDashboardScreen extends StatefulWidget {
  const PublicDashboardScreen({super.key});

  @override
  State<PublicDashboardScreen> createState() => _PublicDashboardScreenState();
}

class _PublicDashboardScreenState extends State<PublicDashboardScreen>
    with WidgetsBindingObserver {
  static const _apiBase = String.fromEnvironment(
    'CIEQ_API_BASE_URL',
    defaultValue: 'http://127.0.0.1:3000/api',
  );
  static const _roomId = String.fromEnvironment(
    'CIEQ_PUBLIC_ROOM_ID',
    defaultValue: 'room-001',
  );
  static const _cacheKeyPrefix = 'cieq_public_room_v1:';

  final http.Client _client = http.Client();
  Timer? _timer;
  TelemetryReading _current = _emptyReading();
  List<TelemetryReading> _readings = const [];
  Map<String, dynamic> _device = const {};
  DateTime? _cacheSavedAt;
  bool _loading = true;
  bool _apiReachable = false;
  bool _piOnline = false;
  bool _busyCommand = false;
  int _selectedSection = 0;
  String? _notice;

  static TelemetryReading _emptyReading() => TelemetryReading.fromJson({
    'room_id': _roomId,
    'source': 'none',
    'payload': const {'observation': const {}},
  });

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    unawaited(_boot());
    _timer = Timer.periodic(const Duration(seconds: 15), (_) {
      if (mounted &&
          WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed) {
        unawaited(_refresh());
      }
    });
  }

  Future<void> _boot() async {
    await _restoreCache();
    await _refresh();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    _client.close();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) unawaited(_refresh());
  }

  Future<void> _restoreCache() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString('$_cacheKeyPrefix$_roomId');
      if (raw == null) {
        if (mounted) setState(() => _loading = false);
        return;
      }
      final cached = jsonDecode(raw) as Map<String, dynamic>;
      final body = cached['body'];
      if (body is! Map<String, dynamic>) throw const FormatException();
      _applyBody(body, fromCache: true);
      if (mounted) {
        setState(() {
          _cacheSavedAt = DateTime.tryParse(
            cached['saved_at']?.toString() ?? '',
          )?.toLocal();
          _loading = false;
          _apiReachable = false;
          _piOnline = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _refresh() async {
    final root = _apiBase.replaceFirst(RegExp(r'/$'), '');
    final uri = Uri.parse('$root/v1/public/rooms/$_roomId/overview');
    try {
      final response = await _client
          .get(uri, headers: const {'Accept': 'application/json'})
          .timeout(const Duration(seconds: 8));
      if (response.statusCode != 200) {
        throw StateError('The classroom API returned ${response.statusCode}.');
      }
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      _applyBody(body, fromCache: false);
      final prefs = await SharedPreferences.getInstance();
      final savedAt = DateTime.now().toUtc();
      await prefs.setString(
        '$_cacheKeyPrefix$_roomId',
        jsonEncode({'saved_at': savedAt.toIso8601String(), 'body': body}),
      );
      if (!mounted) return;
      setState(() {
        _apiReachable = true;
        _piOnline = _device['online'] == true;
        _cacheSavedAt = savedAt.toLocal();
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _apiReachable = false;
        _piOnline = false;
        _device = {..._device, 'online': false};
        _loading = false;
      });
    }
  }

  void _applyBody(Map<String, dynamic> body, {required bool fromCache}) {
    final latest = body['latest'];
    final latestItem = latest is Map<String, dynamic> ? latest['item'] : null;
    if (latestItem is Map<String, dynamic>) {
      _current = TelemetryReading.fromJson({
        ...latestItem,
        '_stale': fromCache || latest['stale'] == true,
      });
    } else if (_current.source == 'none') {
      _current = _emptyReading();
    }

    final items = body['items'];
    final nextReadings = items is List
        ? items
              .whereType<Map<String, dynamic>>()
              .map(
                (item) => TelemetryReading.fromJson({
                  ...item,
                  if (fromCache) '_stale': true,
                }),
              )
              .toList()
        : <TelemetryReading>[];
    if (nextReadings.isNotEmpty) _readings = nextReadings;

    final device = body['device'];
    _device = device is Map<String, dynamic>
        ? Map<String, dynamic>.from(device)
        : <String, dynamic>{};
    if (fromCache) _device['online'] = false;
  }

  Future<Map<String, dynamic>?> _sendPublicCommand(
    Map<String, dynamic> command,
  ) async {
    if (!_apiReachable || !_piOnline) {
      setState(() => _notice = 'Pi is offline. Control requests are disabled.');
      return null;
    }
    setState(() {
      _busyCommand = true;
      _notice = null;
    });
    try {
      final root = _apiBase.replaceFirst(RegExp(r'/$'), '');
      final response = await _client
          .post(
            Uri.parse('$root/v1/public/rooms/$_roomId/commands'),
            headers: const {
              'Accept': 'application/json',
              'Content-Type': 'application/json',
            },
            body: jsonEncode(command),
          )
          .timeout(const Duration(seconds: 8));
      final body = jsonDecode(response.body);
      if (response.statusCode != 200 && response.statusCode != 202) {
        final message = body is Map && body['error'] is Map
            ? (body['error'] as Map)['message']?.toString()
            : null;
        throw StateError(
          message ?? 'Control request failed (${response.statusCode}).',
        );
      }
      if (body is! Map<String, dynamic>) {
        throw const FormatException('Invalid control response.');
      }
      if (mounted) {
        setState(() {
          _notice =
              'Request ${body['status'] ?? 'pending'}. It is not an applied output until the Pi acknowledges it.';
        });
      }
      unawaited(Future<void>.delayed(const Duration(seconds: 2), _refresh));
      return body;
    } catch (error) {
      if (mounted) setState(() => _notice = 'Request not sent: $error');
      return null;
    } finally {
      if (mounted) setState(() => _busyCommand = false);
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
        _connectionCard(),
        if (_notice != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: _NoticeCard(text: _notice!),
          ),
        Expanded(
          child: _selectedSection == 0
              ? DashboardScreen(
                  current: _current,
                  readings: _readings,
                  online: _piOnline,
                  isDemo: _current.isSimulated,
                  deviceStatus: _device,
                )
              : ControlScreen(
                  online: _apiReachable && _piOnline,
                  mode: _device['mode']?.toString() ?? _current.mode,
                  isAdmin: false,
                  busy: _busyCommand,
                  notice: _notice,
                  onSend: _sendPublicCommand,
                ),
        ),
      ],
    ),
    bottomNavigationBar: NavigationBar(
      selectedIndex: _selectedSection,
      onDestinationSelected: (index) =>
          setState(() => _selectedSection = index),
      destinations: const [
        NavigationDestination(
          icon: Icon(Icons.dashboard_outlined),
          selectedIcon: Icon(Icons.dashboard),
          label: 'Classroom',
        ),
        NavigationDestination(
          icon: Icon(Icons.tune_outlined),
          selectedIcon: Icon(Icons.tune),
          label: 'Controls',
        ),
      ],
    ),
  );

  Widget _connectionCard() {
    final color = _piOnline ? CieqPalette.mint : CieqPalette.amber;
    final title = _piOnline
        ? 'Raspberry Pi online · live room status'
        : _apiReachable
        ? 'Raspberry Pi offline · cached readings are read-only'
        : 'Connection unavailable · classroom remains visible';
    final detail = _piOnline
        ? 'Controls are available subject to the Pi’s supervised safety gates.'
        : _cacheSavedAt != null
        ? 'Last app sync: ${_cacheSavedAt!.toLocal().toString().split('.').first}. Controls are disabled until the Pi reconnects.'
        : _apiReachable
        ? 'The API is reachable, but no Pi heartbeat is available yet. Controls are disabled.'
        : 'No saved readings yet. The dashboard will fill when telemetry reaches this app.';
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.fromLTRB(16, 4, 16, 10),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: CieqPalette.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: color.withValues(alpha: .55)),
      ),
      child: Row(
        children: [
          Icon(
            _piOnline ? Icons.cloud_done_outlined : Icons.cloud_off_outlined,
            color: color,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: TextStyle(color: color, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 3),
                Text(
                  detail,
                  style: const TextStyle(color: Colors.white70, fontSize: 11),
                ),
              ],
            ),
          ),
          if (_loading)
            const SizedBox(
              width: 16,
              height: 16,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
        ],
      ),
    );
  }
}

class _NoticeCard extends StatelessWidget {
  const _NoticeCard({required this.text});
  final String text;

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: const EdgeInsets.all(12),
    decoration: BoxDecoration(
      color: CieqPalette.surfaceRaised,
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: CieqPalette.border),
    ),
    child: Text(
      text,
      style: const TextStyle(color: Colors.white70, fontSize: 11),
    ),
  );
}
