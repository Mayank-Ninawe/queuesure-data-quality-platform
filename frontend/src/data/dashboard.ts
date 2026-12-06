import {
  Activity,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  Database,
  FileDown,
  Scale,
  ShieldCheck,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export type Metric = {
  label: string
  value: string
  note: string
  icon: LucideIcon
  tone: 'blue' | 'violet' | 'green' | 'amber'
}

export type WorkflowItem = {
  title: string
  meta: string
  status: string
  icon: LucideIcon
  tone: 'blue' | 'violet' | 'green'
}

export type ActivityItem = {
  title: string
  detail: string
  time: string
  icon: LucideIcon
  tone: 'violet' | 'green' | 'blue'
}

// Pilot snapshot values are intentionally static until the API integration phase.
export const metrics: Metric[] = [
  {
    label: 'Dataset records',
    value: '385',
    note: 'BANKING77 pilot sample',
    icon: Database,
    tone: 'blue',
  },
  {
    label: 'Reviewer tasks',
    value: '770',
    note: 'Two assignments per record',
    icon: ClipboardCheck,
    tone: 'violet',
  },
  {
    label: 'Adjudicated records',
    value: '385',
    note: 'Final decisions recorded',
    icon: ShieldCheck,
    tone: 'green',
  },
  {
    label: 'Pending decisions',
    value: '0',
    note: 'No open pilot decisions',
    icon: Clock3,
    tone: 'amber',
  },
]

export const workflowItems: WorkflowItem[] = [
  {
    title: 'Dataset preparation',
    meta: '385 records / 77 intent categories',
    status: 'Complete',
    icon: Database,
    tone: 'blue',
  },
  {
    title: 'Independent task submissions',
    meta: '770 of 770 reviewer tasks submitted',
    status: 'Complete',
    icon: ClipboardCheck,
    tone: 'violet',
  },
  {
    title: 'Quality analysis',
    meta: 'Coverage, integrity and agreement reports generated',
    status: 'Complete',
    icon: Activity,
    tone: 'green',
  },
  {
    title: 'Adjudication',
    meta: '385 final decisions recorded',
    status: 'Complete',
    icon: Scale,
    tone: 'green',
  },
  {
    title: 'Governed export',
    meta: 'Adjudicated pilot CSV available for review',
    status: 'Prepared',
    icon: FileDown,
    tone: 'green',
  },
]

export const activities: ActivityItem[] = [
  {
    title: 'Adjudication completed',
    detail: '385 final decisions recorded for the pilot project.',
    time: 'Phase 8',
    icon: Scale,
    tone: 'violet',
  },
  {
    title: 'Governed dataset export prepared',
    detail: 'Adjudicated BANKING77 pilot CSV validated: 385 records.',
    time: 'Phase 8',
    icon: FileDown,
    tone: 'green',
  },
  {
    title: 'Quality analysis completed',
    detail: 'Coverage, submission integrity and paired-label analysis generated.',
    time: 'Phase 7',
    icon: Activity,
    tone: 'blue',
  },
  {
    title: 'Reviewer submissions completed',
    detail: '770 of 770 annotation tasks submitted across two reviewer accounts.',
    time: 'Phase 6',
    icon: CheckCircle2,
    tone: 'green',
  },
]
