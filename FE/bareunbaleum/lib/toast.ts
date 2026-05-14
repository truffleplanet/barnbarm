import { toast } from 'sonner'

export function showSuccessToast(message: string, description?: string) {
  const normalizedDescription = description && description !== message ? description : undefined
  toast.success(message, {
    description: normalizedDescription,
    duration: 2200,
  })
}

export function showErrorToast(message: string, description?: string) {
  const normalizedDescription = description && description !== message ? description : undefined
  toast.error(message, {
    description: normalizedDescription,
    duration: 2800,
  })
}
