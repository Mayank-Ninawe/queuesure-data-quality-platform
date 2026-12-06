import { ArrowRight, Sparkles } from 'lucide-react'
import type { NavItem } from '../types/navigation'

type ModulePlaceholderPageProps = {
  item: NavItem
  onBack: () => void
}

export function ModulePlaceholderPage({ item, onBack }: ModulePlaceholderPageProps) {
  const Icon = item.icon

  return (
    <section className="module-placeholder">
      <div className="module-placeholder__icon"><Icon size={25} /></div>
      <div className="eyebrow"><span className="eyebrow__dot" /> QUEUESURE WORKSPACE</div>
      <h1>{item.label}</h1>
      <p>{item.description}</p>
      <div className="module-placeholder__notice">
        <Sparkles size={17} />
        <span>
          The navigation and design foundation is in place. API-connected workflows and role-specific
          interactions will be implemented during frontend development.
        </span>
      </div>
      <button className="button button--primary" type="button" onClick={onBack}>
        Return to overview <ArrowRight size={16} />
      </button>
    </section>
  )
}
