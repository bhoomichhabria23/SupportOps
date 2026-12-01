import { useState } from 'react'
import { Bell, LayoutDashboard, Menu, Plus, Ticket, User, LogOut, Headset, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import '../pages/CustomerPages.css'

const customerNavigation = [
  { href: '/customer', label: 'Dashboard', icon: LayoutDashboard, page: 'dashboard' },
  { href: '/customer/tickets/new', label: 'Create Ticket', icon: Plus, page: 'create' },
  { href: '/customer/tickets', label: 'My Tickets', icon: Ticket, page: 'tickets' },
  { href: '/customer/notifications', label: 'Notifications', icon: Bell, page: 'notifications' },
  { href: '/customer/profile', label: 'Profile', icon: User, page: 'profile' },
]

function CustomerLayout({ activePage, title, eyebrow, children, actions }) {
  const { user, signOut } = useAuth()
  const [signOutError, setSignOutError] = useState('')
  const [mobileOpen, setMobileOpen] = useState(false)

  async function handleSignOut() {
    setSignOutError('')
    try {
      await signOut()
    } catch {
      setSignOutError('Could not sign out.')
    }
  }

  return (
    <div className="customer-shell">
      <header className="customer-navbar">
        <Link aria-label="SupportOps customer portal" className="customer-brand" onClick={() => setMobileOpen(false)} to="/customer">
          <span><Headset aria-hidden="true" size={19} /></span>
          <strong>Support<span>Ops</span><small>CUSTOMER PORTAL</small></strong>
        </Link>
        <button
          aria-controls="customer-navigation"
          aria-expanded={mobileOpen}
          aria-label={mobileOpen ? 'Close customer navigation' : 'Open customer navigation'}
          className="customer-menu-button"
          onClick={() => setMobileOpen((open) => !open)}
          type="button"
        >
          {mobileOpen ? <X aria-hidden="true" size={20} /> : <Menu aria-hidden="true" size={20} />}
        </button>
        <nav aria-label="Customer navigation" className={`customer-navigation${mobileOpen ? ' open' : ''}`} id="customer-navigation">
          {customerNavigation.map(({ href, label, icon: Icon, page }) => (
            <Link
              aria-current={activePage === page ? 'page' : undefined}
              className={`customer-nav-link${activePage === page ? ' active' : ''}`}
              to={href}
              key={href}
              onClick={() => setMobileOpen(false)}
            >
              <Icon aria-hidden="true" size={17} /><span>{label}</span>
            </Link>
          ))}
        </nav>
        <div className="customer-navbar-profile">
          <span aria-hidden="true" className="customer-navbar-avatar">
            {(user?.full_name || 'Customer').split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase()}
          </span>
          <span className="customer-profile-user"><strong>{user?.full_name || 'Customer'}</strong><small>Customer</small></span>
          <button type="button" aria-label="Sign out" title="Sign out" onClick={handleSignOut}><LogOut aria-hidden="true" size={16} /></button>
        </div>
      </header>
      {signOutError && <div aria-live="polite" className="customer-signout-error">{signOutError}</div>}
      <main className="customer-main">
        <header className="customer-heading">
          <div>{eyebrow && <span>{eyebrow}</span>}<h1>{title}</h1></div>
          {actions}
        </header>
        <section className="customer-content">{children}</section>
      </main>
    </div>
  )
}

export default CustomerLayout
