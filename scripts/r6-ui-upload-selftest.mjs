import fs from 'node:fs/promises'
import path from 'node:path'
import { chromium, request } from 'playwright'

const FRONTEND_URL = process.env.FRONTEND_URL || 'http://127.0.0.1:5173'
const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000'
const TMP_DIR = path.resolve('tmp')
const UPLOAD_PATH = path.join(TMP_DIR, 'r6-upload-resume.txt')

async function assertHealth() {
  const api = await request.newContext()
  const health = await api.get(`${BACKEND_URL}/health`)
  if (!health.ok()) {
    throw new Error(`Backend health check failed: ${health.status()}`)
  }
  await api.dispose()
}

async function ensureUploadFixture() {
  await fs.mkdir(TMP_DIR, { recursive: true })
  const text = [
    '李四',
    '本科 计算机科学',
    '5年数据分析经验',
    '技能：SQL, Python, A/B Test',
    '项目：转化漏斗分析与报表体系搭建',
  ].join('\n')
  await fs.writeFile(UPLOAD_PATH, text, 'utf8')
}

async function runUploadFlow() {
  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext()
  const page = await context.newPage()

  try {
    await page.goto(FRONTEND_URL, { waitUntil: 'domcontentloaded', timeout: 30_000 })
    await page.getByRole('heading', { name: /面试初筛/ }).waitFor({ timeout: 10_000 })
    await page.getByRole('button', { name: '清空' }).click()

    await page.locator('textarea').nth(0).fill(
      '岗位：数据分析师\n任职要求：3年以上经验，熟悉SQL、报表体系。\n加分项：Python、A/B Test。\n学历要求：本科及以上。'
    )
    await page.locator('input[data-testid="resume-file-input"]').setInputFiles(UPLOAD_PATH)
    await page.getByText('已选择：r6-upload-resume.txt').waitFor({ timeout: 8_000 })

    const [analyzeFileResp] = await Promise.all([
      page.waitForResponse(
        (resp) => resp.url().includes('/api/v1/analyze-file') && resp.request().method() === 'POST',
        { timeout: 20_000 }
      ),
      page.getByRole('button', { name: '开始分析' }).click(),
    ])

    if (!analyzeFileResp.ok()) {
      throw new Error(`Analyze-file response failed: ${analyzeFileResp.status()}`)
    }

    await page.waitForFunction(() => {
      const el = document.querySelector('.score')
      return !!el && !!el.textContent && el.textContent.trim() !== '--'
    })

    const scoreText = await page.locator('.score').innerText()
    const score = Number.parseInt(scoreText, 10)
    if (!Number.isFinite(score) || score < 0 || score > 100) {
      throw new Error(`Invalid score from upload flow: ${scoreText}`)
    }

    console.log(
      JSON.stringify(
        {
          pass: true,
          frontendUrl: FRONTEND_URL,
          backendUrl: BACKEND_URL,
          uploadFile: path.basename(UPLOAD_PATH),
          score,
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
  await assertHealth()
  await ensureUploadFixture()
  await runUploadFlow()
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
