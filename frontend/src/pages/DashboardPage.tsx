import { useState } from 'react'
import { ActivityPanel } from '../components/dashboard/ActivityPanel'
import { WorkflowPanel } from '../components/dashboard/WorkflowPanel'
import { MetricCard } from '../components/common/MetricCard'
import { metrics } from '../data/dashboard'
import type { PageKey } from '../types/navigation'
import {
  AlertCircle,
  ArrowRight,
} from 'lucide-react'

type DashboardPageProps = {
  onNavigate: (page: PageKey) => void
}

export function DashboardPage({ onNavigate }: DashboardPageProps) {
  const [searchQuery, setSearchQuery] = useState('')

  return (
    <>
      <section className="page-heading">
        <div>
          <div className="eyebrow"><span className="eyebrow__dot" /> WORKSPACE OVERVIEW</div>
          <h1>Good work starts with <span>data you can trust.</span></h1>
          <p className="page-heading__description">
            Monitor your annotation workflow, quality controls and governed dataset outputs.
          </p>
        </div>
        <button className="button button--primary" type="button" onClick={() => onNavigate('annotations')}>
          View annotation workflow <ArrowRight size={16} />
        </button>
      </section>

      <section className="metrics-grid" aria-label="Pilot metrics">
        {metrics.map((metric) => <MetricCard key={metric.label} {...metric} />)}
      </section>

      <section className="content-grid">
        <WorkflowPanel onNavigate={onNavigate} />
        <ActivityPanel searchQuery={searchQuery} onSearchChange={setSearchQuery} />
      </section>

      <section className="provenance-note" aria-label="Data provenance notice">
        <span className="provenance-note__icon"><AlertCircle size={18} /></span>
        <div>
          <strong>Data provenance note</strong>
          <p>
            Pilot annotation labels and adjudication decisions included AI-assisted recommendations.
            The reported reviewer agreement is descriptive and should not be presented as independent
            human inter-annotator reliability.
          </p>
        </div>
        <span className="provenance-note__tag">Transparency</span>
      </section>
    </>
  )
}
