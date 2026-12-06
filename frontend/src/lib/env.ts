function resolveApiUrl(): string {
  const raw = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, '')
  if (raw) {
    return raw
  }
  if (import.meta.env.PROD) {
    throw new Error(
      'VITE_API_URL is required in production builds (e.g. https://remit-api.onrender.com/api/v1).'
    )
  }
  return 'http://localhost:8000/api/v1'
}

export const API_BASE_URL = resolveApiUrl()

