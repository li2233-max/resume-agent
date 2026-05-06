const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000'

async function fetchJson(url, init) {
  const response = await fetch(url, init)
  const json = await response.json().catch(() => null)
  return { ok: response.ok, status: response.status, json }
}

async function waitForHealth(timeoutMs = 30_000) {
  const started = Date.now()
  while (Date.now() - started < timeoutMs) {
    try {
      const health = await fetchJson(`${BACKEND_URL}/health`)
      if (health.ok) return
    } catch {
      // transient startup failure
    }
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  throw new Error(`Timed out waiting for ${BACKEND_URL}/health`)
}

async function analyze() {
  return fetchJson(`${BACKEND_URL}/api/v1/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      jd_text: '岗位：大模型应用开发工程师\n要求：Python、FastAPI、LangGraph、RAG、Docker。',
      resume_text: '林舟，4年 AI 应用开发经验，熟悉 Python、FastAPI、LangGraph、RAG、Docker。',
    }),
  })
}

function assertRunState(payload, expectedTraceId, expectedSourceTraceId = null) {
  if (!payload.ok || !payload.json?.run) {
    throw new Error(`Run state failed with status ${payload.status}`)
  }
  const run = payload.json.run
  if (run.trace_id !== expectedTraceId) {
    throw new Error(`Expected trace_id ${expectedTraceId}, got ${run.trace_id}`)
  }
  if ((run.source_trace_id || null) !== expectedSourceTraceId) {
    throw new Error(`Expected source_trace_id ${expectedSourceTraceId}, got ${run.source_trace_id}`)
  }
  if (run.checkpoint !== 'finalized') {
    throw new Error(`Expected finalized checkpoint, got ${run.checkpoint}`)
  }
  if (run.current_node !== 'finalize_response') {
    throw new Error(`Expected current_node finalize_response, got ${run.current_node}`)
  }
  if (run.current_phase !== 'finalization') {
    throw new Error(`Expected current_phase finalization, got ${run.current_phase}`)
  }
}

async function main() {
  await waitForHealth()

  const initial = await analyze()
  if (!initial.ok || !initial.json?.data?.trace_id) {
    throw new Error(`Analyze failed with status ${initial.status}`)
  }
  const originalTraceId = initial.json.data.trace_id

  const originalRun = await fetchJson(`${BACKEND_URL}/api/v1/runs/${originalTraceId}`)
  assertRunState(originalRun, originalTraceId)

  const rerun = await fetchJson(`${BACKEND_URL}/api/v1/runs/${originalTraceId}/rerun`, { method: 'POST' })
  if (!rerun.ok || !rerun.json?.data?.trace_id) {
    throw new Error(`Rerun failed with status ${rerun.status}`)
  }
  const rerunTraceId = rerun.json.data.trace_id
  if (rerunTraceId === originalTraceId) {
    throw new Error('Rerun trace_id must be different from original trace_id')
  }

  const rerunState = await fetchJson(`${BACKEND_URL}/api/v1/runs/${rerunTraceId}`)
  assertRunState(rerunState, rerunTraceId, originalTraceId)

  console.log(
    JSON.stringify(
      {
        pass: true,
        backendUrl: BACKEND_URL,
        originalTraceId,
        rerunTraceId,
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
        backendUrl: BACKEND_URL,
        message: error?.message || String(error),
      },
      null,
      2
    )
  )
  process.exitCode = 1
})
