import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'

const ROOT = process.cwd()
const BACKEND_DIR = path.join(ROOT, 'backend')
const INVALID_PROVIDER_URL = 'http://127.0.0.1:8012'
const RETRY_BACKEND_URL = 'http://127.0.0.1:8013'

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

async function fetchJson(url, init) {
  const response = await fetch(url, init)
  const json = await response.json().catch(() => null)
  return { ok: response.ok, status: response.status, json }
}

async function waitForHealth(baseUrl, timeoutMs = 30_000) {
  const started = Date.now()
  while (Date.now() - started < timeoutMs) {
    try {
      const health = await fetchJson(`${baseUrl}/health`)
      if (health.ok) return
    } catch {
      // transient startup failure
    }
    await sleep(500)
  }
  throw new Error(`Timed out waiting for ${baseUrl}/health`)
}

async function analyzeAt(baseUrl) {
  return fetchJson(`${baseUrl}/api/v1/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      jd_text: '岗位：大模型应用开发工程师\n要求：Python、FastAPI、LangGraph、RAG、Docker。',
      resume_text: '林舟，4年 AI 应用开发经验，熟悉 Python、FastAPI、LangGraph、RAG、Docker。',
    }),
  })
}

function backendPython() {
  const winPython = path.join(BACKEND_DIR, '.venv', 'Scripts', 'python.exe')
  if (process.platform === 'win32' && fs.existsSync(winPython)) {
    return winPython
  }
  return process.platform === 'win32' ? 'python' : 'python3'
}

function startBackend(port, env) {
  return spawn(backendPython(), ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(port)], {
    cwd: BACKEND_DIR,
    env: { ...process.env, ...env },
    stdio: 'ignore',
    windowsHide: true,
  })
}

async function stopBackend(child) {
  child.kill('SIGTERM')
  await sleep(1000)
  if (!child.killed) {
    child.kill('SIGKILL')
  }
}

function modelPhase(data) {
  return data.workflow_phases.find((phase) => phase.key === 'model_enhancement')
}

function assertFallback(data, expected) {
  if (data.status !== 'scored_fallback') {
    throw new Error(`Expected scored_fallback, got ${data.status}`)
  }
  if (data.routed_to !== 'fallback_to_rules') {
    throw new Error(`Expected routed_to fallback_to_rules, got ${data.routed_to}`)
  }
  if (data.failure_type !== expected.failureType) {
    throw new Error(`Expected failure_type ${expected.failureType}, got ${data.failure_type}`)
  }
  if (data.retry_count !== expected.retryCount) {
    throw new Error(`Expected retry_count ${expected.retryCount}, got ${data.retry_count}`)
  }
  const phase = modelPhase(data)
  if (!phase || phase.status !== 'degraded') {
    throw new Error(`Expected degraded model phase, got ${JSON.stringify(phase)}`)
  }
}

async function runInvalidProviderCheck() {
  const child = startBackend(8012, {
    MODEL_ENHANCED: 'true',
    MODEL_PROVIDER: 'invalid_provider',
  })
  try {
    await waitForHealth(INVALID_PROVIDER_URL)
    const payload = await analyzeAt(INVALID_PROVIDER_URL)
    if (!payload.ok || !payload.json?.data) {
      throw new Error(`Invalid provider analyze failed: ${payload.status}`)
    }
    assertFallback(payload.json.data, { failureType: 'unsupported_provider', retryCount: 0 })
    return payload.json.data.trace_id
  } finally {
    await stopBackend(child)
  }
}

async function runRetryCheck() {
  const child = startBackend(8013, {
    MODEL_ENHANCED: 'true',
    MODEL_PROVIDER: 'ollama',
    OLLAMA_BASE_URL: 'http://127.0.0.1:1',
    MODEL_RETRY_MAX: '1',
    MODEL_RETRY_BACKOFF_MS: '1',
  })
  try {
    await waitForHealth(RETRY_BACKEND_URL)
    const payload = await analyzeAt(RETRY_BACKEND_URL)
    if (!payload.ok || !payload.json?.data) {
      throw new Error(`Retry analyze failed: ${payload.status}`)
    }
    assertFallback(payload.json.data, { failureType: 'temporary_network_failure', retryCount: 1 })
    return payload.json.data.trace_id
  } finally {
    await stopBackend(child)
  }
}

async function main() {
  const invalidProviderTraceId = await runInvalidProviderCheck()
  const retryTraceId = await runRetryCheck()

  console.log(
    JSON.stringify(
      {
        pass: true,
        invalidProviderTraceId,
        retryTraceId,
      },
      null,
      2
    )
  )
}

main().catch((error) => {
  console.error(
    JSON.stringify(
      {
        pass: false,
        message: error?.message || String(error),
      },
      null,
      2
    )
  )
  process.exitCode = 1
})
