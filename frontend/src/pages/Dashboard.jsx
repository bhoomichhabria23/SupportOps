import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  ChevronRight,
  Clock3,
  MessageCircle,
  Search,
  ShieldCheck,
  Ticket,
  Users,
} from 'lucide-react'
import WorkspaceNavbar from '../components/WorkspaceNavbar'
import api from '../services/api'
import './Dashboard.css'

const CATEGORY_COLORS = [
  '#bd6848',
  '#d5a44c',
  '#77845b',
  '#4e6b52',
  '#a77b54',
  '#92715a',
  '#a4a477',
  '#c48a70',
]

async function requestDashboardData() {
  try {
    const response = await api.get('/agents/overview')
    return response.data
  } catch (error) {
    const detail = error.response?.data?.detail
    throw new Error(
      typeof detail === 'string'
        ? detail
        : 'Agent dashboard data could not be loaded. Start the SupportOps API and check the MongoDB connection.',
    )
  }
}

function formatDate(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('en', {
    month: 'short',
    day: 'numeric',
  }).format(new Date(value))
}

function formatDateTime(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('en', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(value))
}

function MetricCard({ detail, icon: Icon, label, value }) {
  return (
    <article className="dashboard-metric">
      <div className="dashboard-metric-heading">
        <span className="dashboard-metric-icon">
          <Icon aria-hidden="true" size={18} />
        </span>
        <span>{label}</span>
      </div>
      <strong className="dashboard-metric-value">{value}</strong>
      <span className="dashboard-metric-detail">{detail}</span>
    </article>
  )
}

function DonutChart({ categories }) {
  const circumference = 2 * Math.PI * 62
  const total = categories.reduce((sum, category) => sum + category.count, 0)
  const segments = categories.map((category, index) => {
    const countBefore = categories
      .slice(0, index)
      .reduce((sum, earlierCategory) => sum + earlierCategory.count, 0)
    const length = (category.count / total) * circumference
    return {
      color: CATEGORY_COLORS[index % CATEGORY_COLORS.length],
      key: category.name,
      length,
      offset: (countBefore / total) * circumference,
    }
  })

  return (
    <svg
      aria-label="Tickets grouped by category"
      className="category-donut-svg"
      role="img"
      viewBox="0 0 180 180"
    >
      <circle
        cx="90"
        cy="90"
        fill="none"
        r="62"
        stroke="#e1dac6"
        strokeWidth="25"
      />
      {segments.map((segment) => (
        <circle
          cx="90"
          cy="90"
          fill="none"
          key={segment.key}
          r="62"
          stroke={segment.color}
          strokeDasharray={`${segment.length} ${circumference - segment.length}`}
          strokeDashoffset={-segment.offset}
          strokeWidth="25"
          transform="rotate(-90 90 90)"
        />
      ))}
    </svg>
  )
}

function MonthlyVolumeChart({ data }) {
  const maximumCount = Math.max(...data.map((month) => month.count), 1)

  return (
    <div
      aria-label="Ticket volume by month"
      className="volume-chart-columns"
      role="img"
    >
      {data.map((month) => (
        <div className="volume-chart-column" key={`${month.year}-${month.month}`}>
          <span className="volume-chart-count">{month.count}</span>
          <div className="volume-chart-track">
            <span
              style={{ height: `${month.count ? Math.max(2, (month.count / maximumCount) * 100) : 0}%` }}
            />
          </div>
          <span className="volume-chart-month">{month.month}</span>
        </div>
      ))}
    </div>
  )
}

