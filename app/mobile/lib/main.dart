import 'dart:async';
import 'dart:convert';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'firebase_options.dart';
import 'models/telemetry.dart';
import 'screens/analytics_screen.dart';
import 'screens/control_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/history_screen.dart';
import 'services/api_client.dart';
import 'widgets/cieq_charts.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  try {
    final options = DefaultFirebaseOptions.currentPlatform;
    if (options.projectId.isNotEmpty && options.apiKey.isNotEmpty) {
      await Firebase.initializeApp(options: options);
      try {
        if (FirebaseAuth.instance.currentUser == null) {
          await FirebaseAuth.instance.signInAnonymously();
        }
      } catch (_) {
        // The read-only dashboard remains available when anonymous auth is disabled.
      }
    }
  } catch (_) {
    // Firebase configuration is supplied at deployment time.
  }
  runApp(const CieqApp());
}

class CieqApp extends StatelessWidget {
  const CieqApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'CIEQ-AI Classroom',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          useMaterial3: true,
          brightness: Brightness.dark,
          scaffoldBackgroundColor: const Color(0xFF10151C),
          colorScheme: ColorScheme.fromSeed(seedColor: coral, brightness: Brightness.dark,
              surface: const Color(0xFF191F28), primary: coral),
          textTheme: const TextTheme(
            headlineMedium: TextStyle(fontSize: 26, fontWeight: FontWeight.w700, letterSpacing: -.5),
            headlineSmall: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
            titleMedium: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
            bodyMedium: TextStyle(fontSize: 13, height: 1.45),
            bodySmall: TextStyle(fontSize: 11, height: 1.4),
          ),
        ),
        home: const DashboardShell(),
      );
}

class DashboardShell extends StatefulWidget {
  const DashboardShell({super.key});
  @override
  State<DashboardShell> createState() => _DashboardShellState();
}

class _DashboardShellState extends State<DashboardShell> {
  final ApiClient _api = ApiClient();
  Timer? _timer;
  int _selected = 0;
  List<TelemetryReading> _history = [];
  TelemetryReading? _current;
  Map<String, dynamic> _analytics = {};
  String _quality = '—';
  bool _online = false;
  bool _demo = true;
  bool _busyControl = false;
  String? _controlNotice;

  static const _titles = ['Classroom overview', 'Reading history', 'Model analytics', 'Device controls'];

  @override
  void initState() {
    super.initState();
    _loadCache();
    _loadLocalMetrics();
    _refresh();
    _timer = Timer.periodic(const Duration(seconds: 5), (_) => _refresh());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _loadCache() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString('cieq_latest');
    final savedHistory = prefs.getString('cieq_history');
    if (!mounted) return;
    setState(() {
      if (saved != null) {
        _current = TelemetryReading.fromJson(jsonDecode(saved) as Map<String, dynamic>);
        _demo = prefs.getBool('cieq_is_demo') ?? true;
      }
      if (savedHistory != null) {
        final items = jsonDecode(savedHistory) as List<dynamic>;
        _history = items.whereType<Map<String, dynamic>>().map(TelemetryReading.fromJson).toList();
      }
      if (_current == null) {
        _history = List.generate(24, TelemetryReading.demo);
        _current = _history.last;
      }
      if (_current?.qualityLabel != null) _quality = _current!.qualityLabel!;
    });
  }

  Future<void> _loadLocalMetrics() async {
    try {
      final raw = await rootBundle.loadString('assets/model_metrics.json');
      if (!mounted) return;
      setState(() => _analytics = jsonDecode(raw) as Map<String, dynamic>);
    } catch (_) {}
  }

