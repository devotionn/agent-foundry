'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import {
  LayoutDashboard,
  Inbox,
  BookOpen,
  BarChart2,
  ClipboardList,
  Zap,
  Settings,
  Activity,
} from 'lucide-react'

type NavItem = {
  href: string
  icon: React.ElementType
  label: string
  badge?: string
}

type NavGroup = {
  label?: string
  items: NavItem[]
}

const NAV_GROUPS: NavGroup[] = [
  {
    items: [
      { href: '/console',         icon: LayoutDashboard, label: 'Dashboard' },
      { href: '/console/tickets', icon: Inbox,           label: 'Tickets' },
    ],
  },
  {
    label: 'Knowledge',
    items: [
      { href: '/console/knowledge', icon: BookOpen, label: 'Knowledge Base' },
    ],
  },
  {
    label: 'Quality',
    items: [
      { href: '/console/eval',  icon: BarChart2,    label: 'Eval' },
      { href: '/console/audit', icon: ClipboardList, label: 'Audit Log' },
    ],
  },
]

export default function Sidebar() {
  const pathname = usePathname()

  return (
    <aside className="flex w-56 flex-col border-r bg-surface-0" style={{ borderColor: 'hsl(var(--border))' }}>
      {/* Logo / Product name */}
      <div className="flex items-center gap-2.5 px-4 h-12 border-b flex-shrink-0" style={{ borderColor: 'hsl(var(--border))' }}>
        <div className="w-6 h-6 rounded-md bg-brand flex items-center justify-center flex-shrink-0">
          <Zap className="h-3.5 w-3.5 text-white" />
        </div>
        <div>
          <p className="text-sm font-semibold text-text-primary leading-none">Support Ops</p>
          <p className="text-2xs text-text-muted leading-none mt-0.5">Console</p>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-auto py-3 px-2 space-y-4">
        {NAV_GROUPS.map((group, gi) => (
          <div key={gi}>
            {group.label && (
              <p className="section-label px-3 mb-1.5">{group.label}</p>
            )}
            <div className="space-y-0.5">
              {group.items.map(({ href, icon: Icon, label, badge }) => {
                const active = pathname === href || (href !== '/console' && pathname.startsWith(href + '/'))
                return (
                  <Link
                    key={href}
                    href={href}
                    className={`flex items-center justify-between gap-2.5 rounded-md px-3 py-2 text-sm transition-colors ${
                      active
                        ? 'font-medium'
                        : 'text-text-secondary hover:text-text-primary'
                    }`}
                    style={active ? {
                      background: 'hsl(var(--brand) / 0.1)',
                      color: 'hsl(var(--brand))',
                    } : undefined}
                  >
                    <span className="flex items-center gap-2.5 min-w-0">
                      <Icon className="h-4 w-4 flex-shrink-0" />
                      <span className="truncate">{label}</span>
                    </span>
                    {badge && (
                      <span className="flex-shrink-0 text-2xs px-1.5 py-0.5 rounded-full font-medium"
                        style={{ background: 'hsl(var(--warning) / 0.15)', color: 'hsl(var(--warning))' }}>
                        {badge}
                      </span>
                    )}
                  </Link>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* Footer */}
      <div className="px-2 pb-3 border-t pt-3 flex-shrink-0" style={{ borderColor: 'hsl(var(--border))' }}>
        <button className="flex items-center gap-2.5 w-full rounded-md px-3 py-2 text-sm text-text-secondary hover:text-text-primary transition-colors hover:bg-surface-hover">
          <Settings className="h-4 w-4 flex-shrink-0" />
          <span>Settings</span>
        </button>
      </div>
    </aside>
  )
}
