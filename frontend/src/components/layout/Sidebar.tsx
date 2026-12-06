import { ChevronDown, CircleHelp, MoreHorizontal, Settings2, ShieldCheck, X } from 'lucide-react'
import type { NavItem, PageKey } from '../../types/navigation'

type SidebarProps = {
  navigation: NavItem[]
  activePage: PageKey
  mobileNavOpen: boolean
  onNavigate: (page: PageKey) => void
  onClose: () => void
}

export function Sidebar({ navigation, activePage, mobileNavOpen, onNavigate, onClose }: SidebarProps) {
  return (
    <>
      {mobileNavOpen && (
        <button className="mobile-scrim" type="button" aria-label="Close navigation" onClick={onClose} />
      )}
      <aside className={`sidebar${mobileNavOpen ? ' sidebar--open' : ''}`}>
        <div className="brand-lockup">
          <div className="brand-mark"><span>Q</span><i /></div>
          <div className="brand-copy">
            <span className="brand-name">queuesure</span>
            <span className="brand-caption">DATA QUALITY PLATFORM</span>
          </div>
          <button className="sidebar-close" type="button" onClick={onClose} aria-label="Close menu">
            <X size={18} />
          </button>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-avatar">B</div>
          <div className="workspace-copy">
            <span>Workspace</span>
            <strong>BANKING77 Pilot</strong>
          </div>
          <ChevronDown size={15} />
        </div>

        <div className="sidebar-section-label">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Main navigation">
          {navigation.map((item) => {
            const Icon = item.icon
            const isActive = activePage === item.key
            return (
              <button
                key={item.key}
                type="button"
                className={`nav-link${isActive ? ' nav-link--active' : ''}`}
                onClick={() => onNavigate(item.key)}
                aria-current={isActive ? 'page' : undefined}
              >
                <Icon size={18} strokeWidth={1.85} />
                <span>{item.label}</span>
                {item.key === 'adjudication' && (
                  <span className="nav-check"><ShieldCheck size={13} /></span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-section-label">PREFERENCES</div>
          <button className="nav-link" type="button" onClick={() => onNavigate('overview')}>
            <Settings2 size={18} strokeWidth={1.85} /><span>Settings</span>
          </button>
          <button className="nav-link" type="button" onClick={() => onNavigate('overview')}>
            <CircleHelp size={18} strokeWidth={1.85} /><span>Help &amp; support</span>
          </button>
          <div className="sidebar-divider" />
          <div className="profile-row">
            <div className="profile-avatar">M</div>
            <div className="profile-copy">
              <strong>Workspace admin</strong>
              <span>Administrator</span>
            </div>
            <button className="profile-menu" type="button" aria-label="Profile options">
              <MoreHorizontal size={18} />
            </button>
          </div>
        </div>
      </aside>
    </>
  )
}
