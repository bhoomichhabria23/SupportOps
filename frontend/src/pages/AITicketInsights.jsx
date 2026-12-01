import { useEffect, useMemo, useState } from 'react'
import { ArrowRight, Sparkles } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import AgentPageLayout from '../components/AgentPageLayout'
import api from '../services/api'

function getErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function AITicketInsights() {
  const location = useLocation()
  const requestedTicketId = new URLSearchParams(location.search).get('ticket_id') || ''
  const [tickets, setTickets] = useState([])
  const [ticketId, setTicketId] = useState(requestedTicketId)
  const [insights, setInsights] = useState(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [isDrafting, setIsDrafting] = useState(false)

  useEffect(() => {
    let active = true
    api.get('/tickets')
      .then((response) => {
        if (!active) return
        const items = response.data.tickets || []
        setTickets(items)
        if (!requestedTicketId && items.length) setTicketId(items[0].ticket_id)
      })
      .catch((error) => {
        if (active) {
          setErrorMessage(getErrorMessage(error, 'Tickets could not be loaded.'))
        }
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => {
      active = false
    }
  }, [requestedTicketId])

  const selectedTicket = useMemo(
    () => tickets.find((ticket) => ticket.ticket_id === ticketId),
    [tickets, ticketId],
  )

  async function analyzeTicket() {
    if (!ticketId) return
    setIsAnalyzing(true)
    setErrorMessage('')
    setSuccessMessage('')
    setInsights(null)
    try {
      const response = await api.post(
        `/tickets/${encodeURIComponent(ticketId)}/insights`,
        {},
        { timeout: 45000 },
      )
      setInsights(response.data)
    } catch (error) {
      setErrorMessage(getErrorMessage(error, 'AI insights could not be generated. Try again.'))
    } finally {
      setIsAnalyzing(false)
    }
  }

  async function createReplyDraft() {
    if (!ticketId) return
    setIsDrafting(true)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const response = await api.post(
        `/tickets/${encodeURIComponent(ticketId)}/ai-drafts`,
        {},
        { timeout: 45000 },
      )
      setSuccessMessage(`Draft for ${response.data.ticket_id} is ready for human review.`)
    } catch (error) {
      setErrorMessage(getErrorMessage(error, 'A reply draft could not be generated. Try again.'))
    } finally {
      setIsDrafting(false)
    }
  }

  return (
    <AgentPageLayout
      activePage="aiInsights"
      description="Classify a ticket, understand its tone, and get practical next steps."
      eyebrow="AI-ASSISTED TRIAGE"
      title="AI Ticket Insights"
    >
      <section className="agent-feature-panel">
        <div className="agent-feature-toolbar">
          <label className="agent-feature-field" htmlFor="insights-ticket">
            Select a ticket
            <select
              id="insights-ticket"
              onChange={(event) => {
                setTicketId(event.target.value)
                setInsights(null)
                setSuccessMessage('')
              }}
              value={ticketId}
            >
              <option value="">Choose a ticket</option>
              {tickets.map((ticket) => (
                <option key={ticket.ticket_id} value={ticket.ticket_id}>
                  {ticket.ticket_id} · {ticket.subject}
                </option>
              ))}
            </select>
          </label>
          <div className="agent-feature-actions">
            <button
              className="agent-feature-button"
              disabled={!ticketId || isLoading || isAnalyzing}
              onClick={analyzeTicket}
              type="button"
            >
              <Sparkles aria-hidden="true" size={16} />
              {isAnalyzing ? 'Analyzing…' : 'Analyze ticket'}
            </button>
            <button
              className="agent-feature-button secondary"
              disabled={!ticketId || isLoading || isDrafting}
              onClick={createReplyDraft}
              type="button"
            >
              {isDrafting ? 'Drafting…' : 'Create reply draft'}
            </button>
          </div>
        </div>
        {selectedTicket && (
          <p>
            {selectedTicket.category} · {selectedTicket.priority} priority · {selectedTicket.status}
          </p>
        )}
      </section>

      {errorMessage && <div aria-live="assertive" className="agent-feature-error">{errorMessage}</div>}
      {successMessage && (
        <div aria-live="polite" className="agent-feature-success">
          {successMessage} <Link to="/ai-review">Open response review <ArrowRight size={14} /></Link>
        </div>
      )}
      {isLoading && <div className="agent-feature-empty">Loading tickets…</div>}
      {!isLoading && tickets.length === 0 && (
        <div className="agent-feature-empty">No tickets are available to analyze.</div>
      )}
      {insights && (
        <div className="agent-feature-layout">
          <section className="agent-feature-panel">
            <div className="agent-feature-panel-heading">
              <div>
                <span className="create-ticket-eyebrow">{insights.ticket_id}</span>
                <h2>AI ticket summary</h2>
              </div>
              <span className="agent-feature-badge">{insights.analysis.sentiment} sentiment</span>
            </div>
            <p>{insights.analysis.summary}</p>
            <div className="agent-feature-tag-row">
              <span className="agent-feature-badge">{insights.analysis.category}</span>
              <span className={`agent-feature-badge ${insights.analysis.priority.toLowerCase()}`}>
                {insights.analysis.priority} priority
              </span>
              <span className="agent-feature-badge">Urgency: {insights.analysis.urgency}</span>
            </div>
            <div className="agent-feature-tag-row">
              {(insights.analysis.tags || []).map((tag) => (
                <span className="agent-feature-badge" key={tag}>{tag}</span>
              ))}
            </div>
          </section>
          <section className="agent-feature-panel">
            <h2>Recommended next steps</h2>
            <ol className="agent-feature-list">
              {insights.analysis.recommendations.map((recommendation, index) => (
                <li key={`${index}-${recommendation}`}>{recommendation}</li>
              ))}
            </ol>
          </section>
          <section className="agent-feature-panel">
            <h2>Similar tickets</h2>
            {insights.analysis.duplicate_matches?.length ? (
              <ul className="agent-feature-list">
                {insights.analysis.duplicate_matches.map((match) => (
                  <li key={match.ticket_id}>
                    <Link to={`/tickets/${encodeURIComponent(match.ticket_id)}`}>
                      {match.ticket_id} · {match.subject}
                    </Link>
                    {' '}({Math.round(match.similarity * 100)}% similar · {match.status})
                  </li>
                ))}
              </ul>
            ) : <p>No similar saved tickets were found.</p>}
          </section>
        </div>
      )}
    </AgentPageLayout>
  )
}

export default AITicketInsights
