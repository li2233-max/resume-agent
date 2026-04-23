import { chromium, request } from 'playwright'

const FRONTEND_URL = process.env.FRONTEND_URL || 'http://127.0.0.1:5173'
const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000'

async function assertBackend() {
  const api = await request.newContext()
  const health = await api.get(`${BACKEND_URL}/health`)
  if (!health.ok()) throw new Error(`Backend health failed: ${health.status()}`)

  const templates = await api.get(`${BACKEND_URL}/api/v1/jd/templates`)
  if (!templates.ok()) throw new Error(`Template API failed: ${templates.status()}`)
  const templateJson = await templates.json()
  if (!Array.isArray(templateJson.items) || templateJson.items.length < 4) {
    throw new Error('Template API result invalid')
  }
  await api.dispose()
}

async function runUiTest() {
  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext()
  const page = await context.newPage()

  try {
    await page.goto(FRONTEND_URL, { waitUntil: 'domcontentloaded', timeout: 30_000 })
    await page.getByRole('heading', { name: /面试初筛/ }).waitFor({ timeout: 10_000 })

    await page.getByRole('button', { name: '岗位模板' }).click()
    await page.getByText('数据分析师').first().waitFor({ timeout: 10_000 })
    await page
      .locator('.template-card', { hasText: '数据分析师' })
      .getByRole('button', { name: '一键回填到分析台' })
      .click()

    await page.getByRole('button', { name: '开始分析' }).waitFor({ timeout: 10_000 })
    const jdText = await page.locator('textarea').nth(0).inputValue()
    if (!jdText.includes('数据分析师')) {
      throw new Error('Template apply did not update JD textarea')
    }

    const [analyzeResp] = await Promise.all([
      page.waitForResponse((resp) => resp.url().includes('/api/v1/analyze') && resp.ok(), { timeout: 20_000 }),
      page.getByRole('button', { name: '开始分析' }).click(),
    ])
    if (!analyzeResp.ok()) throw new Error(`Analyze failed: ${analyzeResp.status()}`)

    await page.getByRole('button', { name: '历史记录' }).click()
    await page.getByText('匹配分').first().waitFor({ timeout: 12_000 })

    const cardCount = await page.locator('.history-card').count()
    if (cardCount < 1) throw new Error('History list is empty on R7 page')

    await page.locator('.history-card .history-action').first().click()
    await page.getByRole('button', { name: '分析台' }).waitFor({ timeout: 10_000 })
    await page.getByText('综合评分', { exact: true }).waitFor({ timeout: 10_000 })
    const scoreText = await page.locator('.score').innerText()
    if (!scoreText || scoreText.trim() === '--') {
      throw new Error('History detail did not restore analysis result')
    }

    console.log(
      JSON.stringify(
        {
          pass: true,
          frontendUrl: FRONTEND_URL,
          backendUrl: BACKEND_URL,
          historyCards: cardCount,
          restoredScore: scoreText,
        },
        null,
        2
      )
    )
  } finally {
    await context.close()
    await browser.close()
  }
}

async function main() {
  await assertBackend()
  await runUiTest()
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
