import type { User } from '~/utils/types'

export default defineNuxtRouteMiddleware(async (to) => {
  const user = useUser()
  const isPublic = to.path === '/login' || to.path === '/setup'
  if (!user.value) {
    user.value = await $fetch<User>('/api/v1/auth/me').catch(() => null)
  }
  if (user.value) return isPublic ? navigateTo('/') : undefined

  const setup = await $fetch<{ needed: boolean }>('/api/v1/setup')
  const target = setup.needed ? '/setup' : '/login'
  if (to.path !== target) return navigateTo({ path: target, query: to.query })
})
