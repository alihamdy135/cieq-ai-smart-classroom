import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/telemetry.dart';
import '../theme/cieq_palette.dart';
import 'history_screen.dart';
import 'monitoring_screen.dart';
import 'teacher_messages_screen.dart';

/// Public room-001 monitoring. It is read-only and remains visible offline.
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
  static const _cacheKeyPrefix = 'cieq_public_room_v2:';

  final http.Client _client = http.Client();
  Timer? _timer;
  TelemetryReading _current = _emptyReading();
  List<TelemetryReading> _readings = const [];
  List<Map<String, dynamic>> _notifications = const [];
  Map<String, dynamic> _device = const {};
  DateTime? _cacheSavedAt;
  DateTime? _historyFrom;
  DateTime? _historyTo;
  bool _loading = true;
  bool _apiReachable = false;
  bool _piOnline = false;
  bool _refreshing = false;
  int _selectedSection = 0;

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
          WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed &&
          _selectedSection != 3) {
        unawaited(_refresh());
      }
    });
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
    if (state == AppLifecycleState.resumed && _selectedSection != 3) {
      unawaited(_refresh());
    }
  }

  Future<void> _boot() async {
    await _restoreCache();
    await _refresh();
  }

  Future<void> _restoreCache() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString('${_cacheKeyPrefix}${_roomId}');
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
    if (_refreshing) return;
    _refreshing = true;
    final root = _apiBase.replaceFirst(RegExp(r'/$'), '');
    final query = <String, String>{};
    if (_historyFrom != null) {
      query['from'] = _historyFrom!.toUtc().toIso8601String();
    }
    if (_historyTo != null) {
      query['to'] = _historyTo!.toUtc().toIso8601String();
    }
    final uri = Uri.parse(
      '$root/v1/public/rooms/$_roomId/overview',
    ).replace(queryParameters: query.isEmpty ? null : query);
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
        '${_cacheKeyPrefix}${_roomId}',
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
    } finally {
      _refreshing = false;
    }
  }

  void _applyBody(Map<String, dynamic> body, {required bool fromCache}) {
    final latest = body['latest'];
    final latestItem = latest is Map<String, dynamic> ? latest['item'] : null;
    final device = body['device'];
    _device = device is Map<String, dynamic>
        ? Map<String, dynamic>.from(device)
        : <String, dynamic>{};
    if (latestItem is Map<String, dynamic>) {
      final payload = latestItem['payload'];
      final reportedPayload = payload is Map<String, dynamic>
          ? Map<String, dynamic>.from(payload)
          : <String, dynamic>{};
      final deviceAction = _device['actual_action'];
      if (deviceAction is List && deviceAction.length == 4) {
        reportedPayload['actual_action'] = deviceAction;
      }
      final deviceWindowStates = _device['actual_window_states'];
      if (deviceWindowStates is List && deviceWindowStates.length == 2) {
        reportedPayload['actual_window_states'] = deviceWindowStates;
      }
      _current = TelemetryReading.fromJson({
        ...latestItem,
        'payload': reportedPayload,
        '_stale': fromCache || latest['stale'] == true,
      });
    } else {
      _current = _emptyReading();
    }

    final values = body['items'];
    _readings = values is List
        ? values
              .whereType<Map<String, dynamic>>()
              .map(
                (item) => TelemetryReading.fromJson({
                  ...item,
                  if (fromCache) '_stale': true,
                }),
              )
              .toList()
        : const [];
    final notifications = body['notifications'];
    _notifications = notifications is List
        ? notifications.whereType<Map<String, dynamic>>().toList()
        : const [];
    if (fromCache) _device['online'] = false;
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
        Expanded(child: _page()),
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
          label: 'Dashboard',
        ),
        NavigationDestination(icon: Icon(Icons.history), label: 'History'),
        NavigationDestination(
          icon: Icon(Icons.notifications_none),
          selectedIcon: Icon(Icons.notifications),
          label: 'Notifications',
        ),
        NavigationDestination(
          icon: Icon(Icons.forum_outlined),
          selectedIcon: Icon(Icons.forum),
          label: 'Teacher Messages',
        ),
        NavigationDestination(
          icon: Icon(Icons.monitor_heart_outlined),
          selectedIcon: Icon(Icons.monitor_heart),
          label: 'System Status',
        ),
      ],
    ),
  );

  Widget _page() {
    switch (_selectedSection) {
      case 0:
        return MonitoringScreen(
          current: _current,
          device: _device,
          cachedAt: _cacheSavedAt,
        );
      case 1:
        return HistoryScreen(
          readings: _readings,
          isDemo: false,
          onDateRange: (from, to) {
            setState(() {
              _historyFrom = from;
              _historyTo = to;
            });
            unawaited(_refresh());
          },
        );
      case 2:
        return _NotificationsScreen(
          items: _notifications,
          piOnline: _device['online'] == true,
          apiReachable: _apiReachable,
        );
      case 3:
        return TeacherMessagesScreen(roomId: _roomId, online: _apiReachable);
      default:
        return _SystemStatusScreen(
          device: _device,
          quality: _current.quality,
          source: _current.source,
          apiReachable: _apiReachable,
          refresh: () => unawaited(_refresh()),
        );
    }
  }

  Widget _connectionCard() {
    final color = _piOnline ? CieqPalette.mint : CieqPalette.amber;
    final title = _piOnline
        ? 'Raspberry Pi online · live room status'
        : _apiReachable
        ? 'Raspberry Pi offline · showing last available readings'
        : 'Connection unavailable · dashboard stays visible';
    final detail = !_apiReachable && _cacheSavedAt == null
        ? 'No saved readings yet. Sensor cards remain visible and will fill after the first telemetry event.'
        : _cacheSavedAt != null
        ? 'Last app sync: ${_cacheSavedAt!.toLocal().toString().split('.').first}.'
        : 'The API is reachable, but no recent Pi heartbeat is available.';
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

class _NotificationsScreen extends StatelessWidget {
  const _NotificationsScreen({
    required this.items,
    required this.piOnline,
    required this.apiReachable,
  });
  final List<Map<String, dynamic>> items;
  final bool piOnline;
  final bool apiReachable;
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(18),
    children: [
      Text('Notifications', style: Theme.of(context).textTheme.headlineMedium),
      const SizedBox(height: 6),
      const Text(
        'Events reported by the Raspberry Pi. No notification changes hardware state.',
        style: TextStyle(color: Colors.white60, fontSize: 12),
      ),
      if (!apiReachable || !piOnline)
        const Card(
          child: ListTile(
            leading: Icon(Icons.cloud_off_outlined),
            title: Text('Raspberry Pi offline'),
            subtitle: Text(
              'This is a current connection warning. Historical notifications remain below.',
            ),
          ),
        ),
      if (items.isEmpty)
        const Padding(
          padding: EdgeInsets.only(top: 30),
          child: Text(
            'No notification events are available.',
            style: TextStyle(color: Colors.white60),
          ),
        ),
      for (final item in items)
        Card(
          child: ListTile(
            leading: const Icon(Icons.notifications_outlined),
            title: Text(
              item['message']?.toString() ??
                  item['code']?.toString() ??
                  'Device notification',
            ),
            subtitle: Text(
              '${item['status'] ?? 'event'} · ${item['observed_at'] ?? ''}',
            ),
          ),
        ),
    ],
  );
}

