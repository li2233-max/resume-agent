<script setup lang="ts">
import { computed, ref } from 'vue'
import { ApiError, API_BASE_URL, apiClient } from './lib/api/client'
import type { AnalyzeApiResponse, BatchAnalyzeResponse, HistoryItem, JDTemplateItem, WorkflowRunState } from './lib/api/types'

type ViewMode = 'analyze' | 'batch' | 'history' | 'templates'
type AnalyzeTab = 'summary' | 'highlights' | 'risks' | 'questions'

const defaultJD =
  '岗位：大模型应用开发工程师\n任职要求：3年以上后端或 AI 应用开发经验，熟悉 Python、FastAPI、LangChain/LangGraph、RAG、向量数据库与 Prompt 工程。\n加分项：熟悉 DeepSeek/Ollama/OpenAI API，具备模型调用降级、检索增强、Agent 工作流或 Docker 部署经验。\n学历要求：本科及以上，计算机、软件工程、人工智能相关专业优先。'
const defaultResume =
  '林舟\n本科 软件工程\n4年 Python 后端与 AI 应用开发经验\n技能：Python, FastAPI, LangGraph, LangChain, RAG, Milvus, Docker, DeepSeek API\n工作经历：负责企业知识库问答、简历筛选 Agent 与模型调用网关开发\n项目：基于 LangGraph 的招聘初筛工作流，支持规则评分、模型增强、失败降级与历史回看'
const defaultBatchResumes =
  '林舟\n本科 软件工程\n4年 Python 后端与 AI 应用开发经验\n技能：Python, FastAPI, LangGraph, RAG, Docker, DeepSeek API\n项目：招聘初筛 Agent\n---\n周宁\n本科 计算机科学\n3年后端开发经验\n技能：Python, FastAPI, MySQL, Docker\n项目：企业数据服务平台\n---\n陈可\n硕士 人工智能\n5年 AI 应用开发经验\n技能：Python, LangGraph, RAG, Milvus, Ollama, DeepSeek API\n项目：企业知识库 Agent 与模型评测平台'

const activeView = ref<ViewMode>('analyze')
const activeTab = ref<AnalyzeTab>('summary')

const jdText = ref(defaultJD)
const resumeText = ref(defaultResume)
const selectedFile = ref<File | null>(null)
const loading = ref(false)
const errorText = ref('')
const analyzeResult = ref<AnalyzeApiResponse | null>(null)
const runState = ref<WorkflowRunState | null>(null)
const runStateLoading = ref(false)
const rerunLoading = ref(false)
const reviewLoading = ref(false)
const reviewerName = ref('HR Reviewer')
const reviewNote = ref('')

const historyItems = ref<HistoryItem[]>([])
const historyLoading = ref(false)
const historyError = ref('')
const historyDetailLoadingId = ref<number | null>(null)

const templateItems = ref<JDTemplateItem[]>([])
const templateLoading = ref(false)
const templateError = ref('')

const batchJDText = ref(defaultJD)
const batchResumeText = ref(defaultBatchResumes)
const batchResult = ref<BatchAnalyzeResponse | null>(null)
const batchLoading = ref(false)
const batchError = ref('')
const batchSortBy = ref('score_desc')
const batchReviewFilter = ref('')

const scoreValue = computed(() => analyzeResult.value?.data?.overall_score ?? null)
const recordId = computed(() => analyzeResult.value?.data?.record_id ?? null)
const traceId = computed(() => analyzeResult.value?.data?.trace_id ?? '')
const reviewStatus = computed(() => analyzeResult.value?.data?.review_status ?? 'pending_review')
const dimensionScores = computed(() => analyzeResult.value?.data?.dimension_scores ?? null)
const analyzeStatus = computed(() => analyzeResult.value?.data?.status ?? 'idle')
const fallbackReason = computed(() => analyzeResult.value?.data?.fallback_reason ?? '')
const failureType = computed(() => analyzeResult.value?.data?.failure_type ?? '')
const retryCount = computed(() => analyzeResult.value?.data?.retry_count ?? 0)
const routedTo = computed(() => analyzeResult.value?.data?.routed_to ?? '')
const workflowName = computed(() => analyzeResult.value?.data?.workflow_name ?? '')
const workflowSteps = computed(() => analyzeResult.value?.data?.workflow_steps ?? [])
const workflowPhases = computed(() => analyzeResult.value?.data?.workflow_phases ?? [])
const workflowDisplayName = computed(() => (workflowName.value ? 'LangGraph 简历初筛工作流' : '等待执行'))
const workflowStepLabels: Record<string, string> = {
  parse_resume: '解析简历',
  parse_jd: '解析JD',
  score_candidate: '匹配评分',
  generate_report: '生成报告',
  enhance_with_model: '模型增强',
  fallback_to_rules: '规则兜底',
  finalize_response: '结果收口',
}
const workflowStatusLabels: Record<string, string> = {
  completed: '已完成',
  pending: '待执行',
  degraded: '已降级',
  skipped: '已跳过',
}
const workflowPhaseLabels: Record<string, string> = {
  input_validation: '输入校验',
  parse_normalize: '解析标准化',
  rule_analysis: '规则分析',
  model_enhancement: '模型增强',
  finalization: '结果收口',
}
const failureTypeLabels: Record<string, string> = {
  unsupported_provider: '不支持的模型供应商',
  configuration_error: '模型配置错误',
  temporary_network_failure: '临时网络失败',
  model_output_invalid: '模型输出格式异常',
  model_failure: '模型调用失败',
}
const routeLabels: Record<string, string> = {
  finalize_response: '结果收口',
  fallback_to_rules: '规则引擎兜底',
}
const reviewStatusLabels: Record<string, string> = {
  pending_review: '待人工审核',
  approved: '审核通过',
  rejected: '审核驳回',
  needs_edit: '需要补充修改',
}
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
  runState.value = null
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
    await loadRunState()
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
    await loadRunState()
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

