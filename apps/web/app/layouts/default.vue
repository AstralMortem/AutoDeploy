<script setup lang="ts">
import type { DropdownMenuItem, NavigationMenuItem } from '@nuxt/ui'

const user = useUser()
const isAdmin = useIsAdmin()

const route = useRoute()
const links = computed<NavigationMenuItem[]>(() => [
  { label: 'Overview', icon: 'i-lucide-layout-dashboard', to: '/', exact: true },
  { label: 'Projects', icon: 'i-lucide-folder', to: '/projects', active: /^\/(projects|applications)/.test(route.path) },
  { label: 'Catalog', icon: 'i-lucide-store', to: '/catalog' },
  { label: 'Deployments', icon: 'i-lucide-rocket', to: '/deployments' },
  { label: 'Infrastructure', icon: 'i-lucide-server', to: '/infrastructure' },
  { label: 'Monitoring', icon: 'i-lucide-chart-line', to: '/monitoring' },
  { label: 'Errors', icon: 'i-lucide-bug', to: '/errors' },
  { label: 'Alerts', icon: 'i-lucide-siren', to: '/alerts' },
  { label: 'Activity', icon: 'i-lucide-bell', to: '/activity' },
  { label: 'GitHub', icon: 'i-simple-icons-github', to: '/github' },
  ...(isAdmin.value ? [{ label: 'Settings', icon: 'i-lucide-settings', to: '/settings' }] : [])
])

const searchGroups = computed(() => [
  { id: 'pages', label: 'Go to', items: links.value.map(({ label, icon, to }) => ({ label, icon, to })) }
])

async function logout() {
  await api('/auth/logout', { method: 'POST' })
  user.value = null
  await navigateTo('/login')
}

const menu = computed<DropdownMenuItem[][]>(() => [
  [{ label: user.value?.email, type: 'label' }],
  [{ label: 'Account', icon: 'i-lucide-user', to: '/account' }],
  [{ label: 'Sign out', icon: 'i-lucide-log-out', onSelect: logout }]
])
</script>

<template>
  <UDashboardGroup>
    <UDashboardSidebar
      collapsible
      resizable
    >
      <template #header="{ collapsed }">
        <NuxtLink
          to="/"
          class="flex items-center gap-2 font-semibold text-highlighted"
        >
          <UIcon
            name="i-lucide-hexagon"
            class="size-5 shrink-0 text-primary"
          />
          <span v-if="!collapsed">AutoDeploy</span>
        </NuxtLink>
      </template>

      <template #default="{ collapsed }">
        <UDashboardSearchButton :collapsed="collapsed" />
        <UNavigationMenu
          :items="links"
          :collapsed="collapsed"
          orientation="vertical"
          tooltip
        />
      </template>

      <template #footer="{ collapsed }">
        <UDropdownMenu
          :items="menu"
          class="min-w-0 flex-1"
        >
          <UButton
            color="neutral"
            variant="ghost"
            icon="i-lucide-circle-user"
            :label="collapsed ? undefined : user?.email"
            :square="collapsed"
            class="justify-start"
            aria-label="Account menu"
          />
        </UDropdownMenu>
        <UColorModeButton v-if="!collapsed" />
      </template>
    </UDashboardSidebar>

    <UDashboardSearch :groups="searchGroups" />
    <slot />
  </UDashboardGroup>
</template>
