/** The open tab, kept in the address: a reload or a shared link leads to the same place. */
export function useTab(tabs: MaybeRefOrGetter<{ slot: string }[]>) {
  const route = useRoute()
  const router = useRouter()
  // On a phone the open tab can be outside of the visible part of the list.
  onMounted(() => document.querySelector('[role=tab][data-state=active]')?.scrollIntoView({ block: 'nearest', inline: 'center' }))
  return computed({
    get: () => (toValue(tabs).find(tab => tab.slot === route.query.tab) ?? toValue(tabs)[0]!).slot,
    set: tab => router.replace({ query: { ...route.query, tab } })
  })
}
