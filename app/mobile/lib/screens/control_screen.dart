import 'dart:math';
import 'package:flutter/material.dart';
import '../theme/cieq_palette.dart';

class ControlScreen extends StatefulWidget {
  const ControlScreen({
    super.key,
    required this.online,
    required this.mode,
    required this.isAdmin,
    this.publicGuest = false,
    required this.busy,
    required this.notice,
    required this.onSend,
  });
  final bool online, busy;
  final bool isAdmin;
  final bool publicGuest;
  final String mode;
  final String? notice;
  final Future<Map<String, dynamic>?> Function(Map<String, dynamic>) onSend;
  @override
  State<ControlScreen> createState() => _ControlScreenState();
}

class _ControlScreenState extends State<ControlScreen> {
  List<int> action = [
    0,
    0,
    0,
    0,
  ]; // Frozen order: fan, light, window1, window2.
  String? commandState;

  Future<void> _setMode(String value) async {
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
    if (!widget.publicGuest && widget.mode != 'manual') {
      setState(() => commandState = 'Switch to manual mode first.');
      return;
    }
    final confirmed = await _confirm(
      widget.publicGuest
          ? 'Save this as a public output proposal? It will not be delivered to the Pi or applied to hardware.'
          : 'Request these four binary outputs? The Raspberry Pi safety supervisor may reject the request.',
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
        'Commands are proposals until the edge device returns an applied or rejected acknowledgement. Expired or offline commands are never shown as executed.',
        style: TextStyle(color: Colors.white54, fontSize: 11, height: 1.5),
      ),
      const SizedBox(height: 16),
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
              children: [
                'shadow',
                if (!widget.publicGuest) 'manual',
                'safe',
                if (widget.isAdmin) 'auto',
              ].map(
                    (value) => ChoiceChip(
                      label: Text(value.toUpperCase()),
                      selected: widget.mode == value,
                      onSelected: widget.busy ? null : (_) => _setMode(value),
                    ),
                  )
                  .toList(),
            ),
            const SizedBox(height: 8),
            Text(
              'Reported device mode: ${widget.mode} · cloud ${widget.online ? 'reachable' : 'offline'}. Auto requests are admin-only and still require Pi validation.',
              style: const TextStyle(color: Colors.white54, fontSize: 10),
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
                    'Fan relay',
                    'Light relay',
                    'Window motor 1',
                    'Window motor 2',
                  ][i],
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                subtitle: Text(
                  i > 1
                      ? 'Open = 1 · Close = 0 · Pi limit-switch interlock required'
                      : 'On = 1 · Off = 0',
                  style: const TextStyle(color: Colors.white38, fontSize: 10),
                ),
                value: action[i] == 1,
                onChanged: !widget.publicGuest && widget.mode != 'manual' || widget.busy
                    ? null
                    : (value) => setState(() => action[i] = value ? 1 : 0),
              ),
            const SizedBox(height: 8),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: widget.busy ? null : _submit,
                icon: widget.busy
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.send_outlined),
                label: Text(widget.busy ? 'Sending…' : widget.publicGuest ? 'Save proposal' : 'Request outputs'),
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
      if (widget.publicGuest) ...[
        const SizedBox(height: 12),
        const _Panel(
          child: Text(
            'Room-001 guest output requests are stored as proposal-only records and are never delivered to the Pi. Signed-in teacher commands remain subject to supervised hardware commissioning.',
            style: TextStyle(color: Colors.white60, fontSize: 11, height: 1.5),
          ),
        ),
      ],
      const SizedBox(height: 12),
      const _Panel(
        child: Text(
          'The API and app do not drive GPIO. The Pi must validate command identity, expiry, mode, fresh sensors, switch state, output wiring, and its local emergency disable before applying any action.',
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
