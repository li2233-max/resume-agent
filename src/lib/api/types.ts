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

export interface AnalyzeResponseData {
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
  trace_id?: string | null
  created_at: string
}

export interface HistoryResponse {
  items: HistoryItem[]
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
