import { Bell, CheckCircle2, ChevronDown, FileDown, Menu } from 'lucide-react'
import type { NavItem } from '../../types/navigation'

type TopbarProps = {
  activeItem: NavItem
  notificationsOpen: boolean
  onToggleNotifications: () => void
  onOpenMobileNavigation: () => void
}

export function Topbar({
  activeItem,
  notificationsOpen,
  onToggleNotifications,
  onOpenMobileNavigation,
}: TopbarProps) {
  return (
    <header className="topbar">
      <div className="topbar__left">
        <button
          className="mobile-menu"
          type="button"
          onClick={onOpenMobileNavigation}
          aria-label="Open navigation"
        >
          <Menu size={20} />
        </button>
        <div className="breadcrumb">
          <span>Workspace</span>
          <span className="breadcrumb__slash">/</span>
          <strong>{activeItem.label}</strong>
        </div>
      </div>

      <div className="topbar__right">
        <span className="environment-pill"><span /> PILOT ENVIRONMENT</span>
        <div className="notification-wrap">
          <button
            className={`icon-button${notificationsOpen ? ' icon-button--active' : ''}`}
            type="button"
            onClick={onToggleNotifications}
            aria-label="Toggle notifications"
            aria-expanded={notificationsOpen}
          >
            <Bell size={18} />
            <i />
          </button>
          {notificationsOpen && (
            <div className="notification-popover" role="dialog" aria-label="Workspace updates">
              <div className="notification-popover__title">Workspace updates</div>
              <div className="notification-popover__item">
                <CheckCircle2 size={16} />
                <span>
                  <strong>Adjudication complete</strong>
                  <small>All 385 pilot records have final decisions.</small>
                </span>
              </div>
              <div className="notification-popover__item">
                <FileDown size={16} />
                <span>
                  <strong>Export prepared</strong>
                  <small>The adjudicated pilot CSV is available.</small>
                </span>
              </div>
            </div>
          )}
        </div>
        <div className="topbar-profile">
          <div className="profile-avatar profile-avatar--top">M</div>
          <ChevronDown size={14} />
        </div>
      </div>
    </header>
  )
}