  Future<void> _refresh() async {
    try {
      final latest = await _api.latest();
      final history = await _api.history();
      if (!mounted) return;
      if (latest == null || history.isEmpty) {
        setState(() => _online = false);
        return;
      }
      final current = TelemetryReading.fromJson(latest);
      Map<String, dynamic>? analytics;
      try {
        analytics = await _api.analytics();
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _current = current;
        _history = history;
        _online = true;
        _demo = false;
        if (analytics != null) _analytics = analytics;
      });
      String? prediction;
      if (current.qualityLabel != null) {
        prediction = current.qualityLabel;
      } else {
        try { prediction = await _api.predict(current); } catch (_) {}
      }
      if (mounted && prediction != null) setState(() => _quality = prediction!);
      if (mounted && current.qualityLabel != null) setState(() => _quality = current.qualityLabel!);
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('cieq_latest', jsonEncode(current.toJson()));
      await prefs.setString('cieq_history', jsonEncode(history.map((e) => e.toJson()).toList()));
      await prefs.setBool('cieq_is_demo', false);
      final pendingControl = prefs.getString('cieq_pending_control');
      if (pendingControl != null) {
        try {
          await _api.sendControl(jsonDecode(pendingControl) as Map<String, dynamic>);
          await prefs.remove('cieq_pending_control');
          if (mounted) setState(() => _controlNotice = 'Saved control settings were sent to the Raspberry Pi.');
        } catch (_) {
          // Keep the queued command until Firebase auth and the API are available.
        }
      }
    } catch (_) {
      if (mounted) setState(() => _online = false);
    }
  }

  Future<void> _sendControl(Map<String, dynamic> command) async {
    setState(() { _busyControl = true; _controlNotice = null; });
    try {
      await _api.sendControl(command);
      if (mounted) setState(() => _controlNotice = 'Command queued for the Raspberry Pi.');
    } catch (error) {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('cieq_pending_control', jsonEncode(command));
      if (mounted) setState(() => _controlNotice = 'Saved on this device. It will retry when the cloud connection and sign-in are available.');
    } finally {
      if (mounted) setState(() => _busyControl = false);
    }
  }

  Widget _page() {
    final readings = _history.isEmpty ? List.generate(24, TelemetryReading.demo) : _history;
    final current = _current ?? TelemetryReading.demo(23);
    switch (_selected) {
      case 1:
        return HistoryScreen(readings: readings, isDemo: _demo);
      case 2:
        return AnalyticsScreen(analytics: _analytics, isDemo: _demo);
      case 3:
        return ControlScreen(online: _online, busy: _busyControl, notice: _controlNotice, onSend: _sendControl);
      default:
        return DashboardScreen(readings: readings, current: current, online: _online, isDemo: _demo,
            quality: _quality.isEmpty ? '—' : _quality);
    }
  }

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 1000;
    return Scaffold(
      body: SafeArea(
        child: Row(children: [
          if (wide) _NavigationRail(selected: _selected, onSelect: (i) => setState(() => _selected = i)),
          Expanded(child: Column(children: [
            _TopBar(title: _titles[_selected], online: _online, isDemo: _demo),
            Expanded(child: AnimatedSwitcher(duration: const Duration(milliseconds: 220), child: KeyedSubtree(key: ValueKey(_selected), child: _page()))),
          ])),
        ]),
      ),
      bottomNavigationBar: wide ? null : NavigationBar(
        selectedIndex: _selected,
        onDestinationSelected: (i) => setState(() => _selected = i),
        backgroundColor: const Color(0xFF151A21),
        indicatorColor: coral.withValues(alpha: .15),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Live'),
          NavigationDestination(icon: Icon(Icons.history), label: 'History'),
          NavigationDestination(icon: Icon(Icons.insights_outlined), label: 'Analytics'),
          NavigationDestination(icon: Icon(Icons.tune), label: 'Controls'),
        ],
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({required this.title, required this.online, required this.isDemo});
  final String title;
  final bool online, isDemo;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 12),
        child: Row(children: [
          Container(width: 36, height: 36, decoration: BoxDecoration(color: coral.withValues(alpha: .15), borderRadius: BorderRadius.circular(12)),
              child: const Icon(Icons.sensors, color: coral, size: 21)),
          const SizedBox(width: 10),
          const Text('CIEQ-AI', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, letterSpacing: .4)),
          const SizedBox(width: 20),
          Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: Colors.white70), overflow: TextOverflow.ellipsis)),
          _StatusChip(label: online ? 'PI CONNECTED' : (isDemo ? 'DEMO DATA' : 'CACHED'), color: online ? mint : amber),
          const SizedBox(width: 12),
          const CircleAvatar(radius: 17, backgroundColor: Color(0xFF272E38), child: Icon(Icons.school_outlined, size: 17, color: Colors.white70)),
        ]),
      );
}

class _NavigationRail extends StatelessWidget {
  const _NavigationRail({required this.selected, required this.onSelect});
  final int selected;
  final ValueChanged<int> onSelect;
  @override
  Widget build(BuildContext context) => Container(
        width: 224,
        decoration: const BoxDecoration(color: Color(0xFF151A21), border: Border(right: BorderSide(color: Color(0xFF272D36)))),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const SizedBox(height: 24),
          const Padding(padding: EdgeInsets.symmetric(horizontal: 24), child: Text('CLASSROOM', style: TextStyle(color: Colors.white38, fontSize: 10, letterSpacing: 1.6, fontWeight: FontWeight.w700))),
          const SizedBox(height: 14),
          _navItem(0, Icons.dashboard_outlined, 'Overview'),
          _navItem(1, Icons.history, 'Reading history'),
          _navItem(2, Icons.insights_outlined, 'Model analytics'),
          _navItem(3, Icons.tune, 'Device controls'),
          const Spacer(),
          Padding(padding: const EdgeInsets.all(18), child: Container(padding: const EdgeInsets.all(14), decoration: BoxDecoration(color: const Color(0xFF1D242D), borderRadius: BorderRadius.circular(16)), child: const Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Icon(Icons.wifi_tethering, color: coral, size: 19), SizedBox(height: 8), Text('Offline-ready', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 12)), SizedBox(height: 4), Text('Latest readings stay available on this device.', style: TextStyle(color: Colors.white54, fontSize: 10, height: 1.5)),
          ]))),
        ]),
      );
  Widget _navItem(int index, IconData icon, String label) {
    final active = selected == index;
    return Padding(padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3), child: InkWell(onTap: () => onSelect(index), borderRadius: BorderRadius.circular(12), child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 12),
      decoration: BoxDecoration(color: active ? coral.withValues(alpha: .12) : Colors.transparent, borderRadius: BorderRadius.circular(12)),
      child: Row(children: [Icon(icon, size: 18, color: active ? coral : Colors.white54), const SizedBox(width: 12), Text(label, style: TextStyle(color: active ? Colors.white : Colors.white60, fontSize: 12, fontWeight: active ? FontWeight.w700 : FontWeight.w500))]),
    )));
  }
}

class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.label, required this.color});
  final String label;
  final Color color;
  @override
  Widget build(BuildContext context) => Container(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7), decoration: BoxDecoration(color: color.withValues(alpha: .1), borderRadius: BorderRadius.circular(30), border: Border.all(color: color.withValues(alpha: .28))), child: Row(mainAxisSize: MainAxisSize.min, children: [
    Container(width: 6, height: 6, decoration: BoxDecoration(color: color, shape: BoxShape.circle)), const SizedBox(width: 7), Text(label, style: TextStyle(color: color, fontSize: 9, fontWeight: FontWeight.w800, letterSpacing: .5)),
  ]));
}

