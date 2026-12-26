import type { User } from '~/utils/types'

export const useUser = () => useState<User | null>('user', () => null)

export const useIsAdmin = () => computed(() => useUser().value?.role === 'admin')
