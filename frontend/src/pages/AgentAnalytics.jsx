import { useEffect, useState } from 'react'
import AgentPageLayout from '../components/AgentPageLayout'
import api from '../services/api'

function formatDuration(value, unit) {
  return value === null || value === undefined ? '—' : `${value} ${unit}`
}

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string' ? detail : 'Agent analytics could not be loaded.'
}

function AgentAnalytics() {
  const [analytics, setAnalytics] = useState(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let active = true
    api.get('/agents/analytics')
      .then((response) => {
        if (active) setAnalytics(response.data)
      })
      .catch((error) => {
        if (active) setErrorMessage(getErrorMessage(error))
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const maxMonthlyVolume = Math.max(
    ...(analytics?.monthly_volume.map((item) => item.count) || [1]),
    1,
  )

  return (
    <AgentPageLayout
      activePage="analytics"
      description="Review team workload, response and resolution times, and recent ticket history."
      eyebrow="TEAM PERFORMANCE"
      title="Agent Analytics"
    >
      {errorMessage && <div aria-live="assertive" className="agent-feature-error">{errorMessage}</div>}
      {isLoading ? (
        <div className="agent-feature-empty">Loading performance data…</div>
      ) : analytics ? (
        <>
          <div className="agent-feature-stat-grid">
            <article className="agent-feature-stat"><span>Total tickets</span><strong>{analytics.total_tickets.toLocaleString()}</strong></article>
            <article className="agent-feature-stat"><span>Active</span><strong>{analytics.active_tickets.toLocaleString()}</strong></article>
            <article className="agent-feature-stat"><span>Avg. first response</span><strong>{formatDuration(analytics.average_first_response_minutes, 'min')}</strong></article>
            <article className="agent-feature-stat"><span>Avg. resolution</span><strong>{formatDuration(analytics.average_resolution_hours, 'hrs')}</strong></article>
          </div>

          <div className="agent-feature-two-column">
            <section className="agent-feature-panel">
              <h2>Ticket volume</h2>
              <p>Monthly ticket creation from the SupportOps database.</p>
              <div aria-label="Monthly ticket volume" className="agent-feature-volume">
                {analytics.monthly_volume.map((item) => (
                  <div className="agent-feature-volume-column" key={`${item.year}-${item.month}`}>
                    <strong>{item.count}</strong>
                    <span className="agent-feature-volume-track">
                      <i style={{ height: `${item.count ? Math.max(3, (item.count / maxMonthlyVolume) * 100) : 0}%` }} />
                    </span>
                    <small>{item.month}</small>
                  </div>
                ))}
              </div>
            </section>
            <section className="agent-feature-panel">
              <h2>Ticket status</h2>
              <div className="agent-feature-meter-list">
                {analytics.status_breakdown.length ? analytics.status_breakdown.map((status) => (
                  <div className="agent-feature-meter-row" key={status.name}>
                    <span>{status.name}</span>
                    <span className="agent-feature-meter-track">
                      <span style={{ width: `${analytics.total_tickets
                        ? (status.count / analytics.total_tickets) * 100
                        : 0}%` }} />
                    </span>
                    <strong>{status.count}</strong>
                  </div>
                )) : <p className="agent-feature-empty">No ticket statuses yet.</p>}
              </div>
            </section>
          </div>

          <section className="agent-feature-panel">
            <h2>Agent workload and performance</h2>
            <div className="agent-feature-table-wrap">
              <table className="agent-feature-table">
                <thead>
                  <tr>
                    <th>Agent</th><th>Assigned</th><th>Active</th><th>Resolved</th>
                    <th>Avg. response</th><th>Avg. resolution</th>
                  </tr>
                </thead>
                <tbody>
                  {analytics.agents.length ? analytics.agents.map((agent) => (
                    <tr key={agent.agent}>
                      <td><strong>{agent.agent}</strong></td>
                      <td>{agent.assigned_tickets}</td>
                      <td>{agent.active_tickets}</td>
                      <td>{agent.resolved_tickets}</td>
                      <td>{formatDuration(agent.average_first_response_minutes, 'min')}</td>
                      <td>{formatDuration(agent.average_resolution_hours, 'hrs')}</td>
                    </tr>
                  )) : <tr><td className="agent-feature-empty" colSpan="6">No agent ticket activity yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>

          <section className="agent-feature-panel">
            <h2>Recent ticket history</h2>
            <div className="agent-feature-table-wrap">
              <table className="agent-feature-table">
                <thead>
                  <tr><th>Ticket</th><th>Priority</th><th>Status</th><th>Assigned to</th><th>Created</th></tr>
                </thead>
                <tbody>
                  {analytics.ticket_history.length ? analytics.ticket_history.map((ticket) => (
                    <tr key={ticket.ticket_id}>
                      <td>
                        <span className="agent-feature-ticket-title">
                          <strong>{ticket.subject}</strong>
                          <small>{ticket.ticket_id}</small>
                        </span>
                      </td>
                      <td>{ticket.priority}</td>
                      <td>{ticket.status}</td>
                      <td>{ticket.assigned_agent || 'Unassigned'}</td>
                      <td>{new Date(ticket.created_at).toLocaleDateString()}</td>
                    </tr>
                  )) : <tr><td className="agent-feature-empty" colSpan="5">No tickets have been recorded yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}
    </AgentPageLayout>
  )
}

export default AgentAnalytics
