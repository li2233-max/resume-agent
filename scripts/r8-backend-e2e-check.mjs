const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000'

async function requestJson(path, init) {
  const resp = await fetch(`${BACKEND_URL}${path}`, init)
  const json = await resp.json().catch(() => null)
  return { ok: resp.ok, status: resp.status, json }
}

async function main() {
  const health = await requestJson('/health')
  if (!health.ok || health.json?.status !== 'ok') {
    throw new Error(`Health check failed: ${health.status}`)
  }

  const templates = await requestJson('/api/v1/jd/templates')
  if (!templates.ok || !Array.isArray(templates.json?.items) || templates.json.items.length < 4) {
    throw new Error(`Template check failed: ${templates.status}`)
  }

  const analyze = await requestJson('/api/v1/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      jd_text: '岗位：数据分析师\n任职要求：3年以上经验，熟悉SQL、数据分析、报表体系。',
      resume_text: '张三\n本科 统计学\n4年数据分析经验\n技能：SQL, Python, Tableau',
    }),
  })
  if (!analyze.ok || !analyze.json?.data?.trace_id) {
    throw new Error(`Analyze check failed: ${analyze.status}`)
  }

  const history = await requestJson('/api/v1/history?limit=1')
  if (!history.ok || !Array.isArray(history.json?.items) || history.json.items.length < 1) {
    throw new Error(`History check failed: ${history.status}`)
  }
  const recordId = history.json.items[0].id

  const detail = await requestJson(`/api/v1/history/${recordId}`)
  if (!detail.ok || !detail.json?.data?.trace_id) {
    throw new Error(`History detail check failed: ${detail.status}`)
  }

  console.log(
    JSON.stringify(
      {
        pass: true,
        backendUrl: BACKEND_URL,
        templateCount: templates.json.items.length,
        status: analyze.json.data.status,
        traceId: analyze.json.data.trace_id,
        historyRecordId: recordId,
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
