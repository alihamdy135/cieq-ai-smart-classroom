import 'dart:math';
import 'package:flutter/material.dart';
import '../theme/cieq_palette.dart';

class ControlScreen extends StatefulWidget {
  const ControlScreen({
    super.key,
    required this.online,
    required this.mode,
    required this.isAdmin,
    required this.busy,
    required this.notice,
    required this.onSend,
  });
  final bool online, busy;
  final bool isAdmin;
  final String mode;
  final String? notice;
  final Future<Map<String, dynamic>?> Function(Map<String, dynamic>) onSend;
  @override
  State<ControlScreen> createState() => _ControlScreenState();
}

class _ControlScreenState extends State<ControlScreen> {
  // Keep the model/API order frozen: [fan, light, window1, window2].
  List<int> action = [0, 0, 0, 0];
  String? commandState;

  Future<void> _setMode(String value) async {
    if (!widget.online) {
      setState(
        () => commandState = 'Pi is offline. Mode requests are disabled.',
      );
      return;
    }
    final confirmed = await _confirm(
      'Change controller mode to $value? This does not directly switch a physical output.',
    );
    if (!confirmed) return;
    final result = await widget.onSend({
      'command_id': _uuid(),
      'type': 'set_mode',
      'mode': value,
      'expires_at': DateTime.now()
          .toUtc()
          .add(const Duration(minutes: 2))
          .toIso8601String(),
    });
    if (result != null && mounted)
      setState(
        () => commandState = result['status'] == 'queued_on_this_device'
            ? 'Queued on this app; actual mode remains ${widget.mode} until device acknowledgement.'
            : 'Mode request ${result['status'] ?? 'pending'}; actual mode remains ${widget.mode} until device acknowledgement.',
      );
  }

  Future<void> _submit() async {
    if (!widget.online) {
      setState(
        () => commandState = 'Pi is offline. Actuator requests are disabled.',
      );
      return;
    }
    if (widget.mode != 'manual') {
      setState(() => commandState = 'Switch to manual mode first.');
      return;
    }
    final confirmed = await _confirm(
      'Request these four actuator outputs? A person must supervise at the Pi. Relay acknowledgements confirm GPIO commands only; servo positions have no feedback.',
    );
    if (!confirmed) return;
    final result = await widget.onSend({
      'command_id': _uuid(),
      'type': 'manual_action',
      'action': action,
      'expires_at': DateTime.now()
          .toUtc()
          .add(const Duration(minutes: 2))
          .toIso8601String(),
    });
    if (result != null && mounted)
      setState(
        () => commandState = result['status'] == 'queued_on_this_device'
            ? 'Queued on this app only; not delivered to the Pi.'
            : 'Command ${result['status'] ?? 'pending'}; waiting for actual device acknowledgement.',
      );
  }

  Future<bool> _confirm(String message) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Confirm classroom command'),
          content: Text(message),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Confirm'),
            ),
          ],
        ),
      ) ??
      false;

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.fromLTRB(18, 10, 18, 28),
    children: [
      Text(
        'Classroom control',
        style: Theme.of(context).textTheme.headlineMedium,
      ),
      const SizedBox(height: 6),
      const Text(
        'Outputs remain requests until the Raspberry Pi acknowledges them. Relay state is a GPIO command, not proof of fan or strip operation. Servo angles are commanded positions; physical window positions are unconfirmed.',
        style: TextStyle(color: Colors.white54, fontSize: 11, height: 1.5),
      ),
      const SizedBox(height: 16),
      if (!widget.online)
        const _Panel(
          child: Row(
            children: [
              Icon(Icons.cloud_off_outlined, color: CieqPalette.amber),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Pi offline: control requests are disabled. Reconnect the Pi to send an expiring request.',
                  style: TextStyle(color: Colors.white70, fontSize: 11),
                ),
              ),
            ],
          ),
        ),
      if (!widget.online) const SizedBox(height: 12),
      _Panel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Controller mode',
              style: TextStyle(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              children: ['shadow', 'manual', 'safe']
                  .map(
                    (value) => ChoiceChip(
                      label: Text(value.toUpperCase()),
                      selected: widget.mode == value,
                      onSelected: !widget.online || widget.busy
                          ? null
                          : (_) => _setMode(value),
                    ),
                  )
                  .toList(),
            ),
            const SizedBox(height: 8),
            Text(
              'Reported device mode: ${widget.mode} · cloud ${widget.online ? 'reachable' : 'offline'}. Manual requests require in-person supervision.',
              style: const TextStyle(color: Colors.white54, fontSize: 10),
            ),
            const SizedBox(height: 10),
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.lock_outline, color: CieqPalette.amber),
              title: Text(
                'Automatic mode locked',
                style: TextStyle(fontSize: 12),
              ),
              subtitle: Text(
                widget.isAdmin
                    ? 'Approve the model and complete physical commissioning before an automatic release can be enabled.'
                    : 'An administrator must approve the model and physical commissioning before this can be enabled.',
                style: const TextStyle(color: Colors.white38, fontSize: 10),
              ),
            ),
          ],
        ),
      ),
      const SizedBox(height: 12),
      _Panel(
        child: Column(
          children: [
            for (var i = 0; i < 4; i++)
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(
                  const [
                    'Fan relay · GPIO 27',
                    'LED strip relay · GPIO 22',
                    'Window servo 1',
                    'Window servo 2',
                  ][i],
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                subtitle: Text(
                  const [
                    'Off = 0 · On = 1 · actual load feedback is not installed',
                    'Off = 0 · On = 1 · actual load feedback is not installed',
                    'Closed request = 0 · Open request = 1 · no position feedback',
                    'Closed request = 0 · Open request = 1 · no position feedback',
                  ][i],
                  style: const TextStyle(color: Colors.white38, fontSize: 10),
                ),
                value: action[i] == 1,
                onChanged:
                    !widget.online || widget.mode != 'manual' || widget.busy
                    ? null
                    : (value) => setState(() => action[i] = value ? 1 : 0),
              ),
            const SizedBox(height: 8),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: !widget.online || widget.busy ? null : _submit,
                icon: widget.busy
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.send_outlined),
                label: Text(
                  widget.busy ? 'Sending…' : 'Request actuator states',
                ),
              ),
            ),
          ],
        ),
      ),
      if (commandState != null || widget.notice != null) ...[
        const SizedBox(height: 12),
        _Panel(
          child: Text(
            commandState ?? widget.notice!,
            style: const TextStyle(fontSize: 11, color: Colors.white70),
          ),
        ),
      ],
      const SizedBox(height: 12),
      const _Panel(
        child: Text(
          'The app sends an expiring request. The Pi validates device identity, local manual arming, relay polarity/interface, external load supplies, measured servo bounds, dwell time and its local disable. Manual mode is a supervised teacher override. Automatic mode remains locked; relay GPIO state and physical window positions are not load or position feedback.',
          style: TextStyle(color: Colors.white60, fontSize: 11, height: 1.5),
        ),
      ),
    ],
  );
}

class _Panel extends StatelessWidget {
  const _Panel({required this.child});
  final Widget child;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(15),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(16),
    ),
    child: child,
  );
}

String _uuid() {
  final random = Random.secure();
  final chars = List<int>.generate(16, (_) => random.nextInt(256));
  chars[6] = (chars[6] & 0x0f) | 0x40;
  chars[8] = (chars[8] & 0x3f) | 0x80;
  final hex = chars.map((v) => v.toRadixString(16).padLeft(2, '0')).join();
  return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20)}';
}
