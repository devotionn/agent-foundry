import { redirect } from 'next/navigation'

// Root redirects to the main console dashboard
export default function HomePage() {
  redirect('/console')
}
