import type { Metric } from '../../data/dashboard'

export function MetricCard({ label, value, note, icon: Icon, tone }: Metric) {
  return (
    <article className="metric-card">
      <div className="metric-card__top">
        <span className={`metric-icon metric-icon--${tone}`}>
          <Icon size={18} strokeWidth={1.9} />
        </span>
        <span className="metric-card__context">Pilot snapshot</span>
      </div>
      <div className="metric-card__value">{value}</div>
      <div className="metric-card__label">{label}</div>
      <div className="metric-card__note">{note}</div>
    </article>
  )
}
