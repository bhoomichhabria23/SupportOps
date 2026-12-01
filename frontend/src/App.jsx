import { lazy, Suspense, useState } from 'react'
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  Check,
  Clock3,
  Headset,
  Layers3,
  Menu,
  Sparkles,
  X,
  Zap,
} from 'lucide-react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth/useAuth'
import './App.css'

const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))
const Tickets = lazy(() => import('./pages/Tickets.jsx'))
const TicketDetails = lazy(() => import('./pages/TicketDetails.jsx'))
const CreateTicket = lazy(() => import('./pages/CreateTicket.jsx'))
const AuthPage = lazy(() => import('./pages/AuthPage.jsx'))
const AITicketInsights = lazy(() => import('./pages/AITicketInsights.jsx'))
const AIResponseReview = lazy(() => import('./pages/AIResponseReview.jsx'))
const SLAMonitoring = lazy(() => import('./pages/SLAMonitoring.jsx'))
const AgentAnalytics = lazy(() => import('./pages/AgentAnalytics.jsx'))
const CustomerDashboard = lazy(() => import('./pages/CustomerPages.jsx').then((module) => ({ default: module.CustomerDashboard })))
const CustomerCreateTicket = lazy(() => import('./pages/CustomerPages.jsx').then((module) => ({ default: module.CustomerCreateTicket })))
const CustomerTickets = lazy(() => import('./pages/CustomerPages.jsx').then((module) => ({ default: module.CustomerTickets })))
const CustomerTicketDetails = lazy(() => import('./pages/CustomerPages.jsx').then((module) => ({ default: module.CustomerTicketDetails })))
const CustomerNotifications = lazy(() => import('./pages/CustomerPages.jsx').then((module) => ({ default: module.CustomerNotifications })))
const CustomerProfile = lazy(() => import('./pages/CustomerPages.jsx').then((module) => ({ default: module.CustomerProfile })))
const AdminDashboard = lazy(() => import('./pages/AdminPages.jsx').then((module) => ({ default: module.AdminDashboard })))
const AdminTicketAssignments = lazy(() => import('./pages/AdminPages.jsx').then((module) => ({ default: module.AdminTicketAssignments })))
const TeamManagement = lazy(() => import('./pages/AdminPages.jsx').then((module) => ({ default: module.TeamManagement })))
const KnowledgeBase = lazy(() => import('./pages/AdminPages.jsx').then((module) => ({ default: module.KnowledgeBase })))
const AdminAnalytics = lazy(() => import('./pages/AdminPages.jsx').then((module) => ({ default: module.AdminAnalytics })))
const AdminSettings = lazy(() => import('./pages/AdminPages.jsx').then((module) => ({ default: module.AdminSettings })))
const AuditLogs = lazy(() => import('./pages/AdminPages.jsx').then((module) => ({ default: module.AuditLogs })))

const principles = [
  {
    number: '01',
    icon: Layers3,
    kicker: 'TICKET CONTEXT',
    title: 'The whole story, in one place.',
    description:
      'Bring the conversation, customer context, and next steps together, so no one has to start from scratch.',
    color: 'sage',
  },
  {
    number: '02',
    icon: Sparkles,
    kicker: 'AI ASSISTANCE',
    title: 'Helpful AI. Human decisions.',
    description:
      'Surface useful suggestions and knowledge. Your support team stays firmly in control of every reply.',
    color: 'terracotta',
  },
  {
    number: '03',
    icon: Clock3,
    kicker: 'SERVICE LEVELS',
    title: 'Time to care, not to chase.',
    description:
      'Make ticket ownership and service deadlines easier to see, so the important things get attention.',
    color: 'gold',
  },
]

