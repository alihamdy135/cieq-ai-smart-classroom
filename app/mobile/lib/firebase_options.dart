import 'package:firebase_core/firebase_core.dart';

/// Public Firebase client configuration for CIEQ-AI Smart Classroom.
class DefaultFirebaseOptions {
  static FirebaseOptions get currentPlatform => FirebaseOptions(
    apiKey: const String.fromEnvironment(
      'CIEQ_FIREBASE_API_KEY',
      defaultValue: 'AIzaSyAIsVzcocGR2FkFkYu3pWHFprCn-6G2YwQ',
    ),
    appId: const String.fromEnvironment(
      'CIEQ_FIREBASE_APP_ID',
      defaultValue: '1:1076309777563:web:769400e6ccd6a4ddecba3e',
    ),
    messagingSenderId: const String.fromEnvironment(
      'CIEQ_FIREBASE_SENDER_ID',
      defaultValue: '1076309777563',
    ),
    projectId: const String.fromEnvironment(
      'CIEQ_FIREBASE_PROJECT_ID',
      defaultValue: 'cieq-ai-smart-classroom',
    ),
    authDomain: const String.fromEnvironment(
      'CIEQ_FIREBASE_AUTH_DOMAIN',
      defaultValue: 'cieq-ai-smart-classroom.firebaseapp.com',
    ),
    storageBucket: const String.fromEnvironment(
      'CIEQ_FIREBASE_STORAGE_BUCKET',
      defaultValue: 'cieq-ai-smart-classroom.firebasestorage.app',
    ),
  );
}
