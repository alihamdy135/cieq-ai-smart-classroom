/// Frozen API v1 shared values. Action arrays must remain [fan, light, window1, window2].
enum CieqActionIndex { fan, light, window1, window2 }

enum CieqEventSource { physical, simulated, replay }

enum CieqControllerMode { shadow, manual, auto, safe }

class CieqAction {
  const CieqAction(this.fan, this.light, this.window1, this.window2);
  final int fan, light, window1, window2;
  List<int> toJson() => [fan, light, window1, window2];
  factory CieqAction.fromJson(Object? value) {
    if (value is! List ||
        value.length != 4 ||
        value.any((x) => x != 0 && x != 1)) {
      throw const FormatException(
        'Action must contain four binary values in [fan, light, window1, window2] order.',
      );
    }
    return CieqAction(
      value[0] as int,
      value[1] as int,
      value[2] as int,
      value[3] as int,
    );
  }
}

class CieqCommandEnvelope {
  const CieqCommandEnvelope({
    required this.commandId,
    required this.type,
    required this.expiresAt,
    this.action,
    this.mode,
  });
  final String commandId, type;
  final DateTime expiresAt;
  final CieqAction? action;
  final CieqControllerMode? mode;
  Map<String, dynamic> toJson() => {
    'command_id': commandId,
    'type': type,
    'expires_at': expiresAt.toUtc().toIso8601String(),
    if (action != null) 'action': action!.toJson(),
    if (mode != null) 'mode': mode!.name,
  };
}

class CieqEventEnvelope {
  const CieqEventEnvelope({
    required this.schemaVersion,
    required this.deviceId,
    required this.roomId,
    required this.eventId,
    required this.eventType,
    required this.observedAt,
    required this.clockSynced,
    required this.source,
    required this.sessionId,
    required this.payload,
  });
  final String schemaVersion, deviceId, roomId, eventId, eventType, sessionId;
  final DateTime observedAt;
  final bool clockSynced;
  final CieqEventSource source;
  final Map<String, dynamic> payload;
  Map<String, dynamic> toJson() => {
    'schema_version': schemaVersion,
    'device_id': deviceId,
    'room_id': roomId,
    'event_id': eventId,
    'event_type': eventType,
    'observed_at': observedAt.toUtc().toIso8601String(),
    'clock_synced': clockSynced,
    'source': source.name,
    'session_id': sessionId,
    'payload': payload,
  };
}
