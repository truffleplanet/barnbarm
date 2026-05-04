'use client'

import { CheckCircle2, CircleAlert } from 'lucide-react'
import { Toaster as Sonner, type ToasterProps } from 'sonner'

const Toaster = ({ ...props }: ToasterProps) => {
  return (
    <Sonner
      position="top-center"
      expand={false}
      visibleToasts={3}
      icons={{
        success: <CheckCircle2 className="size-4 text-[var(--color-success)]" />,
        error: <CircleAlert className="size-4 text-[var(--color-error)]" />,
      }}
      toastOptions={{
        classNames: {
          toast:
            'rounded-2xl border bg-[var(--color-primary-100)] text-[var(--color-text-primary)] shadow-[0_18px_32px_rgba(91,58,41,0.14)]',
          title: 'font-sans text-sm font-semibold leading-5 text-[var(--color-brown-500)]',
          description: 'font-sans text-sm leading-5 text-[var(--color-brown-300)]',
          closeButton:
            'border border-[var(--color-brown-100)] bg-[var(--color-primary-100)] text-[var(--color-brown-300)] hover:bg-[var(--color-primary-200)] hover:text-[var(--color-brown-500)]',
          success:
            'border-[color:rgba(239,191,58,0.45)] bg-[linear-gradient(135deg,rgba(255,249,236,1)_0%,rgba(255,241,207,0.96)_100%)]',
          error:
            'border-[color:rgba(255,107,107,0.28)] bg-[linear-gradient(135deg,rgba(255,249,236,1)_0%,rgba(243,232,215,0.98)_100%)]',
        },
      }}
      style={
        {
          '--normal-bg': 'var(--color-primary-100)',
          '--normal-text': 'var(--color-text-primary)',
          '--normal-border': 'rgba(239,191,58,0.45)',
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
