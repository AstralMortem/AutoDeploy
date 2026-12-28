import type { Project } from '~/utils/types'

/** Whether the user may change the applications of this project. */
export async function useCanEdit(projectId: string) {
  const { data: project } = await useApi<Project>(`/projects/${projectId}`)
  return computed(() => !!project.value?.can_edit)
}
