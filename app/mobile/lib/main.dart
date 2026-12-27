import 'dart:async';
import 'dart:convert';
import 'dart:math';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'firebase_options.dart';
import 'models/telemetry.dart';
import 'screens/control_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/feature_screens.dart';
import 'screens/history_screen.dart';
import 'screens/login_screen.dart';
import 'screens/public_dashboard_screen.dart';
import 'services/api_client.dart';
import 'theme/cieq_palette.dart';
import 'widgets/cieq_charts.dart';

const _runtimeMode = String.fromEnvironment('CIEQ_MODE', defaultValue: 'live');
const _publicGuest = bool.fromEnvironment(
  'CIEQ_PUBLIC_GUEST',
  defaultValue: bool.fromEnvironment('CIEQ_PUBLIC_READ_ONLY'),
);

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  try {
    final options = DefaultFirebaseOptions.currentPlatform;
    if (Firebase.apps.isEmpty && options.projectId.isNotEmpty && options.apiKey.isNotEmpty) {
      await Firebase.initializeApp(options: options);
      const emulatorHost = String.fromEnvironment('CIEQ_AUTH_EMULATOR_HOST');
      if (emulatorHost.isNotEmpty) {
        FirebaseAuth.instance.useAuthEmulator(
          emulatorHost,
          const int.fromEnvironment(
            'CIEQ_AUTH_EMULATOR_PORT',
            defaultValue: 9099,
          ),
        );
      }
    }
  } catch (_) {
    // Anonymous dashboard viewing remains available when auth initialization fails.
    // Teacher messages remain gated on Firebase Auth and room authorization.
  }
  runApp(const CieqApp());
}

class CieqApp extends StatelessWidget {
  const CieqApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'CIEQ-AI Smart Classroom',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      scaffoldBackgroundColor: CieqPalette.background,
      colorScheme: ColorScheme.fromSeed(
        seedColor: CieqPalette.coral,
        brightness: Brightness.dark,
        surface: CieqPalette.surface,
        primary: CieqPalette.coral,
        secondary: CieqPalette.blue,
        tertiary: CieqPalette.mint,
        error: CieqPalette.coral,
      ),
      cardTheme: const CardThemeData(
        color: CieqPalette.surface,
        surfaceTintColor: Colors.transparent,
      ),
      dividerColor: CieqPalette.border,
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: CieqPalette.surfaceRaised,
        focusedBorder: OutlineInputBorder(
          borderSide: BorderSide(color: CieqPalette.coral),
          borderRadius: BorderRadius.all(Radius.circular(12)),
        ),
        border: OutlineInputBorder(
          borderSide: BorderSide(color: CieqPalette.border),
          borderRadius: BorderRadius.all(Radius.circular(12)),
        ),
      ),
    ),
    home: const _AuthGate(),
  );
}

class _AuthGate extends StatelessWidget {
  const _AuthGate();
  @override
  Widget build(BuildContext context) {
    if (_publicGuest) return const PublicDashboardScreen();
    if (_runtimeMode == 'mock') return const DashboardShell();
    if (Firebase.apps.isEmpty) return const _SetupBlocked();
    return StreamBuilder<User?>(
      stream: FirebaseAuth.instance.authStateChanges(),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting)
          return const Scaffold(
            body: Center(child: CircularProgressIndicator()),
          );
        return snapshot.data == null
            ? const LoginScreen()
            : const DashboardShell();
      },
    );
  }
}

class _SetupBlocked extends StatelessWidget {
  const _SetupBlocked();
  @override
  Widget build(BuildContext context) => const Scaffold(
    body: Center(
      child: Padding(
        padding: EdgeInsets.all(24),
        child: Text(
          'Firebase client configuration is unavailable. Configure the app build and restart.',
          textAlign: TextAlign.center,
        ),
      ),
    ),
  );
}

class DashboardShell extends StatefulWidget {
  const DashboardShell({super.key});
  @override
  State<DashboardShell> createState() => _DashboardShellState();
}

