import { supabase } from './supabase'
import type { ApiErrorShape } from '../types/api'

const configuredApiBase = import.meta.env.VITE_API_BASE_URL?.trim()
export const API_BASE_URL = (
  configuredApiBase || 'http://127.0.0.1:8000/api/v1'
).replace(/\/+$/, '')

function getErrorMessage(payload: ApiErrorShape | null, fallback: string): string {
  if (!payload?.detail) return fallback
  if (typeof payload.detail === 'string') return payload.detail
  if (Array.isArray(payload.detail)) {
    return payload.detail
      .map((item) => item.msg || 'Invalid request')
      .join('; ')
  }
  return payload.detail.message || fallback
}

export class ApiRequestError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  if (!supabase) {
    throw new Error('Supabase is not configured. Check frontend/.env.local.')
  }

  const { data, error: sessionError } = await supabase.auth.getSession()
  if (sessionError) throw new Error(sessionError.message)
  const accessToken = data.session?.access_token
  if (!accessToken) {
    throw new ApiRequestError('Your session has expired. Please sign in again.', 401)
  }

  const headers = new Headers(options.headers)
  headers.set('Authorization', `Bearer ${accessToken}`)
  headers.set('Accept', 'application/json')

  const isFormData = options.body instanceof FormData
  if (options.body && !isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: 'omit',
  })

  if (response.status === 204) return undefined as T

  const responseText = await response.text()
  let payload: unknown = null
  if (responseText) {
    try {
      payload = JSON.parse(responseText)
    } catch {
      payload = null
    }
  }

  if (!response.ok) {
    throw new ApiRequestError(
      getErrorMessage(payload as ApiErrorShape | null, `Request failed (${response.status}).`),
      response.status,
    )
  }

  return payload as T
}

export function jsonBody(value: unknown): string {
  return JSON.stringify(value)
}
