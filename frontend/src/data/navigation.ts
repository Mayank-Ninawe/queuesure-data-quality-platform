import {
  Activity,
  BookOpen,
  ClipboardCheck,
  Database,
  FileDown,
  LayoutDashboard,
  Scale,
} from 'lucide-react'
import type { NavItem } from '../types/navigation'

export const navigation: NavItem[] = [
  {
    key: 'overview',
    label: 'Overview',
    icon: LayoutDashboard,
    description: 'A consolidated view of the QueueSure pilot workspace.',
  },
  {
    key: 'datasets',
    label: 'Datasets',
    icon: Database,
    description: 'Import, version, inspect and manage annotation datasets.',
  },
  {
    key: 'annotations',
    label: 'Annotation workbench',
    icon: ClipboardCheck,
    description: 'Review assigned customer-support records and submit intent labels.',
  },
  {
    key: 'guidelines',
    label: 'Guidelines',
    icon: BookOpen,
    description: 'Maintain versioned labeling instructions and intent definitions.',
  },
  {
    key: 'quality',
    label: 'Quality & agreement',
    icon: Activity,
    description: 'Inspect dataset checks, reviewer coverage and agreement reports.',
  },
  {
    key: 'adjudication',
    label: 'Adjudication',
    icon: Scale,
    description: 'Resolve reviewer submissions and record final decisions.',
  },
  {
    key: 'exports',
    label: 'Governed exports',
    icon: FileDown,
    description: 'Access validated dataset exports and provenance manifests.',
  },
]
