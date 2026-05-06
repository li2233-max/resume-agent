import { chromium, request } from 'playwright'

const FRONTEND_URL = process.env.FRONTEND_URL || 'http://127.0.0.1:5173'
const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000'

async function assertHealth() {
  const api = await request.newContext()
  const health = await api.get(`${BACKEND_URL}/health`)
  if (!health.ok()) {
    throw new Error(`Backend health check failed: ${health.status()}`)
  }
  const healthJson = await health.json()
  if (healthJson.status !== 'ok') {
    throw new Error(`Backend unhealthy payload: ${JSON.stringify(healthJson)}`)
  }
  await api.dispose()
}

async function runUiFlow() {
  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext()
  const page = await context.newPage()
  const artifactPath = 'tmp/r6-ui-selftest-failure.png'

  try {
    await page.goto(FRONTEND_URL, { waitUntil: 'domcontentloaded', timeout: 30_000 })
    await page.getByRole('heading', { name: /面试初筛/ }).waitFor({ timeout: 10_000 })

    await page.locator('textarea').nth(0).fill('岗位: 数据分析师\n任职要求: SQL, 数据分析, 报表\n3年以上\n本科及以上')
    await page.locator('textarea').nth(1).fill('张三\n本科\n4年数据分析经验\n技能: SQL, Python, Tableau\n项目: 报表分析平台')

    const responsePromise = page.waitForResponse(
      (resp) =>
        resp.url().includes('/api/v1/analyze') || resp.url().includes('/api/v1/analyze-file'),
      { timeout: 20_000 }
    )
    await page.getByRole('button', { name: '开始分析' }).click()
    await responsePromise

    await page.waitForFunction(() => {
      const el = document.querySelector('.score')
      return !!el && !!el.textContent && el.textContent.trim() !== '--'
    })

    const scoreValue = await page.locator('.score').innerText()
    const score = Number.parseInt(scoreValue, 10)
    if (!Number.isFinite(score) || score < 0 || score > 100) {
      throw new Error(`Invalid score value: ${scoreValue}`)
    }

    await page.getByText('LangGraph 简历初筛工作流').waitFor({ timeout: 10_000 })
    const workflowChipCount = await page.locator('.workflow-steps span').count()
    if (workflowChipCount < 5) {
      throw new Error(`Workflow chip count too small: ${workflowChipCount}`)
    }
    await page.getByText('运行状态').waitFor({ timeout: 10_000 })
    const phaseCount = await page.locator('.phase-item').count()
    if (phaseCount < 5) {
      throw new Error(`Workflow phase count too small: ${phaseCount}`)
    }

    await page.getByRole('button', { name: '风险点' }).click()
    const risksCount = await page.locator('.tab-content li').count()
    if (risksCount < 1) {
      throw new Error('Risk tab has no items')
    }

    await page.getByRole('button', { name: '清空' }).click()
    await page.getByRole('button', { name: '开始分析' }).click()
    await page.getByText('请先填写 JD 文本。').waitFor({ timeout: 8_000 })

    console.log(
      JSON.stringify(
        {
          pass: true,
          frontendUrl: FRONTEND_URL,
          backendUrl: BACKEND_URL,
          score,
          workflowChipCount,
          phaseCount,
          risksCount,
        },
        null,
        2
      )
    )
  } finally {
    try {
      await page.screenshot({ path: artifactPath, fullPage: true })
    } catch {
      // ignore screenshot failures during cleanup
    }
    await context.close()
    await browser.close()
  }
}

async function main() {
  await assertHealth()
  await runUiFlow()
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
