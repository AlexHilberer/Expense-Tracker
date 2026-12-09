import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { api } from '../api'
import { Login } from '../pages/Login'

export function AuthGate({ children }: { children: ReactNode }) {
  const me = useQuery({ queryKey: ['me'], queryFn: api.me, retry: false, staleTime: 60000 })
  if (me.isPending) return <div className="min-h-screen" />
  if (me.isError) return <Login failed />
  if (me.data === null) return <Login />
  return children
}