function LandingPage() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [signOutError, setSignOutError] = useState('')
  const { user, signOut } = useAuth()

  function closeMobileMenu() {
    setMobileMenuOpen(false)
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
    <main className="landing" id="top">
      <header className="topbar">
        <Link aria-label="SupportOps home" className="brand" onClick={closeMobileMenu} to="/">
          <span aria-hidden="true" className="brand-mark">
            <Headset size={18} strokeWidth={2.2} />
          </span>
          <span className="brand-name">
            Support<span>Ops</span>
          </span>
        </Link>

        <nav
          aria-label="Main navigation"
          className={`topnav${mobileMenuOpen ? ' topnav-open' : ''}`}
          id="main-navigation"
        >
          <a href="#platform" onClick={closeMobileMenu}>
            Platform
          </a>
          <a href="#approach" onClick={closeMobileMenu}>
            How it works
          </a>
          <a href="#workspace" onClick={closeMobileMenu}>
            Your workspace
          </a>
        </nav>

        <div className="topbar-actions">
          {user ? (
            <>
              <span className="topbar-account-label">{user.full_name}</span>
              {user.role === 'agent' && (
                <Link className="nav-cta" to="/dashboard">
                  Open workspace <ArrowUpRight aria-hidden="true" size={15} />
                </Link>
              )}
              <button className="topbar-login topbar-sign-out" onClick={handleSignOut} type="button">
                Sign out
              </button>
            </>
          ) : (
            <>
              <Link className="topbar-login" to="/login">
                Sign in
              </Link>
              <Link className="nav-cta" to="/register">
                Create account <ArrowUpRight aria-hidden="true" size={15} />
              </Link>
            </>
          )}
          <button
            aria-controls="main-navigation"
            aria-expanded={mobileMenuOpen}
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            className="mobile-menu-toggle"
            onClick={() => setMobileMenuOpen((isOpen) => !isOpen)}
            type="button"
          >
            {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
        {signOutError && <span aria-live="assertive" className="topbar-auth-error">{signOutError}</span>}
      </header>

      <section aria-labelledby="hero-title" className="hero">
        <div className="hero-copy">
          <div className="eyebrow">
            <span aria-hidden="true" className="eyebrow-icon">
              <Sparkles size={14} />
            </span>
            CUSTOMER SUPPORT OPERATIONS
          </div>
          <h1 id="hero-title">
            Every support request.
            <br />
            One clear way
            <br />
            <span>forward.</span>
          </h1>
          <p className="hero-description">
            Bring customer tickets, service deadlines, team handoffs, and human-reviewed AI suggestions
            together in one practical support workspace.
          </p>

          <div className="hero-actions">
            <Link className="button button-primary" to="/login?role=agent">
              Agent sign in <ArrowRight aria-hidden="true" size={16} />
            </Link>
            <Link className="button button-secondary" to="/register">
              Create an account <ArrowDown aria-hidden="true" size={15} />
            </Link>
          </div>

          <div aria-label="Product principles" className="hero-assurances">
            <span>
              <Check aria-hidden="true" size={14} /> Tickets + conversations
            </span>
            <span>
              <Check aria-hidden="true" size={14} /> SLA visibility
            </span>
            <span>
              <Check aria-hidden="true" size={14} /> Agent-approved AI
            </span>
          </div>
        </div>

        <div className="hero-visual">
          <figure className="hero-photo-card">
            <img
              alt="A customer support representative wearing a headset and helping customers at her desk"
              className="support-agent-image"
              fetchPriority="high"
              src="/support-agent-office.jpg"
            />
          </figure>
          <div className="photo-caption">
            <span className="photo-caption-icon">
              <Headset aria-hidden="true" size={17} />
            </span>
            <span className="photo-caption-copy">
              <strong>Support is people helping people.</strong>
              <small>A glimpse of the teams behind every conversation.</small>
            </span>
          </div>
        </div>
      </section>

      <section aria-labelledby="platform-title" className="platform-section" id="platform">
        <div className="platform-intro">
          <div>
            <span className="section-kicker">BUILT AROUND THE SUPPORT WORKFLOW</span>
            <h2 id="platform-title">
              The work behind great support,
              <br />
              made clearer and <span>more connected.</span>
            </h2>
          </div>
          <p>
            Keep the real work visible: incoming tickets, useful knowledge, clear ownership, and
            responses your team gets to review.
          </p>
        </div>

        <div className="principle-grid" id="approach">
          {principles.map((principle) => {
            const { number, icon: Icon, kicker, title, description, color } = principle

            return (
            <article className={`principle-card ${color}`} key={number}>
              <div className="principle-card-top">
                <span className="principle-icon-wrap">
                  <span className="principle-icon">
                    <Icon aria-hidden="true" size={18} />
                  </span>
                  <span className="principle-kicker">{kicker}</span>
                </span>
                <span className="principle-number">{number}</span>
              </div>
              <h3>{title}</h3>
              <p>{description}</p>
              <span aria-hidden="true" className="principle-arrow">
                <ArrowUpRight size={17} />
              </span>
            </article>
            )
          })}
        </div>
      </section>

      <section aria-labelledby="workspace-title" className="workspace-section" id="workspace">
        <div className="workspace-intro">
          <div>
            <span className="section-kicker">LIVE SUPPORT OPERATIONS</span>
            <h2 id="workspace-title">
              Your work, grounded in
              <br />
              <span>real conversations.</span>
            </h2>
          </div>
          <p>
            Ticket queues, dashboards, SLA monitoring, and analytics use records stored in your
            SupportOps database. Sign in to see your workspace; empty workspaces stay empty until
            real tickets arrive.
          </p>
        </div>
        <Link className="button button-primary" to={user ? '/dashboard' : '/login'}>
          {user ? 'Open your workspace' : 'Sign in to your workspace'}
          <ArrowRight aria-hidden="true" size={15} />
        </Link>
      </section>

      <section aria-labelledby="closing-title" className="closing-section">
        <div className="closing-orb closing-orb-one" />
        <div className="closing-orb closing-orb-two" />
        <div className="closing-content">
          <span className="closing-kicker">
            <Zap aria-hidden="true" size={14} /> BETTER SUPPORT STARTS WITH CLARITY
          </span>
          <h2 id="closing-title">
            Make a little more room
            <br />
            for <span>the human part.</span>
          </h2>
          <Link className="button button-light" to="/dashboard">
            Explore SupportOps <ArrowUpRight aria-hidden="true" size={16} />
          </Link>
        </div>
      </section>

      <footer className="footer">
        <Link aria-label="SupportOps home" className="footer-brand" to="/">
          <span aria-hidden="true" className="footer-brand-mark">
            <Headset size={15} />
          </span>
          Support<span>Ops</span>
        </Link>
        <span className="footer-note">Human-led support. Thoughtfully connected.</span>
        <a className="footer-back" href="#top" onClick={(event) => {
          event.preventDefault()
          window.scrollTo({ top: 0, behavior: 'smooth' })
        }}>
          Back to top <ArrowUpRight aria-hidden="true" size={14} />
        </a>
      </footer>
    </main>
  )
}

