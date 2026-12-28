class TelemetryReading {
  const TelemetryReading({
    required this.roomId,
    required this.eventId,
    required this.recordedAt,
    required this.source,
    required this.temperatureC,
    required this.humidityPct,
    required this.pressureHpa,
    required this.illuminanceLux,
    required this.gasIndex,
    required this.gasAdcVoltageV,
    this.gasModuleVoltageV,
    this.gasAdcRaw,
    required this.noiseLeftDbfs,
    required this.noiseRightDbfs,
    this.soundPercentage,
    required this.motionRecent,
    required this.occupancyState,
    required this.quality,
    required this.scorePct,
    required this.scoreCoveragePct,
    required this.scoreDimensionsPct,
    required this.requestedAction,
    required this.policyProposal,
    this.inferenceLatencyMs,
    this.mode = 'unknown',
    required this.actualAction,
    required this.actualWindowStates,
    required this.modelVersion,
    this.stale = false,
    this.teacherRatingPct,
    this.receivedAt,
    this.clockSynced = false,
    this.serverDeliveryLatencyMs,
    this.physicalOutputsEnabled,
    this.controllerRunning,
    this.actuatorAvailable,
    this.virtualAction,
    this.virtualWindowRuleAvailable,
    this.servoCommandedAnglesDeg,
    this.motionSemantics,
  });

  final String roomId;
  final String eventId;
  final DateTime? recordedAt;
  final String source;
  final double? temperatureC;
  final double? humidityPct;
  final double? pressureHpa;
  final double? illuminanceLux;
  final double? gasIndex;
  final double? gasAdcVoltageV;
  final double? gasModuleVoltageV;
  final int? gasAdcRaw;
  final double? noiseLeftDbfs;
  final double? noiseRightDbfs;
  final double? soundPercentage;
  final bool? motionRecent;
  final String occupancyState;
  final Map<String, String> quality;
  final double? scorePct;
  final double scoreCoveragePct;
  final Map<String, double?> scoreDimensionsPct;
  final List<int?> requestedAction;
  final List<int?> policyProposal;
  final double? inferenceLatencyMs;
  final String mode;
  final List<int?> actualAction;
  final List<String> actualWindowStates;
  final String? modelVersion;
  final bool stale;
  final double? teacherRatingPct;
  final DateTime? receivedAt;
  final bool clockSynced;
  final double? serverDeliveryLatencyMs;
  final bool? physicalOutputsEnabled;
  final bool? controllerRunning;
  final List<bool?>? actuatorAvailable;
  final List<int?>? virtualAction;
  final bool? virtualWindowRuleAvailable;
  final List<double?>? servoCommandedAnglesDeg;
  final String? motionSemantics;

  bool get isSimulated => source == 'simulated';
  bool get hasPhysicalSource => source == 'physical';
  bool? get fanOn => _commandedBit(0);
  bool? get lightOn => _commandedBit(1);
  bool? get window1CommandedOpen => _windowCommandedBit(0);
  bool? get window2CommandedOpen => _windowCommandedBit(1);

  bool? _commandedBit(int index) {
    if (physicalOutputsEnabled != true || actuatorIsAvailable(index) == false) {
      return null;
    }
    if (index < 0 || index >= actualAction.length) return null;
    final value = actualAction[index];
    return value == null ? null : value == 1;
  }

  bool? _windowCommandedBit(int windowIndex) {
    final action = _commandedBit(windowIndex + 2);
    if (action != null) return action;
    if (physicalOutputsEnabled != true ||
        actuatorIsAvailable(windowIndex + 2) == false ||
        windowIndex < 0 ||
        windowIndex >= actualWindowStates.length) {
      return null;
    }
    return switch (actualWindowStates[windowIndex].toLowerCase()) {
      'open' => true,
      'closed' => false,
      _ => null,
    };
  }

  bool? actuatorIsAvailable(int index) {
    if (actuatorAvailable == null ||
        index < 0 ||
        index >= actuatorAvailable!.length) {
      return null;
    }
    return actuatorAvailable![index];
  }

  bool isVirtualActuator(int index) {
    final values = virtualAction;
    return controllerRunning == true &&
        values != null &&
        index >= 0 &&
        index < values.length &&
        values[index] != null;
  }

  bool actuatorDisplayActive(int index) {
    if (isVirtualActuator(index)) return virtualAction![index] == 1;
    return (index < 2 ? _commandedBit(index) : _windowCommandedBit(index - 2)) == true;
  }

  String actuatorCommandLabel(int index) {
    if (isVirtualActuator(index)) {
      final active = virtualAction![index] == 1;
      final prefix = stale ? 'LAST VIRTUAL' : 'VIRTUAL';
      if (index < 2) return '$prefix ${active ? 'ON' : 'OFF'}';
      final state = active ? 'OPEN · 180°' : 'CLOSED · 0°';
      final unavailable = virtualWindowRuleAvailable == false
          ? ' · gas unavailable'
          : '';
      return '$prefix $state$unavailable';
    }
    if (physicalOutputsEnabled == false) return 'DISABLED — SAFE MONITORING';
    if (physicalOutputsEnabled != true) return 'UNKNOWN';
    if (actuatorIsAvailable(index) == false) return 'NOT ENABLED';
    if (index < 0 || index >= actualAction.length) return 'UNKNOWN';

    final action = actualAction[index];
    if (index < 2) {
      if (action == null) return 'UNKNOWN';
      return action == 1 ? 'ON (commanded)' : 'OFF (commanded)';
    }

    final windowIndex = index - 2;
    final state = windowIndex < actualWindowStates.length
        ? actualWindowStates[windowIndex].toLowerCase()
        : 'unknown';
    if (const {'not_enabled', 'disabled', 'unconfigured'}.contains(state)) {
      return 'NOT ENABLED';
    }
    if (state == 'fault') return 'FAULT · window position unconfirmed';

    final commandedOpen = action == null
        ? state == 'open'
              ? true
              : state == 'closed'
              ? false
              : null
        : action == 1;
    if (commandedOpen == null) {
      return state == 'moving' ? 'MOVING · position unconfirmed' : 'UNKNOWN';
    }

    final angle =
        servoCommandedAnglesDeg != null &&
            windowIndex < servoCommandedAnglesDeg!.length
        ? servoCommandedAnglesDeg![windowIndex]
        : null;
    final angleText = angle == null
        ? ''
        : ' · servo ${angle.toStringAsFixed(1)}°';
    return '${commandedOpen ? 'OPEN' : 'CLOSED'} (commanded)$angleText';
  }

  String get actuatorRuntimeStatus {
    final controller = controllerRunning == true
        ? 'controller running'
        : controllerRunning == false
        ? 'controller stopped'
        : 'controller status unavailable';
    final outputs = physicalOutputsEnabled == true
        ? 'physical outputs enabled'
        : physicalOutputsEnabled == false
        ? (virtualAction != null ? 'virtual actions only' : 'safe monitoring only')
        : 'output availability unknown';
    return '$controller · $outputs';
  }

  factory TelemetryReading.fromJson(Map<String, dynamic> json) {
    final payload = _map(json['payload']);
    final observation = _map(payload['observation']);
    final rawQuality = _map(observation['quality']);
    final actionRaw = payload['actual_action'];
    final action = actionRaw is List
        ? List<int?>.generate(4, (index) {
            if (index >= actionRaw.length || actionRaw[index] == null) {
              return null;
            }
            final value = actionRaw[index];
            return value is num && (value == 0 || value == 1)
                ? value.toInt()
                : null;
          })
        : List<int?>.filled(4, null);
    final virtualRaw = payload['virtual_action'];
    final virtual = payload['virtual_action_semantics'] == 'software_only_no_physical_feedback' &&
            virtualRaw is List && virtualRaw.length == 4
        ? List<int?>.generate(4, (index) {
            final value = virtualRaw[index];
            return value is num && (value == 0 || value == 1) ? value.toInt() : null;
          })
        : null;
    final requestedRaw =
        payload['allowed_action'] ?? payload['proposed_action'];
    final requested = requestedRaw is List
        ? List<int?>.generate(4, (index) {
            if (index >= requestedRaw.length || requestedRaw[index] == null) {
              return null;
            }
            final value = requestedRaw[index];
            return value is num && (value == 0 || value == 1)
                ? value.toInt()
                : null;
          })
        : List<int?>.filled(4, null);
    final stateRaw = payload['actual_window_states'];
    final states = stateRaw is List && stateRaw.length == 2
        ? stateRaw.map((value) => value.toString()).toList()
        : <String>['unknown', 'unknown'];
    final availabilityRaw =
        payload['actuator_available'] ?? payload['actuator_availability'];
    final availability = availabilityRaw is List
        ? List<bool?>.generate(4, (index) {
            if (index >= availabilityRaw.length) return null;
            final value = availabilityRaw[index];
            return value is bool ? value : null;
          })
        : null;
    final servoAnglesRaw = payload['servo_commanded_angles_deg'];
    final servoAngles = servoAnglesRaw is List
        ? List<double?>.generate(2, (index) {
            if (index >= servoAnglesRaw.length) return null;
            return _number(servoAnglesRaw[index]);
          })
        : null;
    final occupancy = observation['occupancy_state']?.toString() ?? 'unknown';
    final motion = observation['motion_recent'] is bool
        ? observation['motion_recent'] as bool
        : null;
    return TelemetryReading(
      roomId:
          json['room_id']?.toString() ??
          json['roomId']?.toString() ??
          'unknown',
      eventId: json['event_id']?.toString() ?? '',
      recordedAt: DateTime.tryParse(
        json['observed_at']?.toString() ?? json['recordedAt']?.toString() ?? '',
      )?.toLocal(),
      source: json['source']?.toString() ?? 'unknown',
      temperatureC: _number(
        observation['temperature_c'] ?? json['temperatureC'],
      ),
      humidityPct: _number(observation['humidity_pct'] ?? json['humidityPct']),
      pressureHpa: _number(observation['pressure_hpa']),
      illuminanceLux: _number(
        observation['light_lux'] ?? json['illuminanceLux'],
      ),
      gasIndex: _number(observation['gas_index']),
      gasAdcVoltageV: _number(observation['gas_adc_voltage_v']),
      gasModuleVoltageV: _number(observation['gas_module_voltage_v']),
      gasAdcRaw: observation['gas_adc_raw'] is num
          ? (observation['gas_adc_raw'] as num).toInt()
          : null,
      noiseLeftDbfs: _number(observation['noise_left_dbfs']),
      noiseRightDbfs: _number(observation['noise_right_dbfs']),
      soundPercentage: _number(observation['sound_percentage']),
      motionRecent:
          motion ??
          (json['occupied'] is bool ? json['occupied'] as bool : null),
      occupancyState: occupancy,
      quality: rawQuality.map(
        (key, value) => MapEntry(key.toString(), value.toString()),
      ),
      scorePct: _number(payload['score_pct']),
      scoreCoveragePct: _number(payload['score_coverage_pct']) ?? 0,
      scoreDimensionsPct: _map(
        payload['dimensions_pct'],
      ).map((key, value) => MapEntry(key.toString(), _number(value))),
      requestedAction: requested,
      policyProposal: _action(payload['policy_proposal']),
      inferenceLatencyMs: _number(payload['inference_latency_ms']),
      mode: payload['mode']?.toString() ?? 'unknown',
      actualAction: action,
      actualWindowStates: states,
      modelVersion:
          payload['model_version']?.toString() ??
          json['modelVersion']?.toString(),
      stale: json['_stale'] == true,
      teacherRatingPct: _number(payload['teacher_rating_pct']),
      receivedAt: DateTime.tryParse(
        json['received_at']?.toString() ?? '',
      )?.toLocal(),
      clockSynced: json['clock_synced'] == true,
      serverDeliveryLatencyMs: _number(json['server_delivery_latency_ms']),
      physicalOutputsEnabled: payload['physical_outputs_enabled'] is bool
          ? payload['physical_outputs_enabled'] as bool
          : null,
      controllerRunning: payload['controller_running'] is bool
          ? payload['controller_running'] as bool
          : null,
      actuatorAvailable: availability,
      virtualAction: virtual,
      virtualWindowRuleAvailable: payload['virtual_window_rule_available'] is bool
          ? payload['virtual_window_rule_available'] as bool
          : null,
      servoCommandedAnglesDeg: servoAngles,
      motionSemantics: payload['motion_semantics']?.toString(),
    );
  }

  Map<String, dynamic> toJson() => {
    'schema_version': '1.0',
    'room_id': roomId,
    'event_id': eventId,
    'observed_at': recordedAt?.toUtc().toIso8601String(),
    'received_at': receivedAt?.toUtc().toIso8601String(),
    'clock_synced': clockSynced,
    'server_delivery_latency_ms': serverDeliveryLatencyMs,
    'source': source,
    'payload': {
      'observation': {
        'temperature_c': temperatureC,
        'humidity_pct': humidityPct,
        'pressure_hpa': pressureHpa,
        'light_lux': illuminanceLux,
        'gas_index': gasIndex,
        'gas_adc_raw': gasAdcRaw,
        'gas_adc_voltage_v': gasAdcVoltageV,
        'gas_module_voltage_v': gasModuleVoltageV,
        'noise_left_dbfs': noiseLeftDbfs,
        'noise_right_dbfs': noiseRightDbfs,
        'sound_percentage': soundPercentage,
        'motion_recent': motionRecent,
        'occupancy_state': occupancyState,
        'quality': quality,
      },
      'score_pct': scorePct,
      'score_coverage_pct': scoreCoveragePct,
      'dimensions_pct': scoreDimensionsPct,
      'allowed_action': requestedAction,
      'policy_proposal': policyProposal,
      'inference_latency_ms': inferenceLatencyMs,
      'mode': mode,
      'actual_action': actualAction,
      'actual_window_states': actualWindowStates,
      'physical_outputs_enabled': physicalOutputsEnabled,
      'controller_running': controllerRunning,
      'actuator_available': actuatorAvailable,
      'virtual_action': virtualAction,
      'virtual_action_semantics': virtualAction == null ? null : 'software_only_no_physical_feedback',
      'virtual_window_rule_available': virtualWindowRuleAvailable,
      'servo_commanded_angles_deg': servoCommandedAnglesDeg,
      'motion_semantics': motionSemantics,
      'model_version': modelVersion,
      '_stale': stale,
      'teacher_rating_pct': teacherRatingPct,
    },
  };

  static TelemetryReading simulatedDemo(int index) {
    final recorded = DateTime.now().subtract(
      Duration(minutes: 5 * (23 - index)),
    );
    return TelemetryReading(
      roomId: 'sim-room-001',
      eventId: 'demo-$index',
      recordedAt: recorded,
      source: 'simulated',
      temperatureC: 22.7 + (index % 7) * .35,
      humidityPct: null,
      pressureHpa: 1010 + (index % 4) * .5,
      illuminanceLux: 390 + (index % 9) * 20,
      gasIndex: null,
      gasAdcVoltageV: null,
      gasModuleVoltageV: null,
      noiseLeftDbfs: -48 + (index % 6) * 1.2,
      noiseRightDbfs: -50 + (index % 5) * 1.4,
      motionRecent: index % 11 != 0,
      occupancyState: index % 11 != 0
          ? 'occupied_recent_motion'
          : 'no_recent_motion',
      quality: const {
        'temperature_c': 'ok',
        'humidity_pct': 'missing',
        'pressure_hpa': 'ok',
        'light_lux': 'ok',
        'gas_index': 'uncalibrated',
        'noise_left_dbfs': 'uncalibrated',
        'noise_right_dbfs': 'uncalibrated',
        'motion_recent': 'ok',
      },
      scorePct: null,
      scoreCoveragePct: 0,
      scoreDimensionsPct: const {
        'thermal': null,
        'humidity': null,
        'light': null,
        'gas': null,
        'noise': null,
      },
      requestedAction: <int?>[
        0,
        0,
        index % 3 == 0 ? 1 : 0,
        index % 3 == 1 ? 1 : 0,
      ],
      policyProposal: <int?>[
        0,
        0,
        index % 3 == 0 ? 1 : 0,
        index % 3 == 1 ? 1 : 0,
      ],
      actualAction: const <int?>[0, 0, null, null],
      actualWindowStates: const ['unknown', 'unknown'],
      modelVersion: null,
      stale: true,
    );
  }

  factory TelemetryReading.empty() => const TelemetryReading(
    roomId: 'unknown',
    eventId: '',
    recordedAt: null,
    source: 'none',
    temperatureC: null,
    humidityPct: null,
    pressureHpa: null,
    illuminanceLux: null,
    gasIndex: null,
    gasAdcVoltageV: null,
    gasModuleVoltageV: null,
    noiseLeftDbfs: null,
    noiseRightDbfs: null,
    motionRecent: null,
    occupancyState: 'unknown',
    quality: {},
    scorePct: null,
    scoreCoveragePct: 0,
    actualAction: [null, null, null, null],
    requestedAction: [null, null, null, null],
    policyProposal: [null, null, null, null],
    scoreDimensionsPct: {},
    actualWindowStates: ['unknown', 'unknown'],
    modelVersion: null,
    mode: 'unknown',
    stale: true,
  );
}

String formatTimestampMillis(DateTime? value) {
  if (value == null) return 'Unavailable';
  return value.toLocal().toIso8601String().replaceFirst('T', ' ');
}

Map<String, dynamic> _map(dynamic value) =>
    value is Map ? value.cast<String, dynamic>() : <String, dynamic>{};
List<int?> _action(dynamic value) => value is List
    ? List<int?>.generate(4, (index) {
        if (index >= value.length || value[index] == null) return null;
        final item = value[index];
        return item is num && (item == 0 || item == 1) ? item.toInt() : null;
      })
    : List<int?>.filled(4, null);
double? _number(dynamic value) =>
    value is num && value.isFinite ? value.toDouble() : null;
