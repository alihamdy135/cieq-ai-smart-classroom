class TelemetryReading {
  const TelemetryReading({
    required this.roomId,
    required this.recordedAt,
    required this.temperatureC,
    required this.humidityPct,
    required this.illuminanceLux,
    required this.noiseDbA,
    required this.mq135AdcRaw,
    required this.occupied,
    this.qualityLabel,
    this.qualityConfidence,
    this.fanOn = false,
    this.warmLedOn = false,
    this.coolLedOn = false,
    this.buzzersActive = false,
    this.buzzerCorner = 0,
  });

  final String roomId;
  final DateTime recordedAt;
  final double temperatureC;
  final double humidityPct;
  final double illuminanceLux;
  final double noiseDbA;
  final double mq135AdcRaw;
  final bool occupied;
  final String? qualityLabel;
  final double? qualityConfidence;
  final bool fanOn;
  final bool warmLedOn;
  final bool coolLedOn;
  final bool buzzersActive;
  final int buzzerCorner;

  factory TelemetryReading.fromJson(Map<String, dynamic> json) {
    double number(String key) => (json[key] as num?)?.toDouble() ?? 0;
    return TelemetryReading(
      roomId: json['roomId']?.toString() ?? 'classroom-01',
      recordedAt: DateTime.tryParse(json['recordedAt']?.toString() ?? '')?.toLocal() ?? DateTime.now(),
      temperatureC: number('temperatureC'),
      humidityPct: number('humidityPct'),
      illuminanceLux: number('illuminanceLux'),
      noiseDbA: number('noiseDbA'),
      mq135AdcRaw: number('mq135AdcRaw'),
      occupied: json['occupied'] == true,
      qualityLabel: json['qualityLabel']?.toString(),
      qualityConfidence: (json['qualityConfidence'] as num?)?.toDouble(),
      fanOn: json['fanOn'] == true,
      warmLedOn: json['warmLedOn'] == true,
      coolLedOn: json['coolLedOn'] == true,
      buzzersActive: json['buzzersActive'] == true,
      buzzerCorner: (json['buzzerCorner'] as num?)?.toInt() ?? 0,
    );
  }

  Map<String, dynamic> toJson() => {
        'roomId': roomId,
        'recordedAt': recordedAt.toUtc().toIso8601String(),
        'temperatureC': temperatureC,
        'humidityPct': humidityPct,
        'illuminanceLux': illuminanceLux,
        'noiseDbA': noiseDbA,
        'mq135AdcRaw': mq135AdcRaw,
        'occupied': occupied,
        if (qualityLabel != null) 'qualityLabel': qualityLabel,
        if (qualityConfidence != null) 'qualityConfidence': qualityConfidence,
        'fanOn': fanOn,
        'warmLedOn': warmLedOn,
        'coolLedOn': coolLedOn,
        'buzzersActive': buzzersActive,
        'buzzerCorner': buzzerCorner,
      };

  static TelemetryReading demo(int index) {
    final now = DateTime.now();
    return TelemetryReading(
      roomId: 'classroom-01',
      recordedAt: now.subtract(Duration(minutes: 5 * (23 - index))),
      temperatureC: 22.7 + (index % 7) * .35,
      humidityPct: 46 + (index % 5) * 1.4,
      illuminanceLux: 390 + (index % 9) * 20,
      noiseDbA: 39 + (index % 6) * 2.2,
      mq135AdcRaw: 6100 + (index % 8) * 420,
      occupied: index % 11 != 0,
      fanOn: index % 4 == 0,
      warmLedOn: index % 2 == 0,
      coolLedOn: index % 3 == 0,
    );
  }
}

