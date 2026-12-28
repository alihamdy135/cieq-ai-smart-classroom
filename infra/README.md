# Infrastructure files

- `compose.yaml` runs a loopback-only local MongoDB for tests.
- `.github/workflows/ci.yml` builds and checks backend, Python edge, Flutter web and Android APK.
- `.github/workflows/firebase-hosting.yml` creates Hosting previews and gates main deployment on an explicit repository variable and protected environment.
- `firebase.json` configures SPA Hosting and the Auth Emulator endpoint.
- `backend/vercel.json` keeps the API on the Next.js Node runtime.
- `edge/systemd/cieq-edge.service.example` describes a restricted, local shadow collector service.

No hosting credential, Atlas URI, or Pi token is stored in this tree. Workflows are authored but no run or deployment was verified from this laptop.
