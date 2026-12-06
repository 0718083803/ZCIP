export const API = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

export interface ClusterMembership {
  id: string
  problem_id: string
  similarity_score: number
  match_reason: string
  review_status: string
  created_at: string
}

export interface Cluster {
  id: string
  title: string
  core_problem: string
  description: string
  category: string
  status: string
  verification_status: string
  created_at: string
  updated_at: string
  member_count: number
  provinces: string[]
  districts: string[]
  common_themes: string[]
  memberships: ClusterMembership[]
}

export interface Paginated<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface ClusterProblem {
  id: string
  title: string
  description: string
  province: string
  district: string
  province_name?: string
  district_name?: string
  community?: string
  sector: string
  is_demo: boolean
  status: string
  verification_status: string
  created_at: string
}

function errorMessage(status: number, body: string): string {
  try {
    const parsed = JSON.parse(body) as { detail?: string }
    if (parsed.detail) return parsed.detail
  } catch {
    // Use the status-based fallback below for non-JSON responses.
  }
  if (status === 403) return 'The administrative key was rejected.'
  if (status === 404) return 'The requested resource was not found.'
  if (status === 409) return 'This submission is already assigned to the cluster.'
  if (status === 422) return 'The request contains invalid information.'
  if (status === 503) return 'Administrative authentication is not configured.'
  return `Request failed (${status}).`
}

export async function clusterApi<T>(
  path: string,
  options: RequestInit = {},
  adminKey?: string,
): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Content-Type', 'application/json')
  if (adminKey) headers.set('X-Admin-Key', adminKey)

  const response = await fetch(`${API}${path}`, { ...options, headers })
  const body = await response.text()
  if (!response.ok) throw new Error(errorMessage(response.status, body))
  return body ? JSON.parse(body) as T : ({} as T)
}

export function unwrapPaginated<T>(value: T[] | Paginated<T>): Paginated<T> {
  if (Array.isArray(value)) {
    return { items: value, total: value.length, limit: value.length, offset: 0 }
  }
  return value
}
