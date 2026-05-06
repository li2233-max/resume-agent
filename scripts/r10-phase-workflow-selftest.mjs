import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'

const ROOT = process.cwd()
const BACKEND_DIR = path.join(ROOT, 'backend')
const DEFAULT_BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000'
const FALLBACK_BACKEND_URL = 'http://127.0.0.1:8011'

const EXPECTED_PHASE_KEYS = [
  'input_validation',
  'parse_normalize',
  'rule_analysis',
  'model_enhancement',
  'finalization',
]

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
      jd_text: 'Role: Backend engineer\nMust have: Python, FastAPI, Docker, SQL\nNice to have: LangGraph',
      resume_text:
        'Candidate: Lin Wei\n5 years Python backend experience. Built FastAPI services, Docker deployments, and SQL reporting jobs.',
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

function phasesOf(payload) {
  return payload.json?.data?.workflow_phases || []
}

function assertPhasePayload(payload, { expectDegraded = false } = {}) {
  if (!payload.ok || !payload.json?.data) {
    throw new Error(`Analyze failed with status ${payload.status}`)
  }

  const data = payload.json.data
  const phases = phasesOf(payload)
  const phaseKeys = phases.map((phase) => phase.key)
  if (JSON.stringify(phaseKeys) !== JSON.stringify(EXPECTED_PHASE_KEYS)) {
    throw new Error(`Unexpected phase order: ${phaseKeys.join(', ')}`)
  }

  for (const phase of phases) {
    if (!phase.name || !phase.status || !Array.isArray(phase.steps)) {
      throw new Error(`Invalid phase payload: ${JSON.stringify(phase)}`)
    }
  }

  const modelPhase = phases.find((phase) => phase.key === 'model_enhancement')
  if (!modelPhase) {
    throw new Error('Missing model_enhancement phase')
  }
  if (expectDegraded && modelPhase.status !== 'degraded') {
    throw new Error(`Expected degraded model phase, got ${modelPhase.status}`)
  }
  if (!expectDegraded && !['completed', 'skipped', 'degraded'].includes(modelPhase.status)) {
    throw new Error(`Unexpected model phase status: ${modelPhase.status}`)
  }

  if (data.workflow_name !== 'langgraph_resume_screening') {
    throw new Error(`Unexpected workflow_name: ${data.workflow_name}`)
  }
}

async function runFallbackPhaseCheck() {
  const child = spawn(
    backendPython(),
    ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8011'],
    {
      cwd: BACKEND_DIR,
      env: {
        ...process.env,
        MODEL_ENHANCED: 'true',
        MODEL_PROVIDER: 'invalid_provider',
      },
      stdio: 'ignore',
      windowsHide: true,
    }
  )

  try {
    await waitForHealth(FALLBACK_BACKEND_URL)
    const payload = await analyzeAt(FALLBACK_BACKEND_URL)
    assertPhasePayload(payload, { expectDegraded: true })
    return payload.json.data.trace_id
  } finally {
    child.kill('SIGTERM')
    await sleep(1000)
    if (!child.killed) {
      child.kill('SIGKILL')
    }
  }
}

async function main() {
  await waitForHealth(DEFAULT_BACKEND_URL)
  const successPayload = await analyzeAt(DEFAULT_BACKEND_URL)
  assertPhasePayload(successPayload)
  const fallbackTraceId = await runFallbackPhaseCheck()

  console.log(
    JSON.stringify(
      {
        pass: true,
        backendUrl: DEFAULT_BACKEND_URL,
        phaseKeys: phasesOf(successPayload).map((phase) => phase.key),
        successTraceId: successPayload.json.data.trace_id,
        fallbackTraceId,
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
        backendUrl: DEFAULT_BACKEND_URL,
        message: error?.message || String(error),
      },
      null,
      2
    )
  )
  process.exitCode = 1
})