class _SystemStatusScreen extends StatelessWidget {
  const _SystemStatusScreen({
    required this.device,
    required this.quality,
    required this.source,
    required this.apiReachable,
    required this.refresh,
  });
  final Map<String, dynamic> device;
  final Map<String, String> quality;
  final String source;
  final bool apiReachable;
  final VoidCallback refresh;
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(18),
    children: [
      Row(
        children: [
          Expanded(
            child: Text(
              'System Status',
              style: Theme.of(context).textTheme.headlineMedium,
            ),
          ),
          IconButton(onPressed: refresh, icon: const Icon(Icons.refresh)),
        ],
      ),
      _StatusPanel(
        title: 'Cloud API',
        value: apiReachable ? 'Reachable' : 'Unavailable',
      ),
      _StatusPanel(
        title: 'Raspberry Pi',
        value: device['online'] == true ? 'Online' : 'Offline / stale',
      ),
      _StatusPanel(title: 'Data source', value: source),
      if (device['last_contact_at'] != null)
        _StatusPanel(
          title: 'Last Pi contact',
          value: device['last_contact_at'].toString(),
        ),
      if (device['last_ack_at'] != null)
        _StatusPanel(
          title: 'Last acknowledged state event',
          value: device['last_ack_at'].toString(),
        ),
      const SizedBox(height: 10),
      Text('Sensor health', style: Theme.of(context).textTheme.titleMedium),
      for (final entry in quality.entries)
        _StatusPanel(title: entry.key, value: entry.value),
    ],
  );
}

class _StatusPanel extends StatelessWidget {
  const _StatusPanel({required this.title, required this.value});
  final String title, value;
  @override
  Widget build(BuildContext context) => Card(
    child: ListTile(
      dense: true,
      title: Text(title),
      trailing: Text(value, style: const TextStyle(color: Colors.white70)),
    ),
  );
}
