import type { ReactNode } from 'react'
import type { NavItem, PageKey } from '../../types/navigation'
import { Sidebar } from './Sidebar'
import { Topbar } from './Topbar'

type AppShellProps = {
  children: ReactNode
  navigation: NavItem[]
  activePage: PageKey
  activeItem: NavItem
  mobileNavOpen: boolean
  notificationsOpen: boolean
  onNavigate: (page: PageKey) => void
  onCloseMobileNavigation: () => void
  onOpenMobileNavigation: () => void
  onToggleNotifications: () => void
}

export function AppShell({
  children,
  navigation,
  activePage,
  activeItem,
  mobileNavOpen,
  notificationsOpen,
  onNavigate,
  onCloseMobileNavigation,
  onOpenMobileNavigation,
  onToggleNotifications,
}: AppShellProps) {
  return (
    <div className="app-shell">
      <Sidebar
        navigation={navigation}
        activePage={activePage}
        mobileNavOpen={mobileNavOpen}
        onNavigate={onNavigate}
        onClose={onCloseMobileNavigation}
      />
      <main className="main-shell">
        <Topbar
          activeItem={activeItem}
          notificationsOpen={notificationsOpen}
          onToggleNotifications={onToggleNotifications}
          onOpenMobileNavigation={onOpenMobileNavigation}
        />
        <div className="page-container">
          {children}
          <footer className="app-footer">
            <span>QueueSure <b>|</b> Customer Support Annotation &amp; Dataset Quality</span>
            <span><span aria-hidden="true">◆</span> Governance-focused workspace</span>
          </footer>
        </div>
      </main>
    </div>
  )
}
