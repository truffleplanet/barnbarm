import type { ReactNode } from 'react'
import Link from 'next/link'

import { Header } from '@/components/shared/header'
import { cn } from '@/lib/utils'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

type AuthShellProps = {
  title: string
  subtitle?: string
  children: ReactNode
  footer: ReactNode
  maxWidthClassName?: string
  contentClassName?: string
  headerClassName?: string
  scrollContent?: boolean
  variant?: 'card' | 'plain'
  hideBrand?: boolean
}

export function AuthShell({
  title,
  subtitle,
  children,
  footer,
  maxWidthClassName = 'max-w-md',
  contentClassName,
  headerClassName,
  scrollContent = true,
  variant = 'card',
  hideBrand = false,
}: AuthShellProps) {
  return (
    <div className="h-dvh overflow-hidden bg-[var(--color-bg)]">
      <Header />
      <main className="mx-auto flex h-[calc(100dvh-3.5rem)] w-full max-w-6xl items-center justify-center overflow-hidden px-4 py-4 sm:py-6">
        {variant === 'card' ? (
          <Card
            className={`flex w-full max-w-full self-center border-[var(--color-border)] bg-[var(--color-surface)] shadow-sm ${maxWidthClassName}`}
          >
            <CardHeader className={cn('space-y-3 text-center', headerClassName)}>
              {!hideBrand ? (
                <Link
                  href="/"
                  className="mx-auto text-sm font-semibold text-[var(--color-primary-500)] hover:underline"
                >
                  바른발음
                </Link>
              ) : null}
              <CardTitle className="text-2xl">{title}</CardTitle>
              {subtitle ? <CardDescription>{subtitle}</CardDescription> : null}
            </CardHeader>
            <CardContent
              className={cn(
                'flex flex-col space-y-4',
                scrollContent && 'max-h-[calc(100dvh-14rem)] overflow-y-auto',
                contentClassName,
              )}
            >
              {children}
              <div className="border-t border-[var(--color-border)] pt-4 text-center text-sm text-muted-foreground">
                {footer}
              </div>
            </CardContent>
          </Card>
        ) : (
          <section className={cn('flex h-full w-full flex-col', maxWidthClassName)}>
            <div className={cn('mb-6 space-y-2 text-center', headerClassName)}>
              {!hideBrand ? (
                <Link
                  href="/"
                  className="text-sm font-semibold text-[var(--color-primary-500)] hover:underline"
                >
                  바른발음
                </Link>
              ) : null}
              <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{title}</h1>
              {subtitle ? (
                <p className="text-sm text-[var(--color-text-secondary)]">{subtitle}</p>
              ) : null}
            </div>

            <div
              className={cn(
                'flex min-h-0 flex-1 flex-col space-y-4',
                scrollContent && 'overflow-y-auto',
                contentClassName,
              )}
            >
              {children}
              <div className="pt-2 text-center text-sm text-muted-foreground">{footer}</div>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