function Dashboard() {
  const [dashboardData, setDashboardData] = useState(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [searchQuery, setSearchQuery] = useState('')

  const loadDashboard = useCallback(async () => {
    setIsLoading(true)
    setErrorMessage('')
    try {
      setDashboardData(await requestDashboardData())
    } catch (error) {
      setErrorMessage(error.message)
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    let isActive = true
    requestDashboardData()
      .then((data) => {
        if (isActive) setDashboardData(data)
      })
      .catch((error) => {
        if (isActive) setErrorMessage(error.message)
      })
      .finally(() => {
        if (isActive) setIsLoading(false)
      })
    return () => {
      isActive = false
    }
  }, [])

  const filteredQueue = useMemo(() => {
    if (!dashboardData) return []
    const query = searchQuery.trim().toLowerCase()
    if (!query) return dashboardData.priority_queue
    return dashboardData.priority_queue.filter((ticket) =>
      [
        ticket.ticket_id,
        ticket.subject,
        ticket.customer_name,
        ticket.category,
        ticket.assigned_agent,
      ]
        .filter(Boolean)
        .some((value) => value.toLowerCase().includes(query)),
    )
  }, [dashboardData, searchQuery])

  return (
    <div className="dashboard-page">
      <WorkspaceNavbar activePage="dashboard" />

      <div className="dashboard-main">
        <header className="dashboard-topbar">
          <div className="dashboard-breadcrumb">
            <span>Workspace</span>
            <ChevronRight aria-hidden="true" size={15} />
            <strong>Dashboard</strong>
          </div>
        </header>

        <main className="dashboard-content" id="overview">
          <div className="dashboard-page-heading">
            <div>
              <span className="dashboard-eyebrow">SUPPORT OPERATIONS</span>
              <h1>Agent dashboard</h1>
              <p>Assigned tickets, urgent cases, pending responses, and SLA alerts.</p>
            </div>
            {dashboardData && (
              <div className="dashboard-record-count">
                <Ticket aria-hidden="true" size={16} />
                <span>
                  <strong>{dashboardData.total_tickets.toLocaleString()}</strong>
                  tickets tracked
                </span>
              </div>
            )}
          </div>

          {isLoading && (
            <div aria-live="polite" className="dashboard-state-card">
              <span className="dashboard-loader" />
              <strong>Loading your agent dashboard…</strong>
            </div>
          )}

          {!isLoading && errorMessage && (
            <div aria-live="assertive" className="dashboard-state-card dashboard-error">
              <div>
                <strong>Agent dashboard data is unavailable</strong>
                <p>{errorMessage}</p>
              </div>
              <button className="dashboard-retry" onClick={loadDashboard} type="button">
                Try again <ArrowUpRight aria-hidden="true" size={15} />
              </button>
            </div>
          )}

          {!isLoading && !errorMessage && dashboardData && (
            <>
              <section aria-label="Support metrics" className="dashboard-metric-grid">
                <MetricCard
                  detail={`Active tickets assigned to ${dashboardData.agent_name}`}
                  icon={Ticket}
                  label="Assigned tickets"
                  value={dashboardData.metrics.assigned_tickets.toLocaleString()}
                />
                <MetricCard
                  detail="Critical and high-priority active tickets"
                  icon={ShieldCheck}
                  label="Urgent cases"
                  value={dashboardData.metrics.urgent_cases.toLocaleString()}
                />
                <MetricCard
                  detail="Active tickets without a recorded first response"
                  icon={MessageCircle}
                  label="Pending responses"
                  value={dashboardData.metrics.pending_responses.toLocaleString()}
                />
                <MetricCard
                  detail="Active tickets at risk or past their SLA deadline"
                  icon={Clock3}
                  label="SLA alerts"
                  value={dashboardData.metrics.sla_alerts.toLocaleString()}
                />
              </section>

              <div className="dashboard-panel-grid">
                <section aria-labelledby="queue-title" className="dashboard-panel queue-panel" id="queue">
                  <div className="dashboard-panel-heading">
                    <div>
                      <span className="panel-kicker">NEEDS ATTENTION</span>
                      <h2 id="queue-title">Priority queue</h2>
                    </div>
                    <span className="panel-count">{dashboardData.priority_queue.length}</span>
                  </div>
                  <label className="queue-search">
                    <Search aria-hidden="true" size={16} />
                    <input
                      onChange={(event) => setSearchQuery(event.target.value)}
                      placeholder="Search tickets"
                      type="search"
                      value={searchQuery}
                    />
                  </label>
                  <div className="queue-list">
                    {filteredQueue.map((ticket) => (
                      <article className="queue-ticket" key={ticket.ticket_id}>
                        <span className={`queue-priority-mark ${ticket.priority.toLowerCase()}`} />
                        <div className="queue-ticket-main">
                          <div className="queue-ticket-topline">
                            <span>{ticket.ticket_id}</span>
                            <span className={`priority-chip ${ticket.priority.toLowerCase()}`}>
                              {ticket.priority}
                            </span>
                          </div>
                          <strong>{ticket.subject}</strong>
                          <span className="queue-ticket-meta">
                            {ticket.customer_name} <i /> {ticket.category}
                          </span>
                          <div className="queue-ticket-bottom">
                            <span className={`sla-chip ${ticket.sla_status.toLowerCase().replaceAll(' ', '-')}`}>
                              {ticket.sla_status}
                            </span>
                            <span>{ticket.assigned_agent || 'Unassigned'}</span>
                          </div>
                        </div>
                      </article>
                    ))}
                    {filteredQueue.length === 0 && (
                      <p className="queue-empty">
                        {searchQuery
                          ? 'No tickets match that search.'
                          : 'There are no active tickets in the queue.'}
                      </p>
                    )}
                  </div>
                </section>

                <section
                  aria-labelledby="activity-title"
                  className="dashboard-panel activity-panel"
                  id="activity"
                >
                  <div className="dashboard-panel-heading">
                    <div>
                      <span className="panel-kicker">FROM TICKET TIMESTAMPS</span>
                      <h2 id="activity-title">Recent activity</h2>
                    </div>
                    <Activity aria-hidden="true" className="panel-heading-icon" size={18} />
                  </div>
                  <div className="activity-list">
                    {dashboardData.activity_feed.length ? dashboardData.activity_feed.map((activity) => (
                      <article className="activity-item" key={activity.id}>
                        <span className={`activity-marker ${activity.event_type}`}>
                          {activity.event_type === 'reply' ? (
                            <MessageCircle aria-hidden="true" size={13} />
                          ) : activity.event_type === 'resolved' ? (
                            <CheckCircle2 aria-hidden="true" size={13} />
                          ) : (
                            <Ticket aria-hidden="true" size={13} />
                          )}
                        </span>
                        <div className="activity-copy">
                          <p>
                            <strong>{activity.actor}</strong> {activity.action}
                          </p>
                          <span className="activity-subject">
                            {activity.ticket_id} · {activity.subject}
                          </span>
                          <time dateTime={activity.timestamp}>
                            {formatDateTime(activity.timestamp)}
                          </time>
                        </div>
                      </article>
                    )) : <p className="panel-footnote">No ticket activity yet.</p>}
                  </div>
                </section>

                <section
                  aria-labelledby="analytics-title"
                  className="dashboard-panel analytics-panel"
                  id="analytics"
                >
                  <div className="dashboard-panel-heading">
                    <div>
                      <span className="panel-kicker">TICKET DATA</span>
                      <h2 id="analytics-title">Quick stats</h2>
                    </div>
                    <BarChart3 aria-hidden="true" className="panel-heading-icon" size={18} />
                  </div>
                  <div className="chart-section">
                    <div className="chart-heading">
                      <strong>Tickets by category</strong>
                      <span>All records</span>
                    </div>
                    <div className="category-chart">
                      <DonutChart categories={dashboardData.tickets_by_category} />
                      <div className="donut-center">
                        <strong>{dashboardData.total_tickets.toLocaleString()}</strong>
                        <span>tickets</span>
                      </div>
                    </div>
                    <div className="category-legend">
                      {dashboardData.tickets_by_category.length ? dashboardData.tickets_by_category.map((category, index) => (
                        <span key={category.name}>
                          <i style={{ backgroundColor: CATEGORY_COLORS[index % CATEGORY_COLORS.length] }} />
                          {category.name}
                          <strong>{category.count}</strong>
                        </span>
                      )) : <p className="panel-footnote">No ticket categories yet.</p>}
                    </div>
                  </div>
                  <div className="chart-section volume-chart-section">
                    <div className="chart-heading">
                      <strong>Ticket volume</strong>
                      <span>By month</span>
                    </div>
                    <MonthlyVolumeChart data={dashboardData.volume_by_month} />
                  </div>
                </section>
              </div>

              <section
                aria-labelledby="customers-title"
                className="dashboard-panel customers-panel"
                id="customers"
              >
                <div className="dashboard-panel-heading">
                  <div>
                    <span className="panel-kicker">CUSTOMER ACTIVITY</span>
                    <h2 id="customers-title">Recently active customers</h2>
                  </div>
                  <Users aria-hidden="true" className="panel-heading-icon" size={18} />
                </div>
                <div className="customer-grid">
                  {dashboardData.recent_customers.length ? dashboardData.recent_customers.map((customer, index) => (
                    <article className="customer-card" key={customer.customer_id}>
                      <span className={`customer-avatar customer-avatar-${index % 4}`}>
                        {customer.customer_name
                          .split(/\s+/)
                          .slice(0, 2)
                          .map((part) => part[0])
                          .join('')}
                      </span>
                      <span className="customer-card-info">
                        <strong>{customer.customer_name}</strong>
                        <small>
                          {customer.ticket_count} {customer.ticket_count === 1 ? 'ticket' : 'tickets'}
                        </small>
                      </span>
                      <time dateTime={customer.last_ticket_at}>
                        {formatDate(customer.last_ticket_at)}
                      </time>
                    </article>
                  )) : <p className="panel-footnote">No customer activity yet.</p>}
                </div>
              </section>
              <p className="dashboard-data-disclaimer">
                SLA alerts use the configured 4-hour first-response and 24-hour resolution targets.
              </p>
            </>
          )}
        </main>
      </div>
    </div>
  )
}

export default Dashboard
