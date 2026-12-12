const configuredApi = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'
const API = /^https?:\/\//i.test(configuredApi) ? configuredApi : `https://${configuredApi}`

export async function request(path, { token, ...options } = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options?.headers },
  })
  if (response.status === 204) return null
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map(item => item.msg).join(', ') : data.detail
    throw new Error(detail || 'Something went wrong. Please try again.')
  }
  return data
}

export const money = value => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(Number(value))
export const dateParts = value => {
  const date = new Date(value)
  return { day: new Intl.DateTimeFormat('en-IN', { day: '2-digit' }).format(date), month: new Intl.DateTimeFormat('en-IN', { month: 'short' }).format(date).toUpperCase(), weekday: new Intl.DateTimeFormat('en-IN', { weekday: 'short' }).format(date), time: new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit' }).format(date) }
}
