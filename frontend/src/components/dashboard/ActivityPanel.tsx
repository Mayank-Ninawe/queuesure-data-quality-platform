import { Search, X } from 'lucide-react'
import { activities } from '../../data/dashboard'
import type { ActivityItem } from '../../data/dashboard'

type ActivityPanelProps = {
  searchQuery: string
  onSearchChange: (value: string) => void
}

export function ActivityPanel({ searchQuery, onSearchChange }: ActivityPanelProps) {
  const normalizedQuery = searchQuery.trim().toLowerCase()
  const filteredActivities = activities.filter((item) =>
    `${item.title} ${item.detail} ${item.time}`.toLowerCase().includes(normalizedQuery),
  )

  return (
    <article className="panel activity-panel">
      <div className="panel__header panel__header--activity">
        <div>
          <div className="panel__eyebrow">WORKSPACE HISTORY</div>
          <h2>Recent activity</h2>
          <p>Key milestones recorded during the pilot.</p>
        </div>
        <span className="activity-live"><span /> Pilot</span>
      </div>

      <label className="activity-search">
        <Search size={15} />
        <input
          value={searchQuery}
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder="Filter activity..."
          aria-label="Filter recent activity"
        />
        {searchQuery && (
          <button type="button" onClick={() => onSearchChange('')} aria-label="Clear activity search">
            <X size={14} />
          </button>
        )}
      </label>

      <div className="activity-list" aria-live="polite">
        {filteredActivities.length > 0 ? (
          filteredActivities.map((item: ActivityItem) => {
            const Icon = item.icon
            return (
              <div className="activity-item" key={item.title}>
                <span className={`activity-item__icon activity-item__icon--${item.tone}`}>
                  <Icon size={16} />
                </span>
                <div className="activity-item__body">
                  <div className="activity-item__title">{item.title}</div>
                  <p>{item.detail}</p>
                  <span className="activity-item__time">{item.time}</span>
                </div>
              </div>
            )
          })
        ) : (
          <div className="empty-state">No activity matches &quot;{searchQuery}&quot;.</div>
        )}
      </div>
    </article>
  )
}
