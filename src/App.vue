<script setup lang="ts">
import { computed, ref } from 'vue'
import { ApiError, API_BASE_URL, apiClient } from './lib/api/client'
import type { AnalyzeApiResponse, HistoryItem, JDTemplateItem } from './lib/api/types'

type ViewMode = 'analyze' | 'history' | 'templates'
type AnalyzeTab = 'summary' | 'highlights' | 'risks' | 'questions'

const defaultJD =
  '岗位：数据分析师\n任职要求：3年以上经验，熟悉SQL、数据分析、报表体系。\n加分项：Python、A/B Test。\n学历要求：本科及以上。'
const defaultResume =
  '张三\n本科 统计学\n4年数据分析经验\n技能：SQL, Python, Tableau\n工作经历：负责业务报表与增长分析\n项目：用户留存分析平台'

const activeView = ref<ViewMode>('analyze')
const activeTab = ref<AnalyzeTab>('summary')

const jdText = ref(defaultJD)
const resumeText = ref(defaultResume)
const selectedFile = ref<File | null>(null)
const loading = ref(false)
const errorText = ref('')
const analyzeResult = ref<AnalyzeApiResponse | null>(null)

const historyItems = ref<HistoryItem[]>([])
const historyLoading = ref(false)
const historyError = ref('')
const historyDetailLoadingId = ref<number | null>(null)

const templateItems = ref<JDTemplateItem[]>([])
const templateLoading = ref(false)
const templateError = ref('')

const scoreValue = computed(() => analyzeResult.value?.data?.overall_score ?? null)
const dimensionScores = computed(() => analyzeResult.value?.data?.dimension_scores ?? null)
const analyzeStatus = computed(() => analyzeResult.value?.data?.status ?? 'idle')
const fallbackReason = computed(() => analyzeResult.value?.data?.fallback_reason ?? '')
const fallbackActive = computed(() => analyzeStatus.value === 'scored_fallback')
const modelModeLabel = computed(() => {
  if (analyzeStatus.value === 'scored_model') return '模型增强结果'
  if (analyzeStatus.value === 'scored_fallback') return '规则引擎兜底'
  return '规则引擎结果'
})

function getReadableError(error: unknown): string {
  if (error instanceof ApiError) return `${error.message} (status ${error.status})`
  return error instanceof Error ? error.message : '未知错误'
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectedFile.value = input.files?.[0] ?? null
}

function useExampleData() {
  jdText.value = defaultJD
  resumeText.value = defaultResume
  selectedFile.value = null
  errorText.value = ''
}

function clearAll() {
  jdText.value = ''
  resumeText.value = ''
  selectedFile.value = null
  analyzeResult.value = null
  errorText.value = ''
}

async function runAnalyze() {
  if (!jdText.value.trim()) {
    errorText.value = '请先填写 JD 文本。'
    return
  }
  if (!resumeText.value.trim() && !selectedFile.value) {
    errorText.value = '请填写简历文本或上传简历文件。'
    return
  }

  loading.value = true
  errorText.value = ''
  try {
    if (selectedFile.value) {
      analyzeResult.value = await apiClient.analyzeWithFile(jdText.value.trim(), selectedFile.value)
    } else {
      analyzeResult.value = await apiClient.analyze({
        jd_text: jdText.value.trim(),
        resume_text: resumeText.value.trim(),
      })
    }
    activeTab.value = 'summary'
  } catch (error) {
    errorText.value = getReadableError(error)
  } finally {
    loading.value = false
  }
}

async function loadHistory() {
  historyLoading.value = true
  historyError.value = ''
  try {
    const response = await apiClient.getHistory(50)
    historyItems.value = response.items
  } catch (error) {
    historyError.value = getReadableError(error)
  } finally {
    historyLoading.value = false
  }
}

async function viewHistoryDetail(recordId: number) {
  historyDetailLoadingId.value = recordId
  historyError.value = ''
  try {
    const response = await apiClient.getHistoryDetail(recordId)
    analyzeResult.value = response
    activeTab.value = 'summary'
    activeView.value = 'analyze'
  } catch (error) {
    historyError.value = getReadableError(error)
  } finally {
    historyDetailLoadingId.value = null
  }
}

