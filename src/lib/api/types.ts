export type ErrorCode = 'VALIDATION_ERROR' | 'NOT_IMPLEMENTED' | 'INTERNAL_ERROR'

export interface ErrorPayload {
  code: ErrorCode
  message: string
  details?: Record<string, unknown>
  request_id?: string | null
}

export interface AnalyzeRequest {
  jd_text: string
  resume_text?: string | null
}

export interface DimensionScores {
  skills?: number | null
  experience?: number | null
  relevance?: number | null
  education?: number | null
}

export interface WorkflowPhase {
  key: string
  name: string
  status: string
  steps: string[]
  summary?: string | null
  error?: string | null
  failure_type?: string | null
  retry_count?: number
  routed_to?: string | null
}

export interface AnalyzeResponseData {
  record_id?: number | null
  candidate_summary?: string | null
  overall_score?: number | null
  dimension_scores: DimensionScores
  highlights: string[]
  risks: string[]
  interview_questions: string[]
  status: string
  model_used?: boolean
  model_provider?: string | null
  fallback_reason?: string | null
  failure_type?: string | null
  retry_count?: number
  routed_to?: string | null
  workflow_name?: string | null
  workflow_steps?: string[]
  workflow_phases?: WorkflowPhase[]
  review_status?: string
  reviewer?: string | null
  review_note?: string | null
  reviewed_at?: string | null
  trace_id: string
}

export interface AnalyzeApiResponse {
  success: boolean
  data?: AnalyzeResponseData
  error?: ErrorPayload
}

export interface HealthResponse {
  status: string
  service: string
  env: string
  timestamp: string
}

export interface HistoryItem {
  id: number
  candidate_name?: string | null
  role_title?: string | null
  overall_score?: number | null
  status: string
  review_status?: string
  reviewer?: string | null
  review_note?: string | null
  reviewed_at?: string | null
  trace_id?: string | null
  created_at: string
}

export interface HistoryResponse {
  items: HistoryItem[]
}

export interface WorkflowRunState {
  trace_id: string
  source_trace_id?: string | null
  status: string
  current_node?: string | null
  current_phase?: string | null
  checkpoint: string
  retry_count: number
  last_error?: string | null
  created_at: string
  updated_at: string
}

export interface WorkflowRunStateResponse {
  run: WorkflowRunState
}

export interface BatchResumeInput {
  candidate_name?: string | null
  resume_text: string
}

export interface BatchAnalyzeRequest {
  jd_text: string
  resumes: BatchResumeInput[]
}

export interface BatchItem {
  id: number
  batch_id: string
  item_index: number
  candidate_name?: string | null
  record_id?: number | null
  trace_id?: string | null
  overall_score?: number | null
  review_status: string
  status: string
  error_message?: string | null
  created_at: string
  updated_at: string
}

export interface BatchJob {
  batch_id: string
  status: string
  total_count: number
  completed_count: number
  failed_count: number
  created_at: string
  updated_at: string
}

export interface BatchAnalyzeResponse {
  job: BatchJob
  items: BatchItem[]
}

export interface JDTemplateItem {
  id: string
  name: string
  title: string
  jd_text: string
  tags: string[]
  description?: string | null
}

export interface JDTemplateResponse {
  items: JDTemplateItem[]
}

export interface ResumeData {
  name?: string | null
  education: string[]
  years_of_experience?: number | null
  skills: string[]
  work_experience: string[]
  projects: string[]
}

export interface ResumeParseResponseData {
  data: ResumeData
  source_type: string
}

export interface ResumeParseApiResponse {
  success: boolean
  data?: ResumeParseResponseData
  error?: ErrorPayload
}

export interface JDData {
  title?: string | null
  must_have: string[]
  nice_to_have: string[]
  experience_requirement?: string | null
  education_requirement?: string | null
  role_type?: string | null
}

export interface JDParseResponseData {
  data: JDData
}

export interface JDParseApiResponse {
  success: boolean
  data?: JDParseResponseData
  error?: ErrorPayload
}
