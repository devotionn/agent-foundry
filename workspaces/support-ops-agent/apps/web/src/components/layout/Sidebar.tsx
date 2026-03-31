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
} from 'lucide-react'

type NavItem  = { href: string; icon: React.ElementType; label: string; badge?: number }
type NavGroup = { label?: string; items: NavItem[] }

const NAV: NavGroup[] = [
  {
    items: [
      { href: '/console',         icon: LayoutDashboard, label: '仪表盘' },
      { href: '/console/tickets', icon: Inbox,           label: '工单'   },
    ],
  },
  {
    label: '知识库',
    items: [
      { href: '/console/knowledge', icon: BookOpen, label: '知识库' },
    ],
  },
  {
    label: '质量管控',
    items: [
      { href: '/console/eval',  icon: BarChart2,    label: '评测'      },
      { href: '/console/audit', icon: ClipboardList, label: '审计日志' },
    ],
  },
]

/* ── colour tokens as JS so we can use them in inline-style without
   Tailwind purging dynamic colour strings ── */
const T = {
  brand:   'hsl(223 72% 56%)',
  surface0:'hsl(0 0% 8%)',
  surface1:'hsl(0 0% 11%)',
  hover:   'hsl(0 0% 13%)',
  border:  'hsl(0 0% 14%)',
  txtPrimary:   'hsl(35 8% 91%)',
  txtSecondary: 'hsl(35 5% 63%)',
  txtMuted:     'hsl(35 3% 44%)',
  txtDisabled:  'hsl(35 2% 28%)',
  success: 'hsl(142 48% 42%)',
  danger:  'hsl(0 64% 52%)',
}

export default function Sidebar() {
  const pathname = usePathname()

  return (
    <aside
      style={{
        width: '216px',
        flexShrink: 0,
        display: 'flex',
        flexDirection: 'column',
        background: T.surface0,
        borderRight: `1px solid ${T.border}`,
        height: '100vh',
      }}
    >
      {/* ── Logo mark ── */}
      <div
        style={{
          height: '48px',
          display: 'flex',
          alignItems: 'center',
          gap: '12px',
          padding: '0 16px',
          borderBottom: `1px solid ${T.border}`,
          flexShrink: 0,
        }}
      >
        {/* Bauhaus logo: perfect square, brand colour, lightning glyph */}
        <div
          style={{
            width: '24px',
            height: '24px',
            background: T.brand,
            borderRadius: '0',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            flexShrink: 0,
          }}
        >
          <Zap style={{ width: '13px', height: '13px', color: '#fff', strokeWidth: 2.5 }} />
        </div>

        <div>
          <p style={{ fontSize: '0.875rem', fontWeight: 700, color: T.txtPrimary, letterSpacing: '-0.02em', lineHeight: 1.1 }}>
            客服运营
          </p>
          <p style={{ fontSize: '0.5625rem', fontWeight: 700, color: T.txtDisabled, letterSpacing: '0.12em', textTransform: 'uppercase', lineHeight: 1, marginTop: '3px' }}>
            控制台
          </p>
        </div>
      </div>

      {/* ── Navigation ── */}
      <nav style={{ flex: 1, overflow: 'auto', padding: '8px 0' }}>
        {NAV.map((group, gi) => (
          <div key={gi} style={{ marginBottom: '8px' }}>
            {group.label && (
              <div style={{
                padding: '12px 16px 4px',
                fontSize: '0.5rem',
                fontWeight: 800,
                letterSpacing: '0.14em',
                textTransform: 'uppercase',
                color: T.txtDisabled,
              }}>
                {group.label}
              </div>
            )}

            {group.items.map(({ href, icon: Icon, label, badge }) => {
              const active = pathname === href || (href !== '/console' && pathname.startsWith(href + '/'))
              return (
                <Link
                  key={href}
                  href={href}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    /* 13px left padding = 16 – 3 (width of border) so text aligns */
                    padding: '8px 16px 8px 13px',
                    fontSize: '0.8125rem',
                    fontWeight: active ? 600 : 400,
                    color: active ? T.txtPrimary : T.txtSecondary,
                    background: active ? T.surface1 : 'transparent',
                    /* Bauhaus: geometric left-accent bar instead of rounded pill */
                    borderLeft: `3px solid ${active ? T.brand : 'transparent'}`,
                    transition: 'background 0.1s, color 0.1s',
                    textDecoration: 'none',
                  }}
                >
                  <Icon
                    style={{
                      width: '15px',
                      height: '15px',
                      flexShrink: 0,
                      color: active ? T.brand : T.txtMuted,
                      strokeWidth: active ? 2.2 : 1.8,
                    }}
                  />
                  <span style={{ flex: 1, letterSpacing: '-0.01em' }}>{label}</span>
                  {badge !== undefined && (
                    <span style={{
                      background: T.danger,
                      color: '#fff',
                      fontSize: '0.5rem',
                      fontWeight: 800,
                      padding: '1px 5px',
                      borderRadius: '2px',
                      fontVariantNumeric: 'tabular-nums',
                      letterSpacing: '0',
                      minWidth: '16px',
                      textAlign: 'center',
                    }}>
                      {badge}
                    </span>
                  )}
                </Link>
              )
            })}
          </div>
        ))}
      </nav>

      {/* ── Footer ── */}
      <div style={{ borderTop: `1px solid ${T.border}`, flexShrink: 0 }}>
        {/* Settings row */}
        <button
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            width: '100%',
            padding: '9px 16px 9px 13px',
            fontSize: '0.8125rem',
            fontWeight: 400,
            color: T.txtSecondary,
            background: 'transparent',
            border: 'none',
            borderLeft: '3px solid transparent',
            cursor: 'pointer',
            fontFamily: 'inherit',
            transition: 'background 0.1s, color 0.1s',
          }}
          onMouseEnter={e => {
            (e.currentTarget as HTMLButtonElement).style.background = T.hover
            ;(e.currentTarget as HTMLButtonElement).style.color = T.txtPrimary
          }}
          onMouseLeave={e => {
            (e.currentTarget as HTMLButtonElement).style.background = 'transparent'
            ;(e.currentTarget as HTMLButtonElement).style.color = T.txtSecondary
          }}
        >
          <Settings style={{ width: '15px', height: '15px', flexShrink: 0, strokeWidth: 1.8 }} />
          <span>Settings</span>
        </button>

        {/* Version + status strip */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '8px',
          padding: '8px 16px',
          borderTop: `1px solid ${T.border}`,
        }}>
          {/* Square status dot */}
          <div style={{ width: '6px', height: '6px', borderRadius: '0', background: T.success, flexShrink: 0 }} />
          <span style={{
            fontSize: '0.5625rem',
            fontWeight: 700,
            letterSpacing: '0.1em',
            textTransform: 'uppercase',
            color: T.txtDisabled,
            fontFamily: "'IBM Plex Mono', monospace",
          }}>
            v0.1.0
          </span>
        </div>
      </div>
    </aside>
  )
}