class _DashboardShellState extends State<DashboardShell>
    with WidgetsBindingObserver {
  final ApiClient _api = ApiClient();
  Timer? _timer;
  int _selected = 0;
  List<TelemetryReading> _history = [];
  TelemetryReading _current = TelemetryReading.empty();
  List<String> _rooms = [];
  Map<String, dynamic> _device = {};
  Map<String, dynamic> _settings = {};
  Map<String, dynamic> _model = {};
  List<Map<String, dynamic>> _notificationEvents = [];
  List<Map<String, dynamic>> _adminModels = [];
  bool _online = false;
  bool _busyCommand = false;
  bool _refreshing = false;
  DateTime? _historyFrom;
  DateTime? _historyTo;
  String? _notice;
  String? _pageError;
  bool get _mock => _runtimeMode == 'mock';
  bool get _demo => _mock || _current.isSimulated;
  static const _titles = [
    'Overview',
    'History',
    'Model & release',
    'Controls',
    'Teacher feedback',
    'Room settings',
    'Sync status',
    'Diagnostics',
  ];

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    if (_mock) {
      _history = List.generate(24, TelemetryReading.simulatedDemo);
      _current = _history.last;
      _online = false;
      _rooms = [_api.roomId];
    } else {
      _loadCache();
      unawaited(_refresh());
    }
    _timer = Timer.periodic(const Duration(seconds: 15), (_) {
      if (!_mock &&
          WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed &&
          (_selected == 0 ||
              _selected == 1 ||
              _selected == 3 ||
              _selected == 6 ||
              _selected == 7))
        unawaited(_refresh());
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed &&
        !_mock &&
        (_selected == 0 ||
            _selected == 1 ||
            _selected == 3 ||
            _selected == 6 ||
            _selected == 7))
      unawaited(_refresh());
  }

  Future<void> _loadCache() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString('cieq_latest:${_api.roomId}');
    final savedHistory = prefs.getString('cieq_history:${_api.roomId}');
    if (!mounted) return;
    setState(() {
      if (saved != null)
        _current = TelemetryReading.fromJson(
          jsonDecode(saved) as Map<String, dynamic>,
        );
      if (savedHistory != null) {
        final items = jsonDecode(savedHistory) as List<dynamic>;
        _history = items
            .whereType<Map<String, dynamic>>()
            .map(TelemetryReading.fromJson)
            .toList();
      }
    });
  }

  Future<void> _refresh() async {
    if (_refreshing) return;
    _refreshing = true;
    try {
      final rooms = await _api.rooms();
      if (rooms.isNotEmpty) {
        if (!rooms.contains(_api.roomId)) _api.roomId = rooms.first;
        if (mounted) setState(() => _rooms = rooms);
      }
      final latest = await _api.latest();
      final history = await _api.history(from: _historyFrom, to: _historyTo);
      if (!mounted) return;
      setState(() {
        _current = latest == null
            ? TelemetryReading.empty()
            : TelemetryReading.fromJson(latest);
        _history = history;
        _online = true;
        _pageError = null;
      });
      final prefs = await SharedPreferences.getInstance();
      if (latest != null)
        await prefs.setString(
          'cieq_latest:${_api.roomId}',
          jsonEncode(_current.toJson()),
        );
      await prefs.setString(
        'cieq_history:${_api.roomId}',
        jsonEncode(history.map((e) => e.toJson()).toList()),
      );
      try {
        final value = await _api.deviceStatus();
        if (mounted) setState(() => _device = value);
      } catch (_) {}
      try {
        final value = await _api.notifications();
        if (mounted) setState(() => _notificationEvents = value);
      } catch (_) {}
      try {
        final value = await _api.settings();
        if (mounted) setState(() => _settings = value);
      } catch (_) {}
      try {
        final value = await _api.modelInfo();
        if (mounted) setState(() => _model = value);
      } catch (_) {}
      if (_api.role == 'admin') {
        try {
          final value = await _api.adminModels();
          if (mounted) setState(() => _adminModels = value);
        } catch (_) {}
      } else if (mounted) {
        setState(() => _adminModels = []);
      }
      await _retryQueuedCommand(prefs);
    } catch (error) {
      if (mounted)
        setState(() {
          _online = false;
          _pageError = error.toString();
        });
    } finally {
      _refreshing = false;
    }
  }

  Future<void> _retryQueuedCommand(SharedPreferences prefs) async {
    final raw = prefs.getString('cieq_pending_command:${_api.roomId}');
    if (raw == null) return;
    try {
      final command = jsonDecode(raw) as Map<String, dynamic>;
      final expires = DateTime.tryParse(
        command['expires_at']?.toString() ?? '',
      );
      if (expires == null || !expires.isAfter(DateTime.now().toUtc())) {
        await prefs.remove('cieq_pending_command:${_api.roomId}');
        if (mounted)
          setState(
            () => _notice =
                'A locally queued command expired before delivery and was discarded.',
          );
        return;
      }
      await _api.sendCommand(command);
      await prefs.remove('cieq_pending_command:${_api.roomId}');
      if (mounted)
        setState(
          () => _notice =
              'Queued command delivered to the cloud API; waiting for Pi acknowledgement.',
        );
    } catch (_) {
      /* Preserve the unexpired command for the next visible refresh. */
    }
  }

  Future<Map<String, dynamic>?> _sendCommand(
    Map<String, dynamic> command,
  ) async {
    if (_mock) return {'status': 'simulation_only_not_sent'};
    setState(() {
      _busyCommand = true;
      _notice = null;
    });
    try {
      final result = await _api.sendCommand(command);
      if (mounted)
        setState(
          () => _notice =
              'Cloud command status: ${result['status'] ?? 'pending'}. Device acknowledgement is still required.',
        );
      return result;
    } catch (error) {
      final expires = DateTime.tryParse(
        command['expires_at']?.toString() ?? '',
      );
      if (expires != null && expires.isAfter(DateTime.now().toUtc())) {
        final prefs = await SharedPreferences.getInstance();
        final pendingKey = 'cieq_pending_command:${_api.roomId}';
        final prior = prefs.getString(pendingKey);
        if (prior != null) {
          final priorId =
              (jsonDecode(prior) as Map<String, dynamic>)['command_id'];
          if (priorId != command['command_id']) {
            if (mounted)
              setState(
                () => _notice =
                    'Another command is already queued locally; wait for it to expire or reconnect before sending a new one.',
              );
            return null;
          }
        }
        await prefs.setString(pendingKey, jsonEncode(command));
        if (mounted)
          setState(
            () => _notice =
                'Command is queued on this app only; it has not reached the Pi. It will expire at ${expires.toLocal()}.',
          );
        return {'status': 'queued_on_this_device'};
      }
      if (mounted) setState(() => _notice = 'Command was not sent: $error');
      return null;
    } finally {
      if (mounted) setState(() => _busyCommand = false);
    }
  }

  Future<Map<String, dynamic>> _sendFeedback(Map<String, dynamic> body) async {
    if (_mock)
      throw StateError('Mock mode never writes feedback to the server.');
    return _api.sendFeedback(body);
  }

  Future<Map<String, dynamic>> _saveSettings(
    int version,
    Map<String, dynamic> values,
  ) async {
    if (_mock)
      throw StateError('Mock mode never writes room settings to the server.');
    final result = await _api.saveSettings(
      expectedVersion: version,
      settings: values,
    );
    if (mounted) setState(() => _settings = result);
    return result;
  }

  Future<void> _requestSync() async {
    final result = await _sendCommand({
      'command_id': _uuid(),
      'type': 'sync_now',
      'expires_at': DateTime.now()
          .toUtc()
          .add(const Duration(minutes: 2))
          .toIso8601String(),
    });
    if (mounted && result != null)
      setState(
        () => _notice =
            'Sync request status: ${result['status']}. Telemetry still requires per-event acknowledgement.',
      );
  }

  Future<void> _approveModel(String version) async {
    if (_mock || _api.role != 'admin' || !_online) return;
    final confirmed =
        await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('Approve model release metadata?'),
            content: Text(
              'Approve $version after reviewing the manifest and parity evidence? This does not download or activate it on the Pi.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('Cancel'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('Approve metadata'),
              ),
            ],
          ),
        ) ??
        false;
    if (!confirmed) return;
    setState(() {
      _busyCommand = true;
      _notice = null;
    });
    try {
      final result = await _api.approveModel(version);
      if (mounted)
        setState(
          () => _notice =
              'Model ${result['model_version']} status: ${result['status']}. Pi activation remains separately gated.',
        );
      await _refresh();
    } catch (error) {
      if (mounted) setState(() => _notice = 'Model approval failed: $error');
    } finally {
      if (mounted) setState(() => _busyCommand = false);
    }
  }

  Widget _page() {
    switch (_selected) {
      case 1:
        return HistoryScreen(
          readings: _history,
          isDemo: _demo,
          onDateRange: (from, to) {
            setState(() {
              _historyFrom = from;
              _historyTo = to;
            });
            if (!_mock) unawaited(_refresh());
          },
        );
      case 2:
        return DataStatusScreen(
          title: 'Model & release',
          subtitle:
              'Approved release metadata and parity evidence. These values do not describe classroom score or model accuracy.',
          data: _model,
          children: [
            if (_api.role == 'admin') ...[
              const SizedBox(height: 12),
              for (final release in _adminModels.where(
                (item) => item['status'] == 'staged',
              ))
                ModelApprovalCard(
                  version: release['model_version']?.toString() ?? 'unknown',
                  manifest: release['manifest'] is Map
                      ? Map<String, dynamic>.from(release['manifest'] as Map)
                      : const {},
                  parity: release['parity'] is Map
                      ? Map<String, dynamic>.from(release['parity'] as Map)
                      : const {},
                  enabled: _online && !_mock && !_busyCommand,
                  onApprove: () =>
                      _approveModel(release['model_version']?.toString() ?? ''),
                ),
            ],
            const SizedBox(height: 12),
            const _InfoPanel(
              text:
                  'No approved model is shown until an admin registers and approves a manifest with checksum and evaluation parity. Approval alone never activates it on the Pi.',
            ),
          ],
        );
      case 3:
        return ControlScreen(
          online: _online,
          mode: _device['mode']?.toString() ?? 'shadow',
          isAdmin: _api.role == 'admin',
          busy: _busyCommand,
          notice: _notice,
          onSend: _sendCommand,
        );
      case 4:
        return FeedbackScreen(
          current: _current,
          online: _online,
          onSubmit: _sendFeedback,
        );
      case 5:
        return SettingsScreen(
          online: _online,
          value: {
            'version': _settings['version'] ?? 0,
            if (_settings['settings'] is Map)
              ...(_settings['settings'] as Map).cast<String, dynamic>(),
          },
          onSave: _saveSettings,
        );
      case 6:
        return DataStatusScreen(
          title: 'Sync status',
          subtitle:
              'Cloud status comes from the last device heartbeat. Offline records remain in the Pi outbox until the API acknowledges them.',
          data: _device,
          refresh: _mock ? null : _refresh,
          children: [
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: _online && !_mock && !_busyCommand
                  ? _requestSync
                  : null,
              icon: const Icon(Icons.sync),
              label: const Text('Request device sync'),
            ),
            if (_notice != null)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Text(
                  _notice!,
                  style: const TextStyle(color: Colors.white70, fontSize: 11),
                ),
              ),
          ],
        );
      case 7:
        return DataStatusScreen(
          title: 'Diagnostics',
          subtitle:
              'Sensor values preserve missing and stale status. Physical tests require the Raspberry Pi and supervised commissioning.',
          data: {
            'room_id': _api.roomId,
            'source': _current.source,
            'event_id': _current.eventId,
            'model_version': _current.modelVersion,
            'quality': _current.quality,
            'device_health': _device['health'],
          },
          refresh: _mock ? null : _refresh,
        );
      default:
        return DashboardScreen(
          current: _current,
          readings: _history,
          online: _online,
          isDemo: _demo,
          settings: _settings['settings'] is Map
              ? (_settings['settings'] as Map).cast<String, dynamic>()
              : const {},
          deviceStatus: _device,
          notificationEvents: _notificationEvents,
          onMobileNoiseSample: _mock ? null : _api.sendMobileNoise,
        );
    }
  }

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 1050;
    return Scaffold(
      body: SafeArea(
        child: Row(
          children: [
            if (wide)
              _NavigationRail(
                selected: _selected,
                onSelect: (i) => setState(() => _selected = i),
              ),
            Expanded(
              child: Column(
                children: [
                  _TopBar(
                    title: _titles[_selected],
                    roomId: _api.roomId,
                    rooms: _rooms,
                    onRoomChanged: (id) {
                      setState(() {
                        _api.roomId = id;
                        _history = [];
                        _current = TelemetryReading.empty();
                      });
                      unawaited(_loadCache());
                      if (!_mock) unawaited(_refresh());
                    },
                    online: _online,
                    isDemo: _demo,
                    onRefresh: _mock ? null : _refresh,
                    onSignOut: _mock
                        ? null
                        : () => FirebaseAuth.instance.signOut(),
                  ),
                  if (_pageError != null && !_online)
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 18),
                      child: Align(
                        alignment: Alignment.centerLeft,
                        child: Text(
                          'API unavailable: $_pageError',
                          style: const TextStyle(
                            color: CieqPalette.amber,
                            fontSize: 10,
                          ),
                        ),
                      ),
                    ),
                  Expanded(child: _page()),
                ],
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: wide
          ? null
          : NavigationBar(
              selectedIndex: _selected < 4 ? _selected : 4,
              onDestinationSelected: (i) {
                if (i < 4) {
                  setState(() => _selected = i);
                  return;
                }
                showModalBottomSheet<void>(
                  context: context,
                  builder: (context) => SafeArea(
                    child: Wrap(
                      children: [
                        for (final entry in const [
                          (4, 'Teacher feedback', Icons.rate_review_outlined),
                          (5, 'Room settings', Icons.settings_outlined),
                          (6, 'Sync status', Icons.sync),
                          (7, 'Diagnostics', Icons.health_and_safety_outlined),
                        ])
                          ListTile(
                            leading: Icon(entry.$3),
                            title: Text(entry.$2),
                            onTap: () {
                              Navigator.pop(context);
                              setState(() => _selected = entry.$1);
                            },
                          ),
                      ],
                    ),
                  ),
                );
              },
              destinations: const [
                NavigationDestination(
                  icon: Icon(Icons.dashboard_outlined),
                  label: 'Overview',
                ),
                NavigationDestination(
                  icon: Icon(Icons.history),
                  label: 'History',
                ),
                NavigationDestination(
                  icon: Icon(Icons.model_training_outlined),
                  label: 'Model',
                ),
                NavigationDestination(icon: Icon(Icons.tune), label: 'Control'),
                NavigationDestination(
                  icon: Icon(Icons.more_horiz),
                  label: 'More',
                ),
              ],
            ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({
    required this.title,
    required this.roomId,
    required this.rooms,
    required this.onRoomChanged,
    required this.online,
    required this.isDemo,
    required this.onRefresh,
    required this.onSignOut,
  });
  final String title, roomId;
  final List<String> rooms;
  final ValueChanged<String> onRoomChanged;
  final bool online, isDemo;
  final VoidCallback? onRefresh, onSignOut;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(18, 13, 18, 10),
    child: Row(
      children: [
        const Icon(Icons.sensors, color: coral),
        const SizedBox(width: 8),
        const Text('CIEQ-AI', style: TextStyle(fontWeight: FontWeight.w800)),
        const SizedBox(width: 16),
        Expanded(
          child: Text(
            title,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(color: Colors.white70, fontSize: 12),
          ),
        ),
        if (rooms.isNotEmpty)
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 180),
            child: DropdownButton<String>(
              value: rooms.contains(roomId) ? roomId : rooms.first,
              isDense: true,
              underline: const SizedBox(),
              items: rooms
                  .map(
                    (id) => DropdownMenuItem(
                      value: id,
                      child: Text(id, overflow: TextOverflow.ellipsis),
                    ),
                  )
                  .toList(),
              onChanged: (value) {
                if (value != null) onRoomChanged(value);
              },
            ),
          ),
        const SizedBox(width: 6),
        _StatusChip(
          label: isDemo
              ? 'SIMULATED'
              : online
              ? 'CONNECTED'
              : 'OFFLINE',
          color: isDemo
              ? amber
              : online
              ? mint
              : amber,
        ),
        IconButton(
          tooltip: 'Refresh',
          onPressed: onRefresh,
          icon: const Icon(Icons.refresh, size: 18),
        ),
        if (onSignOut != null)
          IconButton(
            tooltip: 'Sign out',
            onPressed: onSignOut,
            icon: const Icon(Icons.logout, size: 18),
          ),
      ],
    ),
  );
}

class _NavigationRail extends StatelessWidget {
  const _NavigationRail({required this.selected, required this.onSelect});
  final int selected;
  final ValueChanged<int> onSelect;
  static const items = [
    (Icons.dashboard_outlined, 'Overview'),
    (Icons.history, 'History'),
    (Icons.model_training_outlined, 'Model & release'),
    (Icons.tune, 'Controls'),
    (Icons.rate_review_outlined, 'Teacher feedback'),
    (Icons.settings_outlined, 'Room settings'),
    (Icons.sync, 'Sync status'),
    (Icons.health_and_safety_outlined, 'Diagnostics'),
  ];
  @override
  Widget build(BuildContext context) => Container(
    width: 220,
    color: CieqPalette.navigation,
    child: ListView(
      padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 10),
      children: [
        const Padding(
          padding: EdgeInsets.fromLTRB(12, 4, 12, 12),
          child: Text(
            'CLASSROOM',
            style: TextStyle(
              color: Colors.white38,
              fontSize: 10,
              letterSpacing: 1.5,
            ),
          ),
        ),
        for (var i = 0; i < items.length; i++)
          ListTile(
            dense: true,
            selected: selected == i,
            selectedColor: coral,
            leading: Icon(items[i].$1, size: 18),
            title: Text(items[i].$2, style: const TextStyle(fontSize: 11)),
            onTap: () => onSelect(i),
          ),
        const SizedBox(height: 20),
        const Padding(
          padding: EdgeInsets.all(12),
          child: Text(
            'Live values require an authenticated room and a device heartbeat.',
            style: TextStyle(color: Colors.white38, fontSize: 10, height: 1.4),
          ),
        ),
      ],
    ),
  );
}

class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.label, required this.color});
  final String label;
  final Color color;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
    decoration: BoxDecoration(
      color: color.withValues(alpha: .1),
      borderRadius: BorderRadius.circular(20),
    ),
    child: Text(
      label,
      style: TextStyle(color: color, fontSize: 8, fontWeight: FontWeight.w800),
    ),
  );
}

class _InfoPanel extends StatelessWidget {
  const _InfoPanel({required this.text});
  final String text;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(14),
    ),
    child: Text(
      text,
      style: const TextStyle(color: Colors.white60, fontSize: 11, height: 1.5),
    ),
  );
}

String _uuid() {
  final random = Random.secure();
  final bytes = List<int>.generate(16, (_) => random.nextInt(256));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  final hex = bytes
      .map((v) => (v & 255).toRadixString(16).padLeft(2, '0'))
      .join();
  return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20)}';
}
