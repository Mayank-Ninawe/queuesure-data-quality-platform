import { useState } from 'react'
import { LogOut, ShieldCheck } from 'lucide-react'
import './App.css'
import './auth/AuthSession.css'
import { navigation } from './data/navigation'
import type { PageKey } from './types/navigation'
import { AppShell } from './components/layout/AppShell'
import { DashboardPage } from './pages/DashboardPage'
import { DatasetPage } from './pages/DatasetPage'
import { LoginPage } from './pages/LoginPage'
import { ModulePlaceholderPage } from './pages/ModulePlaceholderPage'
import { AuthProvider } from './auth/AuthContext'
import { useAuth } from './auth/useAuth'

function AuthenticatedApp() {
  const { user, isLoading, signOut } = useAuth()
  const [activePage, setActivePage] = useState<PageKey>('overview')
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [signOutError, setSignOutError] = useState<string | null>(null)

  const activeItem = navigation.find((item) => item.key === activePage) ?? navigation[0]!

  const navigate = (page: PageKey) => {
    setActivePage(page)
    setMobileNavOpen(false)
    setNotificationsOpen(false)
  }

  if (isLoading) {
    return <div className="auth-loading-screen"><span className="auth-loading-mark">Q</span><p>Verifying your QueueSure session…</p></div>
  }

  if (!user) return <LoginPage />

  return (
    <AppShell
      navigation={navigation}
      activePage={activePage}
      activeItem={activeItem}
      mobileNavOpen={mobileNavOpen}
      notificationsOpen={notificationsOpen}
      onNavigate={navigate}
      onCloseMobileNavigation={() => setMobileNavOpen(false)}
      onOpenMobileNavigation={() => setMobileNavOpen(true)}
      onToggleNotifications={() => setNotificationsOpen((current) => !current)}
    >
      <div className="auth-session-strip">
        <span><ShieldCheck size={14} /> Signed in as <strong>{user.email || user.user_id}</strong></span>
        <button onClick={() => { setSignOutError(null); void signOut().catch((error: unknown) => setSignOutError(error instanceof Error ? error.message : 'Sign out failed.')) }}>
          <LogOut size={13} /> Sign out
        </button>
      </div>
      {signOutError && <div className="auth-session-error" role="alert">{signOutError}</div>}
      {activePage === 'overview' ? (
        <DashboardPage onNavigate={navigate} />
      ) : activePage === 'datasets' ? (
        <DatasetPage />
      ) : (
        <ModulePlaceholderPage item={activeItem} onBack={() => navigate('overview')} />
      )}
    </AppShell>
  )
}

function App() {
  return (
    <AuthProvider>
      <AuthenticatedApp />
    </AuthProvider>
  )
}

export default App
