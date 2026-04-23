import type {
  AnalyzeApiResponse,
  AnalyzeRequest,
  HealthResponse,
  JDParseApiResponse,
  HistoryResponse,
  ResumeParseApiResponse,
  JDTemplateResponse,
} from './types'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'

class ApiError extends Error {
  status: number
  details: unknown

  constructor(message: string, status: number, details: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const message = (data as { detail?: { message?: string } } | null)?.detail?.message
    throw new ApiError(message ?? `Request failed with status ${response.status}`, response.status, data)
  }

  return data as T
}

export const apiClient = {
  getHealth() {
    return request<HealthResponse>('/health')
  },

  analyze(payload: AnalyzeRequest) {
    return request<AnalyzeApiResponse>('/api/v1/analyze', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async analyzeWithFile(jdText: string, file: File) {
    const form = new FormData()
    form.append('jd_text', jdText)
    form.append('file', file)

    const response = await fetch(`${API_BASE_URL}/api/v1/analyze-file`, {
      method: 'POST',
      body: form,
    })
    const data = await response.json().catch(() => null)
    if (!response.ok) {
      const message = (data as { detail?: { message?: string } } | null)?.detail?.message
      throw new ApiError(message ?? `Request failed with status ${response.status}`, response.status, data)
    }
    return data as AnalyzeApiResponse
  },

  getHistory(limit = 20) {
    return request<HistoryResponse>(`/api/v1/history?limit=${limit}`)
  },

  getHistoryDetail(recordId: number) {
    return request<AnalyzeApiResponse>(`/api/v1/history/${recordId}`)
  },

  getJDTemplates() {
    return request<JDTemplateResponse>('/api/v1/jd/templates')
  },

  parseResumeText(resumeText: string) {
    return request<ResumeParseApiResponse>('/api/v1/resume/parse', {
      method: 'POST',
      body: JSON.stringify({ resume_text: resumeText }),
    })
  },

  parseJDText(jdText: string) {
    return request<JDParseApiResponse>('/api/v1/jd/parse', {
      method: 'POST',
      body: JSON.stringify({ jd_text: jdText }),
    })
  },
}

export { ApiError, API_BASE_URL }
