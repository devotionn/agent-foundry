'use client'

import { usePathname } from 'next/navigation'
import Link from 'next/link'
import { useTheme } from '@/components/ThemeProvider'

const LABELS: Record<string, string> = {
  console:   '仪表盘',
  tickets:   '工单',
  knowledge: '知识库',
  eval:      '评测',
  audit:     '审计日志',
  settings:  '设置',
}

// CSS-variable-backed colour tokens — respond to .light / dark theming
const T = {
  brand:        'hsl(var(--brand))',
  surface0:     'hsl(var(--surface-0))',
  surface1:     'hsl(var(--surface-1))',
  border:       'hsl(var(--border))',
  txtPrimary:   'hsl(var(--text-primary))',
  txtSecondary: 'hsl(var(--text-secondary))',
  txtMuted:     'hsl(var(--text-muted))',
  txtDisabled:  'hsl(var(--text-disabled))',
  success:      'hsl(var(--success))',
}

function Breadcrumb() {
  const pathname = usePathname()
  const segments = pathname.replace(/^\/console\/?/, '').split('/').filter(Boolean)

  if (segments.length === 0) {
    return (
      <span style={{ fontSize: '0.875rem', fontWeight: 600, color: T.txtPrimary, letterSpacing: '-0.01em' }}>
        仪表盘
      </span>
    )
  }

  const crumbs: { label: string; href: string }[] = []
  let current = '/console'
  for (const seg of segments) {
    current += '/' + seg
    const isId = seg.length > 20 || /^[0-9a-f-]{8,}$/i.test(seg)
    crumbs.push({ label: isId ? seg.slice(0, 8) + '…' : (LABELS[seg] ?? seg), href: current })
  }

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
      <Link href="/console" style={{ fontSize: '0.8125rem', color: T.txtMuted, textDecoration: 'none', transition: 'color 0.1s' }}>
        仪表盘
      </Link>
      {crumbs.map((c, i) => (
        <span key={c.href} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          {/* Bauhaus: slash separator instead of chevron */}
          <span style={{ fontSize: '0.75rem', color: T.txtDisabled, fontWeight: 300, userSelect: 'none' }}>/</span>
          {i === crumbs.length - 1 ? (
            <span style={{ fontSize: '0.8125rem', fontWeight: 600, color: T.txtPrimary, letterSpacing: '-0.01em' }}>
              {c.label}
            </span>
          ) : (
            <Link href={c.href} style={{ fontSize: '0.8125rem', color: T.txtMuted, textDecoration: 'none' }}>
              {c.label}
            </Link>
          )}
        </span>
      ))}
    </div>
  )
}

export default function Topbar() {
  const { theme, toggle } = useTheme()
  return (
    <header
      style={{
        height: '48px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 20px',
        borderBottom: `1px solid ${T.border}`,
        background: T.surface0,
        flexShrink: 0,
      }}
    >
      <Breadcrumb />

      <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
        {/* Theme toggle — sun (light) / moon (dark) */}
        <button
          onClick={toggle}
          aria-label={theme === 'dark' ? '切换到亮色模式' : '切换到暗色模式'}
          title={theme === 'dark' ? '切换到亮色模式' : '切换到暗色模式'}
          style={{
            width: '28px',
            height: '28px',
            borderRadius: '2px',
            border: `1px solid ${T.border}`,
            background: T.surface1,
            color: T.txtSecondary,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            cursor: 'pointer',
            flexShrink: 0,
            transition: 'background 0.15s, color 0.15s',
          }}
        >
          {theme === 'dark' ? (
            /* Sun icon */
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="square" strokeLinejoin="miter">
              <circle cx="12" cy="12" r="5" />
              <line x1="12" y1="1" x2="12" y2="3" />
              <line x1="12" y1="21" x2="12" y2="23" />
              <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
              <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
              <line x1="1" y1="12" x2="3" y2="12" />
              <line x1="21" y1="12" x2="23" y2="12" />
              <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
              <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
            </svg>
          ) : (
            /* Moon icon */
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="square" strokeLinejoin="miter">
              <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
            </svg>
          )}
        </button>

        {/* Role indicator: square tag, uppercase, minimal */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '7px',
            padding: '4px 10px',
            background: T.surface1,
            border: `1px solid ${T.border}`,
            borderRadius: '2px',
          }}
        >
          {/* Square status dot — Bauhaus, no circle */}
          <div style={{ width: '6px', height: '6px', borderRadius: '0', background: T.success, flexShrink: 0 }} />
          <span style={{
            fontSize: '0.5625rem',
            fontWeight: 700,
            letterSpacing: '0.1em',
            textTransform: 'uppercase',
            color: T.txtSecondary,
          }}>
            运营人员
          </span>
        </div>

        {/* Avatar: square with 2px radius — geometric mark */}
        <div
          style={{
            width: '28px',
            height: '28px',
            borderRadius: '2px',
            background: T.brand,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: '0.5625rem',
            fontWeight: 800,
            color: '#fff',
            letterSpacing: '0.04em',
            flexShrink: 0,
            fontFamily: "'IBM Plex Mono', monospace",
          }}
        >
          OP
        </div>
      </div>
    </header>
  )
}