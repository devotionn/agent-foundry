/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Surface hierarchy
        'bg-base':       'hsl(var(--bg-base))',
        'surface-0':     'hsl(var(--surface-0))',
        'surface-1':     'hsl(var(--surface-1))',
        'surface-2':     'hsl(var(--surface-2))',
        'surface-3':     'hsl(var(--surface-3))',
        'surface-hover': 'hsl(var(--surface-hover))',
        // Text
        'text-primary':   'hsl(var(--text-primary))',
        'text-secondary': 'hsl(var(--text-secondary))',
        'text-muted':     'hsl(var(--text-muted))',
        'text-disabled':  'hsl(var(--text-disabled))',
        // Brand
        'brand':       'hsl(var(--brand))',
        'brand-hover': 'hsl(var(--brand-hover))',
        // Status
        'status-open':           'hsl(var(--status-open))',
        'status-classifying':    'hsl(var(--status-classifying))',
        'status-pending-review': 'hsl(var(--status-pending-review))',
        'status-auto-draft':     'hsl(var(--status-auto-draft))',
        'status-approved':       'hsl(var(--status-approved))',
        'status-resolved':       'hsl(var(--status-resolved))',
        'status-escalated':      'hsl(var(--status-escalated))',
        // Semantic
        'danger':  'hsl(var(--danger))',
        'warning': 'hsl(var(--warning))',
        'success': 'hsl(var(--success))',
        'info':    'hsl(var(--info))',
        // Priority
        'priority-low':    'hsl(var(--priority-low))',
        'priority-medium': 'hsl(var(--priority-medium))',
        'priority-high':   'hsl(var(--priority-high))',
        'priority-urgent': 'hsl(var(--priority-urgent))',
      },
      fontFamily: {
        sans: ["'Space Grotesk'", 'Inter', 'system-ui', 'sans-serif'],
        mono: ["'IBM Plex Mono'", "'JetBrains Mono'", 'Consolas', 'monospace'],
      },
      /* Bauhaus geometry: right angles dominate, 2px only on micro-elements */
      borderRadius: {
        DEFAULT: '2px',
        none:    '0px',
        sm:      '2px',
        md:      '2px',
        lg:      '2px',
        xl:      '2px',
        full:    '9999px',
      },
      fontSize: {
        '2xs': ['0.625rem', { lineHeight: '1rem' }],
      },
    },
  },
  plugins: [],
}
        // ── Design tokens from docs/product/design-system.md ──
        // Surface hierarchy
        'bg-base':     'hsl(var(--bg-base))',
        'surface-0':   'hsl(var(--surface-0))',
        'surface-1':   'hsl(var(--surface-1))',
        'surface-2':   'hsl(var(--surface-2))',
        'surface-3':   'hsl(var(--surface-3))',
        // Text
        'text-primary':   'hsl(var(--text-primary))',
        'text-secondary': 'hsl(var(--text-secondary))',
        'text-muted':     'hsl(var(--text-muted))',
        // Brand
        'brand':       'hsl(var(--brand))',
        'brand-hover': 'hsl(var(--brand-hover))',
        // Status — ticket states
        'status-open':           'hsl(var(--status-open))',
        'status-classifying':    'hsl(var(--status-classifying))',
        'status-pending-review': 'hsl(var(--status-pending-review))',
        'status-auto-draft':     'hsl(var(--status-auto-draft))',
        'status-approved':       'hsl(var(--status-approved))',
        'status-resolved':       'hsl(var(--status-resolved))',
        'status-escalated':      'hsl(var(--status-escalated))',
        // Semantic
        'danger':  'hsl(var(--danger))',
        'warning': 'hsl(var(--warning))',
        'success': 'hsl(var(--success))',
        'info':    'hsl(var(--info))',
        // Priority
        'priority-low':    'hsl(var(--priority-low))',
        'priority-medium': 'hsl(var(--priority-medium))',
        'priority-high':   'hsl(var(--priority-high))',
        'priority-urgent': 'hsl(var(--priority-urgent))',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      borderRadius: {
        DEFAULT: '6px',
        sm: '4px',
        lg: '10px',
      },
    },
  },
  plugins: [],
}
