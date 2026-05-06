import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'

const ROOT = process.cwd()
const BACKEND_DIR = path.join(ROOT, 'backend')
const DEFAULT_BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000'
const FALLBACK_BACKEND_URL = 'http://127.0.0.1:8010'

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
      // ignore transient startup failures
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
      jd_text: '岗位：数据分析师\n任职要求：3年以上经验，熟悉SQL、数据分析、报表体系。',
      resume_text: '张三\n本科 统计学\n4年数据分析经验\n技能：SQL, Python, Tableau\n项目：增长分析平台',
    }),
  })
}

function workflowSteps(data) {
  return Array.isArray(data?.workflow_steps) ? data.workflow_steps : []
}

function workflowPhases(data) {
  return Array.isArray(data?.workflow_phases) ? data.workflow_phases : []
}

function assertLangGraphPayload(payload, expectedStatus, extraStep = null) {
  if (!payload.ok || !payload.json?.data) {
    throw new Error(`Analyze failed with status ${payload.status}`)
  }
  const data = payload.json.data
  if (data.workflow_name !== 'langgraph_resume_screening') {
    throw new Error(`Unexpected workflow_name: ${data.workflow_name}`)
  }
  const steps = workflowSteps(data)
  const required = ['parse_resume', 'parse_jd', 'score_candidate', 'generate_report', 'enhance_with_model', 'finalize_response']
  for (const step of required) {
    if (!steps.includes(step)) {
      throw new Error(`Missing workflow step: ${step}`)
    }
  }
  if (extraStep && !steps.includes(extraStep)) {
    throw new Error(`Missing extra workflow step: ${extraStep}`)
  }
  if (data.status !== expectedStatus) {
    throw new Error(`Expected status ${expectedStatus}, got ${data.status}`)
  }
  const phases = workflowPhases(data)
  if (phases.length < 5) {
    throw new Error(`Workflow phase count too small: ${phases.length}`)
  }
}

function backendPython() {
  const winPython = path.join(BACKEND_DIR, '.venv', 'Scripts', 'python.exe')
  if (process.platform === 'win32' && fs.existsSync(winPython)) {
    return winPython
  }
  return process.platform === 'win32' ? 'python' : 'python3'
}

async function runFallbackBackendCheck() {
  const child = spawn(
    backendPython(),
    ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8010'],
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
    assertLangGraphPayload(payload, 'scored_fallback', 'fallback_to_rules')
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
  if (!successPayload.ok || !successPayload.json?.data) {
    throw new Error(`Primary backend analyze failed: ${successPayload.status}`)
  }
  const successStatus = successPayload.json.data.status
  if (!['scored_model', 'scored_fallback', 'scored'].includes(successStatus)) {
    throw new Error(`Unexpected primary status: ${successStatus}`)
  }
  assertLangGraphPayload(successPayload, successStatus)

  const fallbackTraceId = await runFallbackBackendCheck()

  console.log(
    JSON.stringify(
      {
        pass: true,
        backendUrl: DEFAULT_BACKEND_URL,
        successStatus,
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
