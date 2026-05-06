import { toast } from 'sonner'

export function showSuccessToast(message: string, description?: string) {
  toast.success(message, {
    description,
    duration: 2200,
  })
}

export function showErrorToast(message: string, description?: string) {
  toast.error(message, {
    description,
    duration: 2800,
  })
}
