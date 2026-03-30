'use client'

import { usePathname } from 'next/navigation'
import Link from 'next/link'
import { ChevronRight } from 'lucide-react'

const ROUTE_LABELS: Record<string, string> = {
  'console':   'Dashboard',
  'tickets':   'Tickets',
  'knowledge': 'Knowledge Base',
  'eval':      'Eval',
  'audit':     'Audit Log',
  'settings':  'Settings',
}

function Breadcrumb() {
  const pathname = usePathname()
  const segments = pathname.replace(/^\/console\/?/, '').split('/').filter(Boolean)

  if (segments.length === 0) {
    return <span className="text-sm font-medium text-text-primary">Dashboard</span>
  }

  const crumbs: { label: string; href: string }[] = []
  let current = '/console'
  for (const seg of segments) {
    current += '/' + seg
    const isId = seg.length > 20 || /^[0-9a-f-]{8,}$/i.test(seg)
    crumbs.push({ label: isId ? seg.slice(0, 8) + '…' : (ROUTE_LABELS[seg] ?? seg), href: current })
  }

  return (
    <div className="flex items-center gap-1.5 text-sm">
      <Link href="/console" className="text-text-muted hover:text-text-primary transition-colors">
        Dashboard
      </Link>
      {crumbs.map((crumb, i) => (
        <span key={crumb.href} className="flex items-center gap-1.5">
          <ChevronRight className="h-3 w-3 text-text-disabled" />
          {i === crumbs.length - 1 ? (
            <span className="font-medium text-text-primary">{crumb.label}</span>
          ) : (
            <Link href={crumb.href} className="text-text-muted hover:text-text-primary transition-colors">
              {crumb.label}
            </Link>
          )}
        </span>
      ))}
    </div>
  )
}

export default function Topbar() {
  return (
    <header className="flex h-12 items-center justify-between border-b bg-surface-0 px-5 flex-shrink-0"
      style={{ borderColor: 'hsl(var(--border))' }}>
      <Breadcrumb />

      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-md text-xs text-text-secondary"
          style={{ background: 'hsl(var(--surface-1))' }}>
          <div className="w-1.5 h-1.5 rounded-full bg-success" />
          operator
        </div>
        <div className="h-7 w-7 rounded-full flex items-center justify-center text-xs font-semibold text-white"
          style={{ background: 'hsl(var(--brand))' }}>
          OP
        </div>
      </div>
    </header>
  )
}