function App() {
  return (
    <Routes>
      <Route
        element={
          <Suspense fallback={<div className="dashboard-route-loading">Loading sign-in…</div>}>
            <AuthPage mode="login" />
          </Suspense>
        }
        path="/login"
      />
      <Route
        element={
          <Suspense fallback={<div className="dashboard-route-loading">Loading registration…</div>}>
            <AuthPage mode="register" />
          </Suspense>
        }
        path="/register"
      />
      <Route
        element={<Suspense fallback={<div className="dashboard-route-loading">Loading password recovery…</div>}><AuthPage mode="forgot" /></Suspense>}
        path="/forgot-password"
      />
      <Route
        element={<Suspense fallback={<div className="dashboard-route-loading">Loading password reset…</div>}><AuthPage mode="reset" /></Suspense>}
        path="/reset-password"
      />
      <Route
        element={<Suspense fallback={<div className="dashboard-route-loading">Loading password update…</div>}><AuthPage mode="change-password" /></Suspense>}
        path="/change-password"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading dashboard…</div>}>
              <Dashboard />
            </Suspense>
          </RequireAgent>
        }
        path="/dashboard"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading tickets…</div>}>
              <Tickets />
            </Suspense>
          </RequireAgent>
        }
        path="/tickets"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading ticket details…</div>}>
              <TicketDetails />
            </Suspense>
          </RequireAgent>
        }
        path="/tickets/:ticketId"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading ticket form…</div>}>
              <CreateTicket />
            </Suspense>
          </RequireAgent>
        }
        path="/tickets/new"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading AI insights…</div>}>
              <AITicketInsights />
            </Suspense>
          </RequireAgent>
        }
        path="/ai-insights"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading AI review queue…</div>}>
              <AIResponseReview />
            </Suspense>
          </RequireAgent>
        }
        path="/ai-review"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading SLA monitoring…</div>}>
              <SLAMonitoring />
            </Suspense>
          </RequireAgent>
        }
        path="/sla"
      />
      <Route
        element={
          <RequireAgent>
            <Suspense fallback={<div className="dashboard-route-loading">Loading agent analytics…</div>}>
              <AgentAnalytics />
            </Suspense>
          </RequireAgent>
        }
        path="/analytics"
      />
      <Route element={<RequireAdmin><Suspense fallback={<div className="dashboard-route-loading">Loading admin dashboard…</div>}><AdminDashboard /></Suspense></RequireAdmin>} path="/admin" />
      <Route element={<RequireAdmin><Suspense fallback={<div className="dashboard-route-loading">Loading ticket assignments…</div>}><AdminTicketAssignments /></Suspense></RequireAdmin>} path="/admin/tickets" />
      <Route element={<RequireAdmin><Suspense fallback={<div className="dashboard-route-loading">Loading team management…</div>}><TeamManagement /></Suspense></RequireAdmin>} path="/admin/team" />
      <Route element={<RequireAdmin><Suspense fallback={<div className="dashboard-route-loading">Loading knowledge base…</div>}><KnowledgeBase /></Suspense></RequireAdmin>} path="/admin/knowledge" />
      <Route element={<RequireAdmin><Suspense fallback={<div className="dashboard-route-loading">Loading analytics…</div>}><AdminAnalytics /></Suspense></RequireAdmin>} path="/admin/analytics" />
      <Route element={<RequireAdmin><Suspense fallback={<div className="dashboard-route-loading">Loading settings…</div>}><AdminSettings /></Suspense></RequireAdmin>} path="/admin/settings" />
      <Route element={<RequireAdmin><Suspense fallback={<div className="dashboard-route-loading">Loading audit logs…</div>}><AuditLogs /></Suspense></RequireAdmin>} path="/admin/audit" />
      <Route element={<RequireCustomer><Suspense fallback={<div className="dashboard-route-loading">Loading customer dashboard…</div>}><CustomerDashboard /></Suspense></RequireCustomer>} path="/customer" />
      <Route element={<RequireCustomer><Suspense fallback={<div className="dashboard-route-loading">Loading ticket form…</div>}><CustomerCreateTicket /></Suspense></RequireCustomer>} path="/customer/tickets/new" />
      <Route element={<RequireCustomer><Suspense fallback={<div className="dashboard-route-loading">Loading tickets…</div>}><CustomerTickets /></Suspense></RequireCustomer>} path="/customer/tickets" />
      <Route element={<RequireCustomer><Suspense fallback={<div className="dashboard-route-loading">Loading ticket…</div>}><CustomerTicketDetails /></Suspense></RequireCustomer>} path="/customer/tickets/:ticketId" />
      <Route element={<RequireCustomer><Suspense fallback={<div className="dashboard-route-loading">Loading notifications…</div>}><CustomerNotifications /></Suspense></RequireCustomer>} path="/customer/notifications" />
      <Route element={<RequireCustomer><Suspense fallback={<div className="dashboard-route-loading">Loading profile…</div>}><CustomerProfile /></Suspense></RequireCustomer>} path="/customer/profile" />
      <Route element={<HomeRoute />} path="*" />
    </Routes>
  )
}