async function loadTemplates() {
  templateLoading.value = true
  templateError.value = ''
  try {
    const response = await apiClient.getJDTemplates()
    templateItems.value = response.items
  } catch (error) {
    templateError.value = getReadableError(error)
  } finally {
    templateLoading.value = false
  }
}

async function switchView(view: ViewMode) {
  activeView.value = view
  if (view === 'history' && historyItems.value.length === 0 && !historyLoading.value) {
    await loadHistory()
  }
  if (view === 'templates' && templateItems.value.length === 0 && !templateLoading.value) {
    await loadTemplates()
  }
}

function applyTemplate(item: JDTemplateItem) {
  jdText.value = item.jd_text
  selectedFile.value = null
  errorText.value = ''
  activeView.value = 'analyze'
}

function formatTime(value: string): string {
  const parsed = new Date(value.replace(' ', 'T'))
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleString('zh-CN', { hour12: false })
}
</script>

<template>
  <main class="r7-page">
    <section class="hero">
      <div>
        <p class="hero-tag">R7 Demo Workflow</p>
        <h1>面试初筛工作台</h1>
        <p class="hero-desc">分析台、历史记录、岗位模板三视图联动，提升演示和复盘效率。</p>
      </div>
      <p class="api-hint">API Base: <code>{{ API_BASE_URL }}</code></p>
    </section>

    <section class="view-switch">
      <button :class="{ active: activeView === 'analyze' }" @click="switchView('analyze')">分析台</button>
      <button :class="{ active: activeView === 'history' }" @click="switchView('history')">历史记录</button>
      <button :class="{ active: activeView === 'templates' }" @click="switchView('templates')">岗位模板</button>
    </section>

    <section v-if="activeView === 'analyze'" class="layout">
      <aside class="panel input-panel">
        <h2>输入区</h2>
        <label class="field">
          <span>JD 文本</span>
          <textarea v-model="jdText" rows="8" />
        </label>
        <label class="field">
          <span>简历文本（可选）</span>
          <textarea v-model="resumeText" rows="8" placeholder="可直接粘贴简历文本，或使用下方文件上传。" />
        </label>
        <label class="field">
          <span>上传简历文件（txt/docx/pdf）</span>
          <input data-testid="resume-file-input" type="file" accept=".txt,.docx,.pdf" @change="onFileChange" />
          <small v-if="selectedFile">已选择：{{ selectedFile.name }}</small>
        </label>

        <div class="actions">
          <button class="btn ghost" :disabled="loading" @click="useExampleData">示例数据</button>
          <button class="btn ghost" :disabled="loading" @click="clearAll">清空</button>
          <button class="btn primary" :disabled="loading" @click="runAnalyze">
            {{ loading ? '分析中...' : '开始分析' }}
          </button>
        </div>
        <p v-if="errorText" class="error-text">{{ errorText }}</p>
      </aside>

      <section class="panel result-panel">
        <div v-if="fallbackActive" class="fallback-banner">
          <strong>模型调用失败，已自动降级为规则引擎结果。</strong>
          <p v-if="fallbackReason">原因：{{ fallbackReason }}</p>
        </div>

        <div class="overview">
          <div>
            <p class="mini-label">模式</p>
            <p class="mini-value">{{ modelModeLabel }}</p>
          </div>
          <div>
            <p class="mini-label">综合评分</p>
            <p class="score">{{ scoreValue ?? '--' }}</p>
          </div>
          <div>
            <p class="mini-label">Trace ID</p>
            <p class="mini-value mono">{{ analyzeResult?.data?.trace_id ?? '--' }}</p>
          </div>
        </div>

        <div class="dimensions">
          <article>
            <h3>技能</h3>
            <p>{{ dimensionScores?.skills ?? '--' }}</p>
          </article>
          <article>
            <h3>经验</h3>
            <p>{{ dimensionScores?.experience ?? '--' }}</p>
          </article>
          <article>
            <h3>相关性</h3>
            <p>{{ dimensionScores?.relevance ?? '--' }}</p>
          </article>
          <article>
            <h3>学历</h3>
            <p>{{ dimensionScores?.education ?? '--' }}</p>
          </article>
        </div>

        <div class="tabs">
          <button :class="{ active: activeTab === 'summary' }" @click="activeTab = 'summary'">候选人摘要</button>
          <button :class="{ active: activeTab === 'highlights' }" @click="activeTab = 'highlights'">核心亮点</button>
          <button :class="{ active: activeTab === 'risks' }" @click="activeTab = 'risks'">风险点</button>
          <button :class="{ active: activeTab === 'questions' }" @click="activeTab = 'questions'">面试问题</button>
        </div>

        <div class="tab-content">
          <p v-if="!analyzeResult?.data">暂无结果，请先执行分析。</p>
          <p v-else-if="activeTab === 'summary'">{{ analyzeResult.data.candidate_summary || '暂无摘要' }}</p>
          <ul v-else-if="activeTab === 'highlights'">
            <li v-for="(item, index) in analyzeResult.data.highlights" :key="`h-${index}`">{{ item }}</li>
          </ul>
          <ul v-else-if="activeTab === 'risks'">
            <li v-for="(item, index) in analyzeResult.data.risks" :key="`r-${index}`">{{ item }}</li>
          </ul>
          <ul v-else>
            <li v-for="(item, index) in analyzeResult.data.interview_questions" :key="`q-${index}`">{{ item }}</li>
          </ul>
        </div>
      </section>
    </section>

    <section v-else-if="activeView === 'history'" class="panel full-panel">
      <header class="section-head">
        <h2>历史记录</h2>
        <button class="btn ghost mini" :disabled="historyLoading" @click="loadHistory">
          {{ historyLoading ? '刷新中...' : '刷新' }}
        </button>
      </header>
      <p v-if="historyError" class="error-text">{{ historyError }}</p>
      <p v-else-if="historyLoading" class="muted">正在加载历史记录...</p>
      <p v-else-if="historyItems.length === 0" class="muted">暂无历史记录，先去分析台跑一条样例吧。</p>
      <div v-else class="history-list">
        <article v-for="item in historyItems" :key="item.id" class="history-card">
          <p class="history-name">{{ item.candidate_name || '未识别候选人' }}</p>
          <p class="history-role">{{ item.role_title || '未识别岗位' }}</p>
          <p class="history-meta">分析时间：{{ formatTime(item.created_at) }}</p>
          <p class="history-meta">状态：{{ item.status }}</p>
          <p class="history-meta mono" v-if="item.trace_id">Trace：{{ item.trace_id }}</p>
          <p class="history-score">匹配分：{{ item.overall_score ?? '--' }}</p>
          <button
            class="btn ghost mini history-action"
            :disabled="historyDetailLoadingId === item.id"
            @click="viewHistoryDetail(item.id)"
          >
            {{ historyDetailLoadingId === item.id ? '加载中...' : '查看详情' }}
          </button>
        </article>
      </div>
    </section>

    <section v-else class="panel full-panel">
      <header class="section-head">
        <h2>岗位模板</h2>
        <button class="btn ghost mini" :disabled="templateLoading" @click="loadTemplates">
          {{ templateLoading ? '刷新中...' : '刷新' }}
        </button>
      </header>
      <p v-if="templateError" class="error-text">{{ templateError }}</p>
      <p v-else-if="templateLoading" class="muted">正在加载岗位模板...</p>
      <div v-else class="template-grid">
        <article v-for="item in templateItems" :key="item.id" class="template-card">
          <p class="template-name">{{ item.name }}</p>
          <p class="template-title">{{ item.title }}</p>
          <p class="template-desc">{{ item.description || '通用岗位模板' }}</p>
          <div class="template-tags">
            <span v-for="tag in item.tags" :key="`${item.id}-${tag}`">{{ tag }}</span>
          </div>
          <pre class="template-preview">{{ item.jd_text }}</pre>
          <button class="btn primary mini" @click="applyTemplate(item)">一键回填到分析台</button>
        </article>
      </div>
    </section>
  </main>
</template>
