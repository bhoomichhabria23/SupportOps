import {
  Activity,
  BarChart3,
  ClipboardCheck,
  Headset,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldCheck,
  Sparkles,
  Ticket,
  Users,
  X,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { useState } from 'react'
import { useAuth } from '../auth/useAuth'
import './WorkspaceNavbar.css'

const navigation = [
  { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, page: 'dashboard' },
  { href: '/tickets', label: 'Ticket Management', icon: Ticket, page: 'tickets' },
  { href: '/ai-insights', label: 'AI Ticket Insights', icon: Sparkles, page: 'aiInsights' },
  { href: '/ai-review', label: 'AI Response Review', icon: ClipboardCheck, page: 'aiReview' },
  { href: '/sla', label: 'SLA Monitoring', icon: Activity, page: 'sla' },
  { href: '/analytics', label: 'Agent Analytics', icon: BarChart3, page: 'analytics' },
  { href: '/admin', label: 'Admin Console', icon: ShieldCheck, page: 'admin' },
]

function WorkspaceNavbar({ activePage }) {
  const { user, signOut } = useAuth()
  const [signOutError, setSignOutError] = useState('')
  const [isMenuOpen, setIsMenuOpen] = useState(false)
  const visibleNavigation = navigation.filter(({ page }) => page !== 'admin' || user?.role === 'admin')

  function closeMenu() {
    setIsMenuOpen(false)
  }

  async function handleSignOut() {
    setSignOutError('')
    try {
      await signOut()
    } catch {
      setSignOutError('Could not sign out. Please try again.')
    }
  }

  return (
    <header className="workspace-navbar">
      <Link
        aria-label="SupportOps workspace"
        className="workspace-navbar-brand"
        onClick={closeMenu}
        to="/dashboard"
      >
        <span className="workspace-navbar-brand-mark">
          <Headset aria-hidden="true" size={19} />
        </span>
        <span className="workspace-navbar-brand-copy">
          Support<span>Ops</span>
          <small>SUPPORT WORKSPACE</small>
        </span>
      </Link>

      <button
        aria-controls="workspace-navigation"
        aria-expanded={isMenuOpen}
        aria-label={isMenuOpen ? 'Close workspace navigation' : 'Open workspace navigation'}
        className="workspace-menu-toggle"
        onClick={() => setIsMenuOpen((isOpen) => !isOpen)}
        type="button"
      >
        {isMenuOpen ? <X aria-hidden="true" size={19} /> : <Menu aria-hidden="true" size={19} />}
      </button>

      <nav
        aria-label="Workspace navigation"
        className={`workspace-navigation${isMenuOpen ? ' is-open' : ''}`}
        id="workspace-navigation"
      >
        {visibleNavigation.map(({ href, label, icon: Icon, page }) => (
          <Link
            aria-current={page === activePage ? 'page' : undefined}
            className={`workspace-nav-link${page === activePage ? ' active' : ''}`}
            key={href}
            onClick={closeMenu}
            to={href}
          >
            <Icon aria-hidden="true" size={17} />
            <span>{label}</span>
          </Link>
        ))}
      </nav>

      <div className="workspace-navbar-account">
        <span className="workspace-navbar-avatar">
          <Users aria-hidden="true" size={15} />
        </span>
        <span className="workspace-auth-user">
          <strong>{user?.full_name}</strong>
          <small>{user?.role === 'admin' ? 'Administrator' : 'Support agent'}</small>
        </span>
        <button
          aria-label="Sign out"
          className="workspace-sign-out"
          onClick={handleSignOut}
          type="button"
        >
          <LogOut aria-hidden="true" size={16} />
        </button>
        {signOutError && (
          <small aria-live="assertive" className="workspace-sign-out-error">
            {signOutError}
          </small>
        )}
      </div>
    </header>
  )
}

export default WorkspaceNavbar