function HomeRoute() {
  const { status, user, error, refresh } = useAuth()

  if (status === 'loading') {
    return <div className="dashboard-route-loading">Checking your SupportOps access…</div>
  }
  if (status === 'error') {
    return (
      <div className="dashboard-route-loading">
        <p>{error}</p>
        <button onClick={refresh} type="button">Try again</button>
      </div>
    )
  }
  if (user?.role === 'agent') {
    return <Navigate replace to="/dashboard" />
  }
  if (user?.role === 'admin') {
    return <Navigate replace to="/admin" />
  }
  if (user?.role === 'customer') {
    return <Navigate replace to="/customer" />
  }
  return <LandingPage />
}

function RequireCustomer({ children }) {
  const { status, user, error, refresh } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <div className="dashboard-route-loading">Checking customer access…</div>
  }
  if (status === 'error') {
    return (
      <div className="dashboard-route-loading">
        <p>{error}</p>
        <button onClick={refresh} type="button">Try again</button>
      </div>
    )
  }
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`)
    return <Navigate replace to={`/login?next=${next}`} />
  }
  if (user.role !== 'customer') {
    return <Navigate replace to={user.role === 'agent' ? '/dashboard' : '/admin'} />
  }
  if (user.must_change_password) {
    return <Navigate replace to="/change-password" />
  }
  return children
}

function RequireAdmin({ children }) {
  const { status, user, error, refresh } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <div className="dashboard-route-loading">Checking administrator access…</div>
  }
  if (status === 'error') {
    return (
      <div className="dashboard-route-loading">
        <p>{error}</p>
        <button onClick={refresh} type="button">Try again</button>
      </div>
    )
  }
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`)
    return <Navigate replace to={`/login?role=admin&next=${next}`} />
  }
  if (user.role !== 'admin') {
    return <Navigate replace to={user.role === 'agent' ? '/dashboard' : '/'} />
  }
  if (user.must_change_password) {
    return <Navigate replace to="/change-password" />
  }
  return children
}

function RequireAgent({ children }) {
  const { status, user, error, refresh } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <div className="dashboard-route-loading">Checking your SupportOps access…</div>
  }
  if (status === 'error') {
    return (
      <div className="dashboard-route-loading">
        <p>{error}</p>
        <button onClick={refresh} type="button">Try again</button>
      </div>
    )
  }
  if (!user || user.role !== 'agent') {
    const next = encodeURIComponent(`${location.pathname}${location.search}`)
    return <Navigate replace to={`/login?role=agent&next=${next}`} />
  }
  if (user.must_change_password) {
    return <Navigate replace to="/change-password" />
  }
  return children
}

export default App
