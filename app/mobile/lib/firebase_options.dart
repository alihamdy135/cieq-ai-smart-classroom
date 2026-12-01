import 'package:firebase_core/firebase_core.dart';

/// Public Firebase client configuration for CIEQ-AI Smart Classroom.
class DefaultFirebaseOptions {
  static FirebaseOptions get currentPlatform => const FirebaseOptions(
        apiKey: 'AIzaSyAIsVzcocGR2FkFkYu3pWHFprCn-6G2YwQ',
        appId: '1:1076309777563:web:769400e6ccd6a4ddecba3e',
        messagingSenderId: '1076309777563',
        projectId: 'cieq-ai-smart-classroom',
        authDomain: 'cieq-ai-smart-classroom.firebaseapp.com',
        storageBucket: 'cieq-ai-smart-classroom.firebasestorage.app',
      );
}

