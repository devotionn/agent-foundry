import type { Metadata } from 'next'
import '../styles/globals.css'
import { ThemeProvider } from '@/components/ThemeProvider'

export const metadata: Metadata = {
  title: '客服运营控制台',
  description: '内部客服运营工作台',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      {/* antialiased + font-sans picks up Space Grotesk from tailwind config */}
      <body className="min-h-screen bg-bg-base text-text-primary antialiased font-sans">
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  )
}
