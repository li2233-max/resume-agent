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
      // The backend may still be starting.
    }
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  throw new Error(`Timed out waiting for ${BACKEND_URL}/health`)
}

async function analyzeCandidate() {
  return fetchJson(`${BACKEND_URL}/api/v1/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      jd_text:
        '岗位：大模型应用开发工程师\n任职要求：3年以上 Python/FastAPI 开发经验，熟悉 LangGraph、RAG、Docker。\n加分项：DeepSeek/Ollama API、模型降级、Agent 工作流。',
      resume_text:
        '林舟\n本科 软件工程\n4年 Python 后端与 AI 应用开发经验\n技能：Python, FastAPI, LangGraph, RAG, Docker, DeepSeek API\n项目：招聘初筛 Agent，支持规则评分、模型增强与失败降级。',
    }),
  })
}

function assertReviewData(data, expectedStatus) {
  if (!data?.record_id) {
    throw new Error('Expected analyze response to include record_id')
  }
  if (data.review_status !== expectedStatus) {
    throw new Error(`Expected review_status ${expectedStatus}, got ${data.review_status}`)
  }
}

async function main() {
  await waitForHealth()

  const initial = await analyzeCandidate()
  if (!initial.ok || !initial.json?.data) {
    throw new Error(`Analyze failed with status ${initial.status}`)
  }
  assertReviewData(initial.json.data, 'pending_review')

  const recordId = initial.json.data.record_id
  const approved = await fetchJson(`${BACKEND_URL}/api/v1/history/${recordId}/review`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      review_status: 'approved',
      reviewer: 'R13 自测',
      review_note: '通过初筛，建议进入一面。',
    }),
  })
  if (!approved.ok || !approved.json?.data) {
    throw new Error(`Review update failed with status ${approved.status}`)
  }
  assertReviewData(approved.json.data, 'approved')
  if (approved.json.data.reviewer !== 'R13 自测') {
    throw new Error(`Expected reviewer R13 自测, got ${approved.json.data.reviewer}`)
  }

  const detail = await fetchJson(`${BACKEND_URL}/api/v1/history/${recordId}`)
  if (!detail.ok || !detail.json?.data) {
    throw new Error(`History detail failed with status ${detail.status}`)
  }
  assertReviewData(detail.json.data, 'approved')

  console.log(
    JSON.stringify(
      {
        pass: true,
        backendUrl: BACKEND_URL,
        recordId,
        reviewStatus: detail.json.data.review_status,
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
