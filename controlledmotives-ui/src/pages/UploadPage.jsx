export default function UploadPage() {
  const buildTime = new Date().toISOString();

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      background: '#ff2e2e',
      color: '#fff',
      fontFamily: 'monospace',
      textAlign: 'center',
      padding: 24,
    }}>
      <h1 style={{ fontSize: 48, margin: 0 }}>DEPLOY TEST 🔴</h1>
      <p style={{ fontSize: 20, marginTop: 16 }}>
        If you can see this red screen, the deploy is live.
      </p>
      <p style={{ fontSize: 14, opacity: 0.8, marginTop: 24 }}>
        Rendered at: {buildTime}
      </p>
      <p style={{ fontSize: 14, opacity: 0.8, marginTop: 4 }}>
        Bumped counter: v3
      </p>
    </div>
  );
}