function formatWorkflowStep(step: string): string {
  return workflowStepLabels[step] ?? step
}

function formatWorkflowStatus(status: string): string {
  return workflowStatusLabels[status] ?? status
}

function formatWorkflowPhase(phase: string | null | undefined): string {
  if (!phase) return '无'
  return workflowPhaseLabels[phase] ?? phase
}

function formatFailureType(type: string | null | undefined): string {
  if (!type) return '无'
  return failureTypeLabels[type] ?? type
}

function formatRoute(route: string | null | undefined): string {
  if (!route) return '结果收口'
  return routeLabels[route] ?? route
}

function formatReviewStatus(status: string | null | undefined): string {
  if (!status) return reviewStatusLabels.pending_review
  return reviewStatusLabels[status] ?? status
}

async function loadRunState() {
  if (!traceId.value) return
  runStateLoading.value = true
  try {
    const response = await apiClient.getWorkflowRun(traceId.value)
    runState.value = response.run
  } catch (error) {
    runState.value = null
    if (!(error instanceof ApiError && error.status === 404)) {
      errorText.value = getReadableError(error)
    }
  } finally {
    runStateLoading.value = false
  }
}

function parseBatchResumes() {
  return batchResumeText.value
    .split(/\n---+\n/g)
    .map((text) => text.trim())
    .filter(Boolean)
    .map((resumeText) => {
      const [firstLine] = resumeText.split('\n').map((line) => line.trim()).filter(Boolean)
      return {
        candidate_name: firstLine || null,
        resume_text: resumeText,
      }
    })
}

async function runBatchAnalyze() {
  const resumes = parseBatchResumes()
  if (!batchJDText.value.trim()) {
    batchError.value = '请先填写批量筛选 JD。'
    return
  }
  if (resumes.length === 0) {
    batchError.value = '请至少填写一份简历，并用 --- 分隔多份简历。'
    return
  }

  batchLoading.value = true
  batchError.value = ''
  try {
    batchResult.value = await apiClient.createBatch({
      jd_text: batchJDText.value.trim(),
      resumes,
    })
  } catch (error) {
    batchError.value = getReadableError(error)
  } finally {
    batchLoading.value = false
  }
}

async function refreshBatch() {
  if (!batchResult.value?.job.batch_id) return
  batchLoading.value = true
  batchError.value = ''
  try {
    batchResult.value = await apiClient.getBatch(batchResult.value.job.batch_id, {
      sort_by: batchSortBy.value,
      review_status: batchReviewFilter.value || undefined,
    })
  } catch (error) {
    batchError.value = getReadableError(error)
  } finally {
    batchLoading.value = false
  }
}

async function viewBatchItemDetail(recordId: number | null | undefined) {
  if (!recordId) return
  await viewHistoryDetail(recordId)
}

async function rerunCurrentWorkflow() {
  if (!traceId.value) return
  rerunLoading.value = true
  errorText.value = ''
  try {
    analyzeResult.value = await apiClient.rerunWorkflow(traceId.value)
    await loadRunState()
    activeTab.value = 'summary'
  } catch (error) {
    errorText.value = getReadableError(error)
  } finally {
    rerunLoading.value = false
  }
}

async function updateReviewStatus(status: string) {
  if (!recordId.value) return
  reviewLoading.value = true
  errorText.value = ''
  try {
    analyzeResult.value = await apiClient.updateReview(recordId.value, {
      review_status: status,
      reviewer: reviewerName.value,
      review_note: reviewNote.value,
    })
    if (historyItems.value.length > 0) {
      await loadHistory()
    }
  } catch (error) {
    errorText.value = getReadableError(error)
  } finally {
    reviewLoading.value = false
  }
}
</script>

<template>
  <main class="r7-page">
    <section class="hero">
      <div>
        <p class="hero-tag">R11 LangGraph Routing</p>
        <h1>面试初筛工作台</h1>
        <p class="hero-desc">LangGraph 编排主分析链路，保留规则评分与模型增强，并将工作流步骤直观暴露给业务侧。</p>
      </div>
      <p class="api-hint">API Base: <code>{{ API_BASE_URL }}</code></p>
    </section>

    <section class="view-switch">
      <button :class="{ active: activeView === 'analyze' }" @click="switchView('analyze')">分析台</button>
      <button :class="{ active: activeView === 'batch' }" @click="switchView('batch')">批量筛选</button>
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
          <div class="route-meta">
            <span>失败类型：{{ formatFailureType(failureType) }}</span>
            <span>重试次数：{{ retryCount }}</span>
            <span>最终路由：{{ formatRoute(routedTo) }}</span>
          </div>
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
            <p class="mini-value mono">{{ traceId || '--' }}</p>
          </div>
        </div>

        <div v-if="traceId" class="run-state-panel">
          <div>
            <p class="mini-label">运行状态</p>
            <p class="run-state-title">{{ runState?.checkpoint || '待查询' }}</p>
          </div>
          <div class="run-state-meta">
            <span>节点：{{ formatWorkflowStep(runState?.current_node || '') }}</span>
            <span>阶段：{{ formatWorkflowPhase(runState?.current_phase) }}</span>
            <span>重试：{{ runState?.retry_count ?? 0 }} 次</span>
          </div>
          <div class="run-state-actions">
            <button class="btn ghost mini" :disabled="runStateLoading || rerunLoading" @click="loadRunState">
              {{ runStateLoading ? '查询中...' : '查询状态' }}
            </button>
            <button class="btn primary mini" :disabled="runStateLoading || rerunLoading" @click="rerunCurrentWorkflow">
              {{ rerunLoading ? '重跑中...' : '重跑本次' }}
            </button>
          </div>
        </div>

        <div v-if="recordId" class="review-panel">
          <div class="review-head">
            <div>
              <p class="mini-label">人工审核</p>
              <p class="review-title">{{ formatReviewStatus(reviewStatus) }}</p>
            </div>
            <span class="review-badge">{{ formatReviewStatus(reviewStatus) }}</span>
          </div>
          <div class="review-fields">
            <label>
              <span>审核人</span>
              <input v-model="reviewerName" type="text" placeholder="HR Reviewer" />
            </label>
            <label>
              <span>审核备注</span>
              <textarea v-model="reviewNote" rows="2" placeholder="例如：建议进入一面，重点追问项目深度。"></textarea>
            </label>
          </div>
          <p v-if="analyzeResult?.data?.review_note" class="review-note">
            最近备注：{{ analyzeResult.data.review_note }}
          </p>
          <div class="review-actions">
            <button class="btn primary mini" :disabled="reviewLoading" @click="updateReviewStatus('approved')">
              {{ reviewLoading ? '提交中...' : '通过' }}
            </button>
            <button class="btn ghost mini" :disabled="reviewLoading" @click="updateReviewStatus('needs_edit')">
              需修改
            </button>
            <button class="btn danger mini" :disabled="reviewLoading" @click="updateReviewStatus('rejected')">
              驳回
            </button>
          </div>
        </div>

        <div class="workflow-panel">
          <div class="workflow-head">
            <div>
              <p class="mini-label">Workflow</p>
              <p class="workflow-name">{{ workflowDisplayName }}</p>
            </div>
            <p class="workflow-count">{{ workflowSteps.length ? `${workflowSteps.length} 步` : '0 步' }}</p>
          </div>
          <div class="workflow-steps">
            <span v-for="step in workflowSteps" :key="step">{{ formatWorkflowStep(step) }}</span>
            <p v-if="!workflowSteps.length" class="workflow-empty">执行后会显示 LangGraph 节点路径。</p>
          </div>
          <div v-if="workflowPhases.length" class="phase-timeline">
            <article
              v-for="(phase, index) in workflowPhases"
              :key="phase.key"
              class="phase-item"
              :class="`phase-${phase.status}`"
              :style="{ '--phase-index': index }"
            >
              <div class="phase-marker">{{ index + 1 }}</div>
              <div>
                <div class="phase-title-row">
                  <p class="phase-name">{{ phase.name }}</p>
                  <span class="phase-status">{{ formatWorkflowStatus(phase.status) }}</span>
                </div>
                <p class="phase-summary">{{ phase.summary }}</p>
                <p v-if="phase.error" class="phase-error">{{ phase.error }}</p>
                <div v-if="phase.failure_type || phase.retry_count || phase.status === 'degraded'" class="phase-route">
                  <span>失败类型：{{ formatFailureType(phase.failure_type) }}</span>
                  <span>重试：{{ phase.retry_count ?? 0 }} 次</span>
                  <span>路由：{{ formatRoute(phase.routed_to) }}</span>
                </div>
              </div>
            </article>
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

    <section v-else-if="activeView === 'batch'" class="layout">
      <aside class="panel input-panel">
        <h2>批量筛选</h2>
        <p class="muted">一份 JD 对多份简历，使用 <code>---</code> 分隔候选人。</p>
        <label class="field">
          <span>批量 JD 文本</span>
          <textarea v-model="batchJDText" rows="7" />
        </label>
        <label class="field">
          <span>多份简历文本</span>
          <textarea v-model="batchResumeText" rows="14" placeholder="每份简历之间用 --- 单独一行分隔。" />
        </label>
        <div class="actions batch-actions">
          <button class="btn ghost" :disabled="batchLoading" @click="batchResumeText = defaultBatchResumes">
            批量示例
          </button>
          <button class="btn ghost" :disabled="batchLoading" @click="batchResumeText = ''">清空简历</button>
          <button class="btn primary" :disabled="batchLoading" @click="runBatchAnalyze">
            {{ batchLoading ? '筛选中...' : '开始批量筛选' }}
          </button>
        </div>
        <p v-if="batchError" class="error-text">{{ batchError }}</p>
      </aside>

      <section class="panel result-panel">
        <header class="section-head">
          <h2>批任务结果</h2>
          <button class="btn ghost mini" :disabled="batchLoading || !batchResult" @click="refreshBatch">
            {{ batchLoading ? '刷新中...' : '刷新排序/筛选' }}
          </button>
        </header>

        <div v-if="batchResult" class="batch-summary">
          <article>
            <p class="mini-label">Batch ID</p>
            <p class="mini-value mono">{{ batchResult.job.batch_id }}</p>
          </article>
          <article>
            <p class="mini-label">任务状态</p>
            <p class="batch-metric">{{ batchResult.job.status }}</p>
          </article>
          <article>
            <p class="mini-label">完成 / 总数</p>
            <p class="batch-metric">{{ batchResult.job.completed_count }} / {{ batchResult.job.total_count }}</p>
          </article>
          <article>
            <p class="mini-label">失败</p>
            <p class="batch-metric danger-text">{{ batchResult.job.failed_count }}</p>
          </article>
        </div>

        <div class="batch-toolbar">
          <label>
            <span>排序</span>
            <select v-model="batchSortBy" @change="refreshBatch">
              <option value="score_desc">分数从高到低</option>
              <option value="score_asc">分数从低到高</option>
              <option value="created_asc">原始顺序</option>
              <option value="created_desc">倒序</option>
            </select>
          </label>
          <label>
            <span>审核状态</span>
            <select v-model="batchReviewFilter" @change="refreshBatch">
              <option value="">全部</option>
              <option value="pending_review">待人工审核</option>
              <option value="approved">审核通过</option>
              <option value="rejected">审核驳回</option>
              <option value="needs_edit">需要补充修改</option>
            </select>
          </label>
        </div>

        <p v-if="!batchResult" class="muted">提交批量筛选后，这里会显示候选人排名、失败项和详情入口。</p>
        <div v-else class="batch-list">
          <article v-for="item in batchResult.items" :key="item.id" class="batch-card" :class="`batch-${item.status}`">
            <div>
              <p class="history-name">#{{ item.item_index }} {{ item.candidate_name || '未识别候选人' }}</p>
              <p class="history-meta">状态：{{ item.status }}</p>
              <p class="history-meta">审核：{{ formatReviewStatus(item.review_status) }}</p>
              <p v-if="item.error_message" class="error-text">失败原因：{{ item.error_message }}</p>
            </div>
            <div class="batch-score-box">
              <p class="mini-label">匹配分</p>
              <p class="history-score">{{ item.overall_score ?? '--' }}</p>
              <button
                class="btn ghost mini"
                :disabled="!item.record_id || historyDetailLoadingId === item.record_id"
                @click="viewBatchItemDetail(item.record_id)"
              >
                {{ historyDetailLoadingId === item.record_id ? '加载中...' : '查看详情' }}
              </button>
            </div>
          </article>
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
          <p class="history-meta">审核：{{ formatReviewStatus(item.review_status) }}</p>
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
