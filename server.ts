import express from 'express';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import {spawn, type ChildProcess} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.DEFAULT_APP_PORT || 3000);
const DJANGO_HOST = '127.0.0.1';
// Port 8000 is reserved by the AI Studio control-plane-api; run Django on 8001.
const DJANGO_PORT = Number(process.env.DJANGO_PORT || 8001);

let activeDjango: ChildProcess | null = null;
let djangoIsReady = false;

function buildDjangoEnv(): NodeJS.ProcessEnv {
  const pyDepsDir = path.resolve(__dirname, 'backend', 'py_deps');
  const existingPyPath = process.env.PYTHONPATH ? `${path.delimiter}${process.env.PYTHONPATH}` : '';
  return {
    ...process.env,
    PYTHONUNBUFFERED: '1',
    PYTHONPATH: fs.existsSync(pyDepsDir) ? `${pyDepsDir}${existingPyPath}` : process.env.PYTHONPATH,
  };
}

function spawnProcess(cmd: string, args: string[], label: string): ChildProcess {
  const child = spawn(cmd, args, {
    cwd: __dirname,
    stdio: ['ignore', 'pipe', 'pipe'],
    env: buildDjangoEnv(),
  });
  child.stdout?.on('data', (chunk) => process.stdout.write(`[${label}] ${chunk}`));
  child.stderr?.on('data', (chunk) => process.stderr.write(`[${label}] ${chunk}`));
  child.on('error', (err) => {
    console.error(`[${label}] Process error:`, err.message);
  });
  return child;
}

function startDjangoServer(): void {
  const backendDir = path.resolve(__dirname, 'backend');
  const venvPython = path.resolve(__dirname, '.venv', 'bin', 'python');
  const pyBin = fs.existsSync(venvPython) ? venvPython : 'python3';

  const startRunserverFallback = () => {
    activeDjango = spawnProcess(
      pyBin,
      [path.join(backendDir, 'manage.py'), 'runserver', `${DJANGO_HOST}:${DJANGO_PORT}`, '--noreload'],
      'django-runserver'
    );
  };

  const gProc = spawnProcess(
    pyBin,
    [
      '-m',
      'gunicorn',
      '--workers',
      '1',
      '--threads',
      '4',
      '--bind',
      `${DJANGO_HOST}:${DJANGO_PORT}`,
      '--timeout',
      '60',
      '--chdir',
      backendDir,
      'config.wsgi:application',
    ],
    'django'
  );
  activeDjango = gProc;
  gProc.on('exit', (code) => {
    if (code !== 0 && !djangoIsReady) {
      console.warn(`[django] Gunicorn exited with code ${code}; falling back to manage.py runserver.`);
      startRunserverFallback();
    }
  });
}

async function ensureDjangoReady(timeoutMs = 15000): Promise<boolean> {
  if (djangoIsReady) return true;
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const ok = await new Promise<boolean>((resolve) => {
      const req = http.get(
        {hostname: DJANGO_HOST, port: DJANGO_PORT, path: '/api/health/', timeout: 800},
        (res) => {
          res.resume();
          resolve(res.statusCode === 200);
        }
      );
      req.on('error', () => resolve(false));
      req.on('timeout', () => {
        req.destroy();
        resolve(false);
      });
    });
    if (ok) {
      djangoIsReady = true;
      return true;
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  return false;
}

async function main() {
  startDjangoServer();
  const djangoBootPromise = ensureDjangoReady(15000);

  const cleanup = () => {
    if (activeDjango && !activeDjango.killed) {
      activeDjango.kill('SIGTERM');
    }
  };
  process.on('SIGINT', () => {
    cleanup();
    process.exit(0);
  });
  process.on('SIGTERM', () => {
    cleanup();
    process.exit(0);
  });
  process.on('exit', cleanup);

  const app = express();

  // Reverse proxy all /api/* traffic straight to Django WSGI server on port 8001
  app.use('/api', async (req, res) => {
    await djangoBootPromise;

    const targetPath = `/api${req.url}`;
    const headers: http.OutgoingHttpHeaders = {...req.headers};
    headers.host = `${DJANGO_HOST}:${DJANGO_PORT}`;

    const proxyReq = http.request(
      {
        hostname: DJANGO_HOST,
        port: DJANGO_PORT,
        path: targetPath,
        method: req.method,
        headers,
      },
      (proxyRes) => {
        res.status(proxyRes.statusCode || 502);
        for (const [key, val] of Object.entries(proxyRes.headers)) {
          if (val !== undefined) {
            res.setHeader(key, val);
          }
        }
        proxyRes.pipe(res);
      }
    );

    proxyReq.on('error', (err) => {
      if (!res.headersSent) {
        res.status(502).json({
          error: 'Django backend unavailable',
          detail: err.message,
        });
      }
    });

    req.pipe(proxyReq);
  });

  const httpServer = http.createServer(app);

  if (process.env.NODE_ENV === 'production') {
    const distDir = path.resolve(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  } else {
    const {createServer: createViteServer} = await import('vite');
    const vite = await createViteServer({
      server: {
        middlewareMode: true,
        allowedHosts: true,
        ws: {server: httpServer},
      },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  httpServer.listen(PORT, '0.0.0.0', () => {
    console.log(`[server] RouteFuel Optimizer running at http://0.0.0.0:${PORT} (Django proxy -> ${DJANGO_HOST}:${DJANGO_PORT})`);
  });
}

main().catch((err) => {
  console.error('[server] Fatal startup error:', err);
  process.exit(1);
});
