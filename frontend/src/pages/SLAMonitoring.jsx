import { useEffect, useState } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import AgentPageLayout from '../components/AgentPageLayout'
import api from '../services/api'

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string' ? detail : 'SLA information could not be loaded.'
}

function formatRemaining(seconds) {
  if (seconds <= 0) return 'Past due'
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (hours >= 24) return `${Math.floor(hours / 24)}d ${hours % 24}h left`
  if (hours > 0) return `${hours}h ${minutes}m left`
  return `${minutes}m left`
}

function SLAMonitoring() {
  const [report, setReport] = useState(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [lastUpdated, setLastUpdated] = useState(null)
  const [escalatingId, setEscalatingId] = useState('')
  const [history, setHistory] = useState(null)

  async function loadReport() {
    setErrorMessage('')
    setIsRefreshing(true)
    try {
      const response = await api.get('/agents/sla')
      setReport(response.data)
      setLastUpdated(new Date())
    } catch (error) {
      setErrorMessage(getErrorMessage(error))
    } finally {
      setIsLoading(false)
      setIsRefreshing(false)
    }
  }

  useEffect(() => {
    let active = true
    api.get('/agents/sla')
      .then((response) => {
        if (active) {
          setReport(response.data)
          setLastUpdated(new Date())
        }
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

  async function escalate(ticketId) {
    setEscalatingId(ticketId)
    setErrorMessage('')
    try {
      await api.post(`/agents/sla/${encodeURIComponent(ticketId)}/escalate`)
      await loadReport()
    } catch (error) {
      setErrorMessage(getErrorMessage(error))
    } finally {
      setEscalatingId('')
    }
  }

  async function showHistory(ticketId) {
    setErrorMessage('')
    try {
      const response = await api.get(`/agents/sla/${encodeURIComponent(ticketId)}/history`)
      setHistory(response.data)
    } catch (error) {
      setErrorMessage(getErrorMessage(error))
    }
  }

  return (
    <AgentPageLayout
      activePage="sla"
      description="See first-response and resolution deadlines, find at-risk cases, and record escalations."
      eyebrow="SERVICE LEVELS"
      title="SLA Monitoring"
    >
      <div className="agent-feature-notice">
        Targets: {report?.targets.first_response_hours ?? 4} hours for first response and{' '}
        priority-based resolution targets. A ticket is at risk when one quarter or less of its
        current target time remains.
      </div>
      {errorMessage && <div aria-live="assertive" className="agent-feature-error">{errorMessage}</div>}
      {report && (
        <div className="agent-feature-stat-grid">
          <article className="agent-feature-stat"><span>Breached</span><strong>{report.counts.breached}</strong></article>
          <article className="agent-feature-stat"><span>At risk</span><strong>{report.counts.at_risk}</strong></article>
          <article className="agent-feature-stat"><span>Within SLA</span><strong>{report.counts.within_sla}</strong></article>
          <article className="agent-feature-stat"><span>Met</span><strong>{report.counts.met}</strong></article>
          <article className="agent-feature-stat"><span>Escalated</span><strong>{report.counts.escalated}</strong></article>
        </div>
      )}
      <section className="agent-feature-panel">
        <div className="agent-feature-panel-heading">
          <div>
            <h2>Active SLA queue</h2>
            <p>Breached and at-risk tickets are listed first.</p>
          </div>
          <button
            className="agent-feature-button secondary"
            disabled={isLoading || isRefreshing}
            onClick={loadReport}
            type="button"
          >
            <RefreshCw aria-hidden="true" className={isRefreshing ? 'agent-feature-refreshing' : ''} size={15} />
            {isRefreshing ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
        {lastUpdated && (
          <p aria-live="polite" className="agent-feature-refresh-status">
            {isRefreshing ? 'Updating SLA data…' : `Updated ${lastUpdated.toLocaleTimeString()}`}
          </p>
        )}
        {isLoading ? (
          <div className="agent-feature-empty">Loading SLA queue…</div>
        ) : report?.tickets.length ? (
          <div className="agent-feature-table-wrap">
            <table className="agent-feature-table">
              <thead>
                <tr>
                  <th>Ticket</th><th>Priority</th><th>Stage</th><th>Deadline</th><th>Time</th><th>Owner</th><th>Action</th>
                </tr>
              </thead>
              <tbody>
                {report.tickets.map((ticket) => (
                  <tr key={ticket.ticket_id}>
                    <td>
                      <span className="agent-feature-ticket-title">
                        <Link to={`/tickets/${encodeURIComponent(ticket.ticket_id)}`}>{ticket.subject}</Link>
                        <small>{ticket.ticket_id} · {ticket.customer_name}</small>
                      </span>
                    </td>
                    <td><span className={`agent-feature-badge ${ticket.priority.toLowerCase()}`}>{ticket.priority}</span></td>
                    <td>{ticket.sla_stage === 'first_response' ? 'First response' : 'Resolution'}</td>
                    <td>{new Date(ticket.sla_deadline).toLocaleString()}</td>
                    <td>
                      <span className={`agent-feature-badge ${ticket.sla_status.toLowerCase().replaceAll(' ', '-')}`}>
                        {ticket.sla_status === 'Breached'
                          ? 'Breached'
                          : formatRemaining(ticket.remaining_seconds)}
                      </span>
                    </td>
                    <td>{ticket.assigned_agent || 'Unassigned'}</td>
                    <td>
                      <div className="agent-sla-actions">
                        <button
                          className="agent-feature-button secondary agent-feature-small-button"
                          onClick={() => showHistory(ticket.ticket_id)}
                          type="button"
                        >
                          History
                        </button>
                        {ticket.is_escalated ? (
                          <span className="agent-feature-button secondary agent-feature-small-button agent-sla-escalation-control agent-sla-escalated">
                            Escalated
                          </span>
                        ) : (
                          <button
                            aria-label={`Escalate ${ticket.ticket_id}`}
                            className="agent-feature-button secondary agent-feature-small-button agent-sla-escalation-control"
                            disabled={escalatingId === ticket.ticket_id}
                            onClick={() => escalate(ticket.ticket_id)}
                            type="button"
                          >
                            <AlertTriangle aria-hidden="true" size={14} />
                            {escalatingId === ticket.ticket_id ? 'Saving…' : 'Escalate'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="agent-feature-empty">No active tickets need SLA tracking.</div>
        )}
      </section>
      {history && (
        <section className="agent-feature-panel">
          <div className="agent-feature-panel-heading">
            <div><h2>SLA history · {history.ticket_id}</h2><p>Recorded target, risk and ticket status changes.</p></div>
            <button className="agent-feature-button secondary" onClick={() => setHistory(null)} type="button">Close</button>
          </div>
          {history.history.length ? (
            <ul className="agent-feature-list">
              {history.history.map((event) => (
                <li key={event._id}>
                  {event.event_type.replaceAll('_', ' ')} · {event.status || 'Updated'} · {new Date(event.created_at).toLocaleString()}
                </li>
              ))}
            </ul>
          ) : <div className="agent-feature-empty">No SLA events have been recorded for this ticket.</div>}
        </section>
      )}
    </AgentPageLayout>
  )
}

export default SLAMonitoring
