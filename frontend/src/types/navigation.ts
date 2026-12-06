import type { LucideIcon } from 'lucide-react'

export type PageKey =
  | 'overview'
  | 'datasets'
  | 'annotations'
  | 'guidelines'
  | 'quality'
  | 'adjudication'
  | 'exports'

export type NavItem = {
  key: PageKey
  label: string
  icon: LucideIcon
  description: string
}
