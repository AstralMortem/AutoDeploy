import type { FetchError } from 'ofetch'
import type { UseFetchOptions } from 'nuxt/app'

/** True while the panel does not answer, for example during its own update. */
export const useOffline = () => useState('offline', () => false)

export const api = $fetch.create({
  baseURL: '/api/v1',
  onRequestError({ error }) {
    if (error.name !== 'AbortError') useOffline().value = true
  },
  onResponse({ response }) {
    // Our own errors have a detail. Without one, the proxy answered for a panel that is down.
    useOffline().value = [502, 503, 504].includes(response.status) && !response._data?.detail
  },
  onResponseError({ response }) {
    const route = useRouter().currentRoute.value.path
    if (response.status === 401 && route !== '/login' && route !== '/setup') {
      useUser().value = null
      return navigateTo('/login') as Promise<void>
    }
  }
})

/** Reactive GET. Pass a getter for URLs that depend on state. */
export function useApi<T>(url: string | (() => string), options: UseFetchOptions<T> = {}) {
  type Result = ReturnType<typeof useFetch<T>>
  let result: Result | undefined = undefined
  // Nuxt resets the data to the default when a refresh fails. Pages must survive that, so the last answer stays.
  const keepLast = () => result?.data.value
  result = useFetch(url, { ...options, default: keepLast, $fetch: api as typeof $fetch } as UseFetchOptions<T>) as Result
  return result
}

export function errorMessage(error: unknown): string {
  const { data, status, message } = error as FetchError
  if (data?.detail) return data.detail
  // Without a detail, the message of a failed request is technical: [GET] "/api/v1/...": 500
  if (/^\[[A-Z]+\]/.test(message)) return status ? `The panel failed with error ${status}` : 'The panel does not answer'
  return message || 'Something went wrong'
}

/** Run a mutation with a pending flag, an error toast and an optional success toast. */
export function useAction() {
  const toast = useToast()
  const pending = ref(false)

  async function run(action: () => Promise<unknown>, success?: string): Promise<boolean> {
    pending.value = true
    try {
      await action()
      if (success) toast.add({ title: success, color: 'success', icon: 'i-lucide-check' })
      return true
    } catch (error) {
      toast.add({ title: errorMessage(error), color: 'error', icon: 'i-lucide-circle-alert' })
      return false
    } finally {
      pending.value = false
    }
  }

  return { pending, run }
}

/** Refresh while the page is visible. */
export function usePolling(refresh: () => Promise<unknown>, milliseconds: number) {
  const timer = setInterval(() => {
    if (!document.hidden) refresh()
  }, milliseconds)
  onScopeDispose(() => clearInterval(timer))
}
