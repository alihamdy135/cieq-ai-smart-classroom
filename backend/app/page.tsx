export default function Home() {
  return <main style={{ fontFamily: "system-ui", padding: 32 }}><h1>CIEQ-AI API</h1><p>Backend liveness: <a href="/api/v1/health">/api/v1/health</a>. Detailed readiness requires an authenticated request.</p></main>;
}

