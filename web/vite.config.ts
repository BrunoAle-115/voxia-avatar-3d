import { defineConfig } from 'vite';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

function loadRootEnv(): Record<string, string> {
  const envPath = resolve(process.cwd(), '../.env');
  const out: Record<string, string> = {};
  if (!existsSync(envPath)) return out;
  for (const raw of readFileSync(envPath, 'utf8').split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith('#') || !line.includes('=')) continue;
    const eq = line.indexOf('=');
    out[line.slice(0, eq).trim()] = line.slice(eq + 1).trim();
  }
  return out;
}

export default defineConfig({
  server: {
    port: 5173,
    strictPort: false,
  },
  plugins: [
    {
      name: 'voxia-local-env-bridge',
      configureServer(server) {
        // Dev-only endpoint so local browser testing reads ../.env without
        // ever hardcoding or bundling API keys into src/ or dist/.
        server.middlewares.use('/api/runtime-config', (req, res) => {
          const remote = req.socket.remoteAddress ?? '';
          const isLoopback = remote === '127.0.0.1' || remote === '::1' || remote === '::ffff:127.0.0.1';
          if (!isLoopback || (req.headers.host && !/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/i.test(req.headers.host))) {
            res.statusCode = 403;
            res.end(JSON.stringify({ error: 'Local dev only' }));
            return;
          }
          const env = loadRootEnv();
          res.setHeader('Content-Type', 'application/json');
          res.setHeader('Cache-Control', 'no-store');
          res.end(
            JSON.stringify({
              hasServerKey: Boolean(env.GEMINI_API_KEY),
              geminiApiKey: env.GEMINI_API_KEY ?? '',
              model: env.GEMINI_LIVE_MODEL ?? 'models/gemini-2.5-flash-native-audio-latest',
              voiceName: env.GEMINI_VOICE_NAME ?? 'Aoede',
            }),
          );
        });
      },
    },
  ],
});
