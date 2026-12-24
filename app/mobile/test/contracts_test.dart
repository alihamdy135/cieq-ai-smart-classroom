import 'package:flutter_test/flutter_test.dart';
import 'package:cieq_ai_app/models/contract.dart';
import 'package:cieq_ai_app/models/telemetry.dart';

void main() {
  test('action vector order is frozen as fan, light, window1, window2', () {
    expect(const CieqAction(1, 0, 1, 0).toJson(), [1, 0, 1, 0]);
    expect(CieqAction.fromJson([0, 1, 0, 1]).toJson(), [0, 1, 0, 1]);
    expect(() => CieqAction.fromJson([0, 1, 0]), throwsFormatException);
    expect(() => CieqAction.fromJson([0, 2, 0, 1]), throwsFormatException);
  });

  test(
    'missing sensor data remains null and is not converted to a zero reading',
    () {
      final reading = TelemetryReading.fromJson({
        'schema_version': '1.0',
        'room_id': 'room-test',
        'event_id': 'event-test',
        'observed_at': '2026-12-24T18:00:00Z',
        'source': 'physical',
        'payload': {
          'observation': {
            'temperature_c': null,
            'humidity_pct': 45.0,
            'pressure_hpa': null,
            'light_lux': null,
            'gas_index': null,
            'noise_left_dbfs': null,
            'noise_right_dbfs': null,
            'motion_recent': null,
            'occupancy_state': 'unknown',
            'quality': {'temperature_c': 'missing'},
          },
          'score_pct': null,
          'score_coverage_pct': 15,
          'actual_action': [0, 0, null, null],
        },
      });
      expect(reading.temperatureC, isNull);
      expect(reading.pressureHpa, isNull);
      expect(reading.gasIndex, isNull);
      expect(reading.humidityPct, 45.0);
      expect(reading.actualAction, [0, 0, null, null]);
    },
  );
}
