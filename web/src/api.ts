/** 类型化 fetch 客户端（替代 axios） */
export interface ApiErr extends Error { status?: number }

const token = () => localStorage.getItem('token') || ''

function qs(params?: Record<string, any>): string {
  if (!params) return ''
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') sp.append(k, String(v))
  }
  const s = sp.toString()
  return s ? '?' + s : ''
}

export async function req<T = any>(method: string, path: string, body?: any, params?: Record<string, any>, timeoutMs = 60000): Promise<T> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeoutMs)
  let res: Response
  try {
    res = await fetch('/api' + path + qs(params), {
      method,
      signal: ctrl.signal,
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(token() ? { Authorization: `Bearer ${token()}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (e: any) {
    throw Object.assign(new Error(e.name === 'AbortError' ? '请求超时' : '网络异常'), { status: 0 }) as ApiErr
  } finally {
    clearTimeout(timer)
  }
  if (res.status === 401) {
    localStorage.removeItem('token')
    if (location.pathname !== '/login') location.href = '/login'
    throw Object.assign(new Error('未登录或登录已过期'), { status: 401 }) as ApiErr
  }
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw Object.assign(new Error((data && data.detail) || `请求失败(${res.status})`), { status: res.status }) as ApiErr
  return data as T
}

export const get = <T = any>(path: string, params?: Record<string, any>, timeoutMs?: number) => req<T>('GET', path, undefined, params, timeoutMs)
export const post = <T = any>(path: string, body?: any, params?: Record<string, any>) => req<T>('POST', path, body, params)
export const put = <T = any>(path: string, body?: any) => req<T>('PUT', path, body)
export const del = <T = any>(path: string) => req<T>('DELETE', path)

/** multipart 上传（CSV 导入） */
export async function upload<T = any>(path: string, file: File): Promise<T> {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch('/api' + path, { method: 'POST', headers: token() ? { Authorization: `Bearer ${token()}` } : {}, body: fd })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw Object.assign(new Error((data && data.detail) || `上传失败(${res.status})`), { status: res.status }) as ApiErr
  return data as T
}

/** 下载文件（CSV 模板） */
export async function download(path: string, filename: string): Promise<void> {
  const res = await fetch('/api' + path, { headers: token() ? { Authorization: `Bearer ${token()}` } : {} })
  const blob = await res.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}
