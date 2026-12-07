/**
 * Starts the throwaway backend used by the Phase 32 Playwright suite.
 *
 * Why a launcher instead of a one-line uvicorn command: the suite must run
 * without an LLM key, without Neon, and from a clean database every time.
 * This script:
 *   1. resolves the repo `.venv` Python for the current OS,
 *   2. deletes the previous `e2e_backend.db` + `e2e_uploads/`,
 *   3. applies Alembic migrations,
 *   4. starts uvicorn on 127.0.0.1:8010 with `LLM_PROVIDER=mock`,
 *      `EMAIL_PROVIDER=console`, and the scheduler disabled.
 *
 * Ports: backend 8010, frontend 5180 (see playwright.config.ts). They are
 * intentionally different from the dev defaults so an already-running dev
 * server is never reused by accident.
 */
import { spawn, spawnSync } from "node:child_process";
import { existsSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, "../..");
const backendDir = path.join(repoRoot, "backend");

const python =
  process.platform === "win32"
    ? path.join(repoRoot, ".venv", "Scripts", "python.exe")
    : path.join(repoRoot, ".venv", "bin", "python");

if (!existsSync(python)) {
  console.error(`[e2e] Python venv not found at ${python}. Create it and install backend deps first.`);
  process.exit(1);
}

const dbPath = path.join(repoRoot, "e2e_backend.db");
const storagePath = path.join(repoRoot, "e2e_uploads");

for (const suffix of ["", "-wal", "-shm"]) {
  rmSync(`${dbPath}${suffix}`, { force: true });
}
rmSync(storagePath, { recursive: true, force: true });

const env = {
  ...process.env,
  PYTHONPATH: backendDir,
  // Absolute SQLite path; forward slashes keep the URL valid on Windows.
  DATABASE_URL: `sqlite:///${dbPath.replace(/\\/g, "/")}`,
  JWT_SECRET_KEY: "e2e-secret-key-not-for-production",
  LLM_PROVIDER: "mock",
  SCHEDULER_ENABLED: "false",
  EMAIL_PROVIDER: "console",
  FRONTEND_ORIGIN: "http://localhost:5180",
  STORAGE_PATH: storagePath,
  AUTH_RATE_LIMIT_PER_MINUTE: "10000",
  RECURRENCE_AUTO_CREATE: "true",
};

console.log("[e2e] applying migrations to", dbPath);
const migrate = spawnSync(python, ["-m", "alembic", "upgrade", "head"], {
  cwd: backendDir,
  env,
  stdio: "inherit",
});
if (migrate.status !== 0) {
  process.exit(migrate.status ?? 1);
}

console.log("[e2e] starting backend on http://127.0.0.1:8010 (LLM_PROVIDER=mock)");
const server = spawn(
  python,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010", "--log-level", "warning"],
  { cwd: backendDir, env, stdio: "inherit" },
);

const shutdown = () => {
  server.kill();
};
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
server.on("exit", (code) => process.exit(code ?? 0));
