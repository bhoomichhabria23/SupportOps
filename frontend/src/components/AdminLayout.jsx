import { useEffect, useState } from 'react'
import {
  Bell,
  BookOpen,
  ChevronRight,
  CircleGauge,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  Ticket,
  Users,
  X,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import api from '../services/api'
import '../pages/AdminPages.css'

const adminNavigation = [
  { href: '/admin', label: 'Dashboard', icon: LayoutDashboard, page: 'dashboard' },
  { href: '/admin/tickets', label: 'Ticket Assignments', icon: Ticket, page: 'tickets' },
  { href: '/admin/team', label: 'Team Management', icon: Users, page: 'team' },
  { href: '/admin/knowledge', label: 'Knowledge Base', icon: BookOpen, page: 'knowledge' },
  { href: '/admin/analytics', label: 'Analytics', icon: CircleGauge, page: 'analytics' },
  { href: '/admin/settings', label: 'Settings', icon: Settings, page: 'settings' },
  { href: '/admin/audit', label: 'Audit Logs', icon: History, page: 'audit' },
]

function AdminLayout({ activePage, title, description, eyebrow, actions, children }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [notifications, setNotifications] = useState([])
  const [notificationError, setNotificationError] = useState('')
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const accountName = user?.full_name || 'Administrator'
  const initials = accountName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()
  const unreadCount = notifications.length

  useEffect(() => {
    if (!notificationsOpen) return
    let active = true
    api.get('/admin/audit')
      .then((response) => {
        if (active) setNotifications((response.data.logs || []).slice(0, 5))
      })
      .catch((requestError) => {
        if (active) setNotificationError(requestError.response?.data?.detail || 'Notifications could not be loaded.')
      })
    return () => { active = false }
  }, [notificationsOpen])

  async function handleSignOut() {
    try {
      await signOut()
      navigate('/login', { replace: true })
    } catch {
      setNotificationError('Could not sign out. Please try again.')
    }
  }

  return (
    <div className="admin-shell">
      <header className="admin-navbar">
        <Link aria-label="SupportOps admin console" className="admin-brand" onClick={() => setMobileOpen(false)} to="/admin">
          <span className="admin-brand-mark"><ShieldCheck aria-hidden="true" size={19} /></span>
          <span>Support<span>Ops</span><small>ADMIN CONSOLE</small></span>
        </Link>
        <button
          aria-controls="admin-navigation"
          aria-expanded={mobileOpen}
          aria-label={mobileOpen ? 'Close admin navigation' : 'Open admin navigation'}
          className="admin-menu-button"
          onClick={() => setMobileOpen((open) => !open)}
          type="button"
        >
          {mobileOpen ? <X aria-hidden="true" size={20} /> : <Menu aria-hidden="true" size={20} />}
        </button>
        <nav
          aria-label="Admin navigation"
          className={`admin-navigation${mobileOpen ? ' open' : ''}`}
          id="admin-navigation"
        >
          {adminNavigation.map(({ href, label, icon: Icon, page }) => (
            <Link
              aria-current={activePage === page ? 'page' : undefined}
              className={`admin-nav-link${activePage === page ? ' active' : ''}`}
              to={href}
              key={href}
              onClick={() => setMobileOpen(false)}
            >
              <Icon aria-hidden="true" size={17} />
              <span>{label}</span>
            </Link>
          ))}
        </nav>
        <div className="admin-navbar-profile">
          <span aria-hidden="true" className="admin-profile-avatar">{initials}</span>
          <span className="admin-profile-user"><strong>{accountName}</strong><small>Platform admin</small></span>
          <button
            className="admin-navbar-signout"
            type="button"
            aria-label="Sign out"
            title="Sign out"
            onClick={handleSignOut}
          >
            <LogOut aria-hidden="true" size={16} />
          </button>
        </div>
      </header>
      <div className="admin-main">
        <header className="admin-topbar">
          <div className="admin-breadcrumb">
            <Link to="/admin">Admin</Link>
            <ChevronRight size={14} />
            <strong>{title}</strong>
          </div>
          <div className="admin-topbar-actions">
            <div className="admin-notification-wrap">
              <button
                className="admin-icon-button"
                type="button"
                aria-expanded={notificationsOpen}
                aria-label="Notifications"
                onClick={() => setNotificationsOpen((open) => !open)}
              >
                <Bell size={18} />
                {unreadCount > 0 && <span>{unreadCount}</span>}
              </button>
              {notificationsOpen && (
                <div className="admin-notification-popover">
                  <div className="admin-notification-heading">
                    <strong>Recent activity</strong>
                    <button type="button" aria-label="Close notifications" onClick={() => setNotificationsOpen(false)}><X size={15} /></button>
                  </div>
                  {notificationError ? (
                    <p className="admin-notification-empty">{notificationError}</p>
                  ) : notifications.length === 0 ? (
                    <p className="admin-notification-empty">No recent activity.</p>
                  ) : notifications.map((item) => (
                    <Link className="admin-notification-item" key={item._id} to="/admin/audit" onClick={() => setNotificationsOpen(false)}>
                      <strong>{item.action}</strong>
                      <small>{item.actor_name} · {item.target}</small>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </div>
        </header>
        <main className="admin-content">
          <div className="admin-heading">
            <div>
              {eyebrow && <span className="admin-eyebrow">{eyebrow}</span>}
              <h1>{title}</h1>
              {description && <p>{description}</p>}
            </div>
            {actions && <div className="admin-heading-actions">{actions}</div>}
          </div>
          {children}
        </main>
      </div>
    </div>
  )
}

export default AdminLayout
