import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../theme/cieq_palette.dart';

/// Teacher communication only. This screen never creates hardware commands.
class TeacherMessagesScreen extends StatefulWidget {
  const TeacherMessagesScreen({
    super.key,
    required this.roomId,
    required this.online,
  });
  final String roomId;
  final bool online;

  @override
  State<TeacherMessagesScreen> createState() => _TeacherMessagesScreenState();
}

class _TeacherMessagesScreenState extends State<TeacherMessagesScreen> {
  final _api = ApiClient();
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _message = TextEditingController();
  List<Map<String, dynamic>> _items = const [];
  String _kind = 'message';
  String? _notice;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _api.roomId = widget.roomId;
    if (Firebase.apps.isNotEmpty && FirebaseAuth.instance.currentUser != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _load();
      });
    }
  }

  @override
  void didUpdateWidget(covariant TeacherMessagesScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    _api.roomId = widget.roomId;
    if (oldWidget.roomId != widget.roomId &&
        FirebaseAuth.instance.currentUser != null) {
      _load();
    }
  }

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    _message.dispose();
    super.dispose();
  }

  Future<void> _signIn() async {
    setState(() {
      _busy = true;
      _notice = null;
    });
    try {
      await FirebaseAuth.instance.signInWithEmailAndPassword(
        email: _email.text.trim(),
        password: _password.text,
      );
      await _load();
    } catch (error) {
      if (mounted) setState(() => _notice = 'Sign-in failed: $error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _load() async {
    if (!widget.online) {
      if (mounted)
        setState(
          () => _notice = 'Messages are unavailable while the API is offline.',
        );
      return;
    }
    setState(() {
      _busy = true;
      _notice = null;
    });
    try {
      final items = await _api.teacherMessages();
      if (mounted) setState(() => _items = items);
    } catch (error) {
      if (mounted)
        setState(() => _notice = 'Messages could not be loaded: $error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submit() async {
    final text = _message.text.trim();
    if (text.isEmpty || !widget.online) return;
    setState(() {
      _busy = true;
      _notice = null;
    });
    try {
      await _api.submitTeacherMessage(text: text, kind: _kind);
      _message.clear();
      if (mounted)
        setState(
          () => _notice = 'Your message has been submitted successfully.',
        );
      await _load();
    } catch (error) {
      if (mounted)
        setState(() => _notice = 'Message was not submitted: $error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (Firebase.apps.isEmpty) {
      return const _MessageFrame(
        child: Text(
          'Teacher messaging needs the Firebase client configuration. Classroom viewing remains available.',
        ),
      );
    }
    return StreamBuilder<User?>(
      stream: FirebaseAuth.instance.authStateChanges(),
      builder: (context, snapshot) {
        final user = snapshot.data;
        if (user == null) return _signInForm();
        return _messageView(user);
      },
    );
  }

  Widget _signInForm() => _MessageFrame(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'Teacher Messages',
          style: Theme.of(context).textTheme.headlineMedium,
        ),
        const SizedBox(height: 8),
        const Text(
          'Sign in with your assigned teacher account to view or submit messages. Viewing the classroom does not require sign-in.',
        ),
        const SizedBox(height: 14),
        TextField(
          controller: _email,
          keyboardType: TextInputType.emailAddress,
          decoration: const InputDecoration(labelText: 'Email'),
        ),
        const SizedBox(height: 10),
        TextField(
          controller: _password,
          obscureText: true,
          decoration: const InputDecoration(labelText: 'Password'),
        ),
        const SizedBox(height: 12),
        FilledButton(
          onPressed: _busy ? null : _signIn,
          child: Text(_busy ? 'Signing in…' : 'Sign in'),
        ),
        if (_notice != null)
          Padding(
            padding: const EdgeInsets.only(top: 10),
            child: Text(
              _notice!,
              style: const TextStyle(color: CieqPalette.amber),
            ),
          ),
      ],
    ),
  );

  Widget _messageView(User user) => ListView(
    padding: const EdgeInsets.all(16),
    children: [
      Row(
        children: [
          Expanded(
            child: Text(
              'Teacher Messages',
              style: Theme.of(context).textTheme.headlineMedium,
            ),
          ),
          IconButton(
            tooltip: 'Refresh messages',
            onPressed: _busy ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
          IconButton(
            tooltip: 'Sign out',
            onPressed: () => FirebaseAuth.instance.signOut(),
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      Text(
        'Signed in as ${user.email ?? 'teacher'} · messages do not control hardware.',
        style: const TextStyle(color: Colors.white60, fontSize: 11),
      ),
      const SizedBox(height: 14),
      if (!widget.online)
        const Text(
          'Offline: sending is disabled. Messages are not queued or reported as delivered.',
        ),
      DropdownButtonFormField<String>(
        initialValue: _kind,
        decoration: const InputDecoration(labelText: 'Message type'),
        items: const [
          DropdownMenuItem(value: 'message', child: Text('Classroom message')),
          DropdownMenuItem(value: 'feedback', child: Text('Feedback')),
          DropdownMenuItem(
            value: 'status_update',
            child: Text('Status update'),
          ),
        ],
        onChanged: (value) => setState(() => _kind = value ?? 'message'),
      ),
      const SizedBox(height: 10),
      TextField(
        controller: _message,
        minLines: 3,
        maxLines: 6,
        maxLength: 2000,
        decoration: const InputDecoration(
          labelText: 'Write a message',
          hintText: 'The classroom is currently too warm.',
        ),
      ),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton.icon(
          onPressed: _busy || !widget.online ? null : _submit,
          icon: const Icon(Icons.send),
          label: const Text('Submit message'),
        ),
      ),
      if (_notice != null)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 8),
          child: Text(
            _notice!,
            style: const TextStyle(color: CieqPalette.mint),
          ),
        ),
      const SizedBox(height: 12),
      Text('Recent messages', style: Theme.of(context).textTheme.titleMedium),
      if (_items.isEmpty && !_busy)
        const Padding(
          padding: EdgeInsets.only(top: 16),
          child: Text(
            'No messages have been submitted yet.',
            style: TextStyle(color: Colors.white60),
          ),
        ),
      for (final item in _items) _MessageCard(item: item),
    ],
  );
}

class _MessageFrame extends StatelessWidget {
  const _MessageFrame({required this.child});
  final Widget child;
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(18),
    children: [
      Container(
        padding: const EdgeInsets.all(18),
        decoration: BoxDecoration(
          color: CieqPalette.surface,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: CieqPalette.border),
        ),
        child: child,
      ),
    ],
  );
}

class _MessageCard extends StatelessWidget {
  const _MessageCard({required this.item});
  final Map<String, dynamic> item;
  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(top: 8),
    padding: const EdgeInsets.all(12),
    decoration: BoxDecoration(
      color: CieqPalette.surface,
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: CieqPalette.border),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '${item['kind'] ?? 'message'} · ${item['submitted_at'] ?? ''}',
          style: const TextStyle(color: Colors.white54, fontSize: 10),
        ),
        const SizedBox(height: 6),
        Text(item['text']?.toString() ?? ''),
      ],
    ),
  );
}
