import { toast } from 'sonner'
import { reportError } from '@/lib/reporter'

export function showSuccessToast(message: string, description?: string) {
  const normalizedDescription = description && description !== message ? description : undefined
  toast.success(message, {
    description: normalizedDescription,
    duration: 2200,
  })
}

/**
 * 에러 토스트 표시 + reporter 호출.
 *
 * @param alreadyReported - catch에서 이미 reportError를 호출했으면 true로 전달.
 *   true이면 reporter 중복 호출을 건너뜀.
 */
export function showErrorToast(message: string, description?: string, alreadyReported = false) {
  const normalizedDescription = description && description !== message ? description : undefined
  toast.error(message, {
    description: normalizedDescription,
    duration: 2800,
  })

  if (!alreadyReported) {
    reportError(new Error(message), {
      context: 'toast',
      ...(description ? { description } : {}),
    })
  }
}
