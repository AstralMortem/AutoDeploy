type Color = 'neutral' | 'info' | 'success' | 'warning' | 'error'
interface Look { label: string, color: Color, icon: string, spin?: boolean }

const progress = (label: string): Look => ({ label, color: 'info', icon: 'i-lucide-loader-circle', spin: true })

const looks: Record<string, Look> = {
  // deployments
  queued: { label: 'Queued', color: 'neutral', icon: 'i-lucide-clock' },
  cloning: progress('Cloning'),
  building: progress('Building'),
  deploying: progress('Deploying'),
  health_check: progress('Health check'),
  active: { label: 'Live', color: 'success', icon: 'i-lucide-circle-check' },
  superseded: { label: 'Replaced', color: 'neutral', icon: 'i-lucide-archive' },
  rolled_back: { label: 'Rolled back', color: 'warning', icon: 'i-lucide-undo-2' },
  failed: { label: 'Failed', color: 'error', icon: 'i-lucide-circle-x' },
  succeeded: { label: 'Succeeded', color: 'success', icon: 'i-lucide-circle-check' },
  cancelled: { label: 'Cancelled', color: 'neutral', icon: 'i-lucide-ban' },
  // resources
  provisioning: progress('Provisioning'),
  ready: { label: 'Ready', color: 'success', icon: 'i-lucide-circle-check' },
  // containers
  running: { label: 'Running', color: 'success', icon: 'i-lucide-circle-check' },
  starting: progress('Starting'),
  crashing: { label: 'Crashing', color: 'error', icon: 'i-lucide-triangle-alert' },
  stopped: { label: 'Stopped', color: 'neutral', icon: 'i-lucide-circle-stop' },
  none: { label: 'Not deployed', color: 'neutral', icon: 'i-lucide-circle-dashed' },
  deleting: progress('Deleting')
}

export function statusLook(status: string): Look {
  return looks[status] ?? { label: status, color: 'neutral', icon: 'i-lucide-circle-help' }
}

export const isInProgress = (status: string) => ['queued', 'cloning', 'building', 'deploying', 'health_check'].includes(status)
