import { ArrowUpRight, CheckCircle2 } from 'lucide-react'
import { workflowItems } from '../../data/dashboard'
import type { PageKey } from '../../types/navigation'

type WorkflowPanelProps = {
  onNavigate: (page: PageKey) => void
}

export function WorkflowPanel({ onNavigate }: WorkflowPanelProps) {
  return (
    <article className="panel workflow-panel">
      <div className="panel__header">
        <div>
          <div className="panel__eyebrow">PROJECT PIPELINE</div>
          <h2>Workflow snapshot</h2>
          <p>Recorded milestones from the BANKING77 pilot.</p>
        </div>
        <span className="status-pill status-pill--complete">
          <CheckCircle2 size={13} /> Pilot processed
        </span>
      </div>

      <div className="workflow-list">
        {workflowItems.map((item, index) => {
          const Icon = item.icon
          return (
            <div
              className={`workflow-item${index === workflowItems.length - 1 ? ' workflow-item--last' : ''}`}
              key={item.title}
            >
              <span className={`workflow-item__icon workflow-item__icon--${item.tone}`}>
                <Icon size={17} />
              </span>
              <div className="workflow-item__body">
                <div className="workflow-item__title">{item.title}</div>
                <div className="workflow-item__meta">{item.meta}</div>
              </div>
              <span className="workflow-item__status">{item.status}</span>
            </div>
          )
        })}
      </div>

      <button className="text-button" type="button" onClick={() => onNavigate('exports')}>
        View export workspace <ArrowUpRight size={15} />
      </button>
    </article>
  )
}
