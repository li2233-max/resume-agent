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
      // Backend may still be starting.
    }
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  throw new Error(`Timed out waiting for ${BACKEND_URL}/health`)
}

function assertSortedByScoreDesc(items) {
  const scores = items.map((item) => item.overall_score ?? -1)
  for (let index = 1; index < scores.length; index += 1) {
    if (scores[index] > scores[index - 1]) {
      throw new Error(`Expected score_desc order, got ${scores.join(', ')}`)
    }
  }
}

async function main() {
  await waitForHealth()

  const created = await fetchJson(`${BACKEND_URL}/api/v1/batches`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      jd_text:
        '岗位：大模型应用开发工程师\n要求：Python、FastAPI、LangGraph、RAG、Docker，3年以上 AI 应用开发经验。',
      resumes: [
        {
          candidate_name: '林舟',
          resume_text:
            '林舟\n本科 软件工程\n4年 AI 应用开发经验\n技能：Python, FastAPI, LangGraph, RAG, Docker, DeepSeek API\n项目：招聘初筛 Agent。',
        },
        {
          candidate_name: '周宁',
          resume_text:
            '周宁\n本科 计算机科学\n3年后端开发经验\n技能：Python, FastAPI, MySQL, Docker\n项目：企业数据服务平台。',
        },
        {
          candidate_name: '陈可',
          resume_text:
            '陈可\n硕士 人工智能\n5年 AI 应用开发经验\n技能：Python, LangGraph, RAG, Milvus, Ollama, DeepSeek API\n项目：企业知识库 Agent。',
        },
      ],
    }),
  })

  if (!created.ok || !created.json?.job?.batch_id) {
    throw new Error(`Batch create failed with status ${created.status}`)
  }
  const batchId = created.json.job.batch_id
  if (created.json.job.total_count !== 3 || created.json.job.completed_count !== 3) {
    throw new Error(`Expected 3 completed items, got ${JSON.stringify(created.json.job)}`)
  }
  if (created.json.items.length !== 3) {
    throw new Error(`Expected 3 batch items, got ${created.json.items.length}`)
  }
  assertSortedByScoreDesc(created.json.items)

  const firstRecordId = created.json.items[0].record_id
  if (!firstRecordId) {
    throw new Error('Expected top batch item to include record_id')
  }
  const detail = await fetchJson(`${BACKEND_URL}/api/v1/history/${firstRecordId}`)
  if (!detail.ok || detail.json?.data?.record_id !== firstRecordId) {
    throw new Error(`History detail lookup failed for record ${firstRecordId}`)
  }

  const filtered = await fetchJson(`${BACKEND_URL}/api/v1/batches/${batchId}?review_status=pending_review`)
  if (!filtered.ok || filtered.json?.items?.length !== 3) {
    throw new Error(`Expected pending_review filter to return 3 items, got status ${filtered.status}`)
  }

  console.log(
    JSON.stringify(
      {
        pass: true,
        backendUrl: BACKEND_URL,
        batchId,
        total: created.json.job.total_count,
        completed: created.json.job.completed_count,
        topRecordId: firstRecordId,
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
