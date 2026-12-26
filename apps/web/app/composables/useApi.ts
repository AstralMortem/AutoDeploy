import type { FetchError } from 'ofetch'
import type { UseFetchOptions } from 'nuxt/app'

export const api = $fetch.create({
  baseURL: '/api/v1',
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
  return useFetch(url, { ...options, $fetch: api as typeof $fetch } as UseFetchOptions<T>) as ReturnType<typeof useFetch<T>>
}

export function errorMessage(error: unknown): string {
  return (error as FetchError)?.data?.detail ?? (error as Error)?.message ?? 'Something went wrong'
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
