import { useEffect, useMemo, useState } from 'react'
import {
  ArrowLeft,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Copy,
  FileText,
  MessageCircle,
  Paperclip,
  Send,
  Search,
  UserRound,
} from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import WorkspaceNavbar from '../components/WorkspaceNavbar'
import { useAuth } from '../auth/useAuth'
import api from '../services/api'
import './CreateTicket.css'
import './Tickets.css'
import './TicketDetails.css'

function getInitials(name) {
  return (name || 'Customer')
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()
}

function formatDate(value) {
  if (!value) return 'Not recorded'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Not recorded'
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string'
    ? detail
    : 'Ticket details could not be loaded. Check the SupportOps API and database connection.'
}

function TicketDetails() {
  const { ticketId } = useParams()
  const [detailResult, setDetailResult] = useState(null)
  const [queue, setQueue] = useState([])
  const [queueError, setQueueError] = useState('')
  const [queueSearch, setQueueSearch] = useState('')
  const [copyMessage, setCopyMessage] = useState('')
  const [actionError, setActionError] = useState('')
  const [replyBody, setReplyBody] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const { user } = useAuth()
  const currentAgent = user?.full_name || ''

  useEffect(() => {
    const controller = new AbortController()
    const requestedTicketId = ticketId

    api
      .get(`/tickets/${encodeURIComponent(requestedTicketId)}`, {
        signal: controller.signal,
      })
      .then((response) => {
        setDetailResult({ ticketId: requestedTicketId, ticket: response.data })
      })
      .catch((error) => {
        if (controller.signal.aborted) return
        setDetailResult({
          ticketId: requestedTicketId,
          error: getErrorMessage(error),
        })
      })

    return () => controller.abort()
  }, [ticketId])

  useEffect(() => {
    const controller = new AbortController()
    api
      .get('/tickets', { signal: controller.signal })
      .then((response) => setQueue(response.data.tickets))
      .catch((error) => {
        if (!controller.signal.aborted) setQueueError(getErrorMessage(error))
      })
    return () => controller.abort()
  }, [])

  const currentResult = detailResult?.ticketId === ticketId ? detailResult : null
  const ticket = currentResult?.ticket
  const detailError = currentResult?.error
  const filteredQueue = useMemo(() => {
    const query = queueSearch.trim().toLowerCase()
    const matches = queue.filter((item) =>
      [item.ticket_id, item.subject, item.customer_name]
        .filter(Boolean)
        .some((value) => value.toLowerCase().includes(query)),
    )
    const selectedIndex = matches.findIndex((item) => item.ticket_id === ticketId)
    const start = selectedIndex < 0
      ? 0
      : Math.min(Math.max(0, selectedIndex - 5), Math.max(0, matches.length - 12))
    return matches.slice(start, start + 12)
  }, [queue, queueSearch, ticketId])

  async function saveTicketChanges(changes) {
    setIsSaving(true)
    setActionError('')
    try {
      const response = await api.patch(`/tickets/${encodeURIComponent(ticketId)}`, changes)
      setDetailResult({ ticketId, ticket: response.data })
    } catch (error) {
      setActionError(getErrorMessage(error))
    } finally {
      setIsSaving(false)
    }
  }

  async function saveReply(event) {
    event.preventDefault()
    if (!currentAgent || !replyBody.trim()) return

    setIsSaving(true)
    setActionError('')
    try {
      const response = await api.post(
        `/tickets/${encodeURIComponent(ticketId)}/messages`,
        { body: replyBody.trim() },
      )
      setDetailResult({ ticketId, ticket: response.data })
      setReplyBody('')
    } catch (error) {
      setActionError(getErrorMessage(error))
    } finally {
      setIsSaving(false)
    }
  }

  async function copyTicketId() {
    if (!navigator.clipboard?.writeText) {
      setCopyMessage('Copy is unavailable in this browser.')
      return
    }

    try {
      await navigator.clipboard.writeText(ticketId)
      setCopyMessage('Ticket ID copied.')
    } catch {
      setCopyMessage('Could not copy the ticket ID.')
    }
  }

  return (
    <div className="create-ticket-page tickets-page ticket-detail-page">
      <WorkspaceNavbar activePage="tickets" />

      <div className="create-ticket-main">
        <header className="create-ticket-topbar">
          <div className="create-ticket-breadcrumb">
            <Link to="/dashboard">Workspace</Link>
            <ChevronRight aria-hidden="true" size={15} />
            <Link to="/tickets">Tickets</Link>
            <ChevronRight aria-hidden="true" size={15} />
            <strong>{ticketId}</strong>
          </div>
          <Link className="create-ticket-back-link" to="/tickets">
            <ArrowLeft aria-hidden="true" size={14} /> Back to tickets
          </Link>
        </header>

        <main className="create-ticket-content ticket-detail-content">
          {!currentResult && (
            <div aria-live="polite" className="tickets-state-card">
              <span className="tickets-spinner" />
              <strong>Loading ticket details…</strong>
            </div>
          )}

          {detailError && (
            <div aria-live="assertive" className="tickets-state-card tickets-error">
              <FileText aria-hidden="true" size={20} />
              <span>
                <strong>Ticket details are unavailable</strong>
                <small>{detailError}</small>
              </span>
              <Link to="/tickets">Return to tickets</Link>
            </div>
          )}

          {ticket && (
            <>
              <header className="ticket-detail-heading">
                <div>
                  <span className="create-ticket-eyebrow">TICKET DETAILS</span>
                  <h1>{ticket.subject || 'Untitled ticket'}</h1>
                  <div className="ticket-detail-heading-meta">
                    <span>{ticket.ticket_id}</span>
                    <span className={`tickets-status ${ticket.status.toLowerCase().replaceAll(' ', '-')}`}>
                      {ticket.status}
                    </span>
                    <span className={`tickets-priority ${ticket.priority.toLowerCase()}`}>
                      {ticket.priority} priority
                    </span>
                    <span className="ticket-source-badge">
                      {ticket.source === 'manual' ? 'Agent-created ticket' : 'Customer ticket'}
                    </span>
                  </div>
                </div>
                <div className="ticket-detail-actions">
                  <button onClick={copyTicketId} type="button">
                    <Copy aria-hidden="true" size={15} />
                    Copy ID
                  </button>
                  <Link to="/tickets">Ticket queue</Link>
                  {copyMessage && <span aria-live="polite">{copyMessage}</span>}
                </div>
              </header>

              <div className="ticket-detail-grid">
                <aside aria-label="Ticket queue" className="ticket-detail-queue">
                  <div className="ticket-detail-panel-heading">
                    <div>
                      <h2>Ticket queue</h2>
                      <p>{queue.length.toLocaleString()} tickets</p>
                    </div>
                    <Link aria-label="View all tickets" to="/tickets">
                      <ChevronRight aria-hidden="true" size={18} />
                    </Link>
                  </div>

                  <label className="ticket-detail-queue-search">
                    <Search aria-hidden="true" size={15} />
                    <span className="visually-hidden">Search ticket queue</span>
                    <input
                      onChange={(event) => setQueueSearch(event.target.value)}
                      placeholder="Search tickets…"
                      type="search"
                      value={queueSearch}
                    />
                  </label>

                  {queueError ? (
                    <p className="ticket-detail-queue-message">{queueError}</p>
                  ) : (
                    <nav aria-label="Tickets" className="ticket-detail-queue-list">
                      {filteredQueue.map((item) => (
                        <Link
                          aria-current={item.ticket_id === ticket.ticket_id ? 'page' : undefined}
                          className={`ticket-detail-queue-item${item.ticket_id === ticket.ticket_id ? ' active' : ''}`}
                          key={item.ticket_id}
                          to={`/tickets/${encodeURIComponent(item.ticket_id)}`}
                        >
                          <span className="ticket-detail-queue-topline">
                            <strong>{item.ticket_id}</strong>
                            <span>{formatDate(item.created_at)}</span>
                          </span>
                          <span className="ticket-detail-queue-subject">{item.subject}</span>
                          <span className="ticket-detail-queue-customer">{item.customer_name}</span>
                        </Link>
                      ))}
                      {!filteredQueue.length && (
                        <p className="ticket-detail-queue-message">No tickets match that search.</p>
                      )}
                    </nav>
                  )}
                </aside>

                <section aria-label="Customer conversation" className="ticket-detail-conversation">
                  <div className="ticket-detail-conversation-heading">
                    <div>
                      <span className="ticket-detail-section-kicker">CONVERSATION</span>
                      <h2>{ticket.customer_name}</h2>
                    </div>
                  </div>

                  <div className="ticket-detail-message-list">
                    <div className="ticket-detail-message-date">
                      <span>{formatDate(ticket.created_at)}</span>
                    </div>
                    <article className="ticket-detail-message customer">
                      <span aria-hidden="true" className="ticket-detail-avatar">
                        {getInitials(ticket.customer_name)}
                      </span>
                      <div className="ticket-detail-message-body">
                        <div className="ticket-detail-message-meta">
                          <strong>{ticket.customer_name}</strong>
                          <span>Customer · {formatDate(ticket.created_at)}</span>
                        </div>
                        <p>{ticket.description || 'No original message was provided for this ticket.'}</p>
                        {ticket.attachments?.length > 0 && (
                          <div className="ticket-detail-attachments">
                            {ticket.attachments.map((attachment) => (
                              <a
                                aria-label={`Open ${attachment.filename}`}
                                href={attachment.file_id
                                  ? api.getUri({ url: `/tickets/${encodeURIComponent(ticket.ticket_id)}/attachments/${encodeURIComponent(attachment.file_id)}` })
                                  : undefined}
                                key={attachment.file_id || attachment.filename}
                                rel="noreferrer"
                                target="_blank"
                              >
                                <Paperclip aria-hidden="true" size={14} />
                                {attachment.filename}
                              </a>
                            ))}
                          </div>
                        )}
                      </div>
                    </article>

                    {ticket.resolution_summary && (
                      <article className="ticket-detail-resolution">
                        <CheckCircle2 aria-hidden="true" size={18} />
                        <div>
                          <strong>Resolution summary</strong>
                          <p>{ticket.resolution_summary}</p>
                          {ticket.resolved_at && <small>{formatDate(ticket.resolved_at)}</small>}
                        </div>
                      </article>
                    )}

                    {ticket.messages?.map((message) => {
                      const isCustomerReply = message.author_role === 'customer'
                        || (!message.author_role && message.author === ticket.customer_name)
                      const isInternal = message.internal === true
                      return (
                        <article className={`ticket-detail-message${isInternal ? ' internal' : isCustomerReply ? ' customer' : ' agent'}`} key={message.message_id}>
                          <span aria-hidden="true" className="ticket-detail-avatar">
                            {getInitials(message.author)}
                          </span>
                          <div className="ticket-detail-message-body">
                            <div className="ticket-detail-message-meta">
                              <strong>{message.author}</strong>
                              <span>{isInternal ? 'Internal note · Not visible to customer' : isCustomerReply ? 'Customer' : 'Agent reply'} · {formatDate(message.created_at)}</span>
                            </div>
                            <p>{message.body}</p>
                          </div>
                        </article>
                      )
                    })}

                    {!ticket.resolution_summary && !ticket.messages?.length && (
                      <div className="ticket-detail-no-replies">
                        <MessageCircle aria-hidden="true" size={17} />
                        <span>
                          <strong>No replies have been saved yet</strong>
                          <small>
                            Start the conversation by saving a reply to this ticket.
                          </small>
                        </span>
                      </div>
                    )}
                  </div>

                  <form className="ticket-detail-reply" onSubmit={saveReply}>
                    <div className="ticket-detail-reply-heading">
                      <label htmlFor="ticket-reply">Reply to customer</label>
                    </div>
                    <textarea
                      id="ticket-reply"
                      maxLength={10000}
                      onChange={(event) => setReplyBody(event.target.value)}
                      placeholder="Write a helpful response…"
                      rows={4}
                      value={replyBody}
                    />
                    <div className="ticket-detail-reply-footer">
                      <button
                        disabled={!currentAgent || !replyBody.trim() || isSaving}
                        type="submit"
                      >
                        <Send aria-hidden="true" size={14} />
                        {isSaving
                          ? 'Sending…'
                          : 'Send reply'}
                      </button>
                    </div>
                    {actionError && <p aria-live="assertive" className="ticket-detail-action-error">{actionError}</p>}
                  </form>
                </section>

                <aside aria-label="Ticket information" className="ticket-detail-inspector">
                  <section className="ticket-detail-info-panel">
                    <div className="ticket-detail-panel-heading">
                      <div>
                        <h2>Ticket details</h2>
                        <p>Ownership and service context</p>
                      </div>
                      <FileText aria-hidden="true" size={18} />
                    </div>
                    <dl className="ticket-detail-fields">
                      <div>
                        <dt><UserRound aria-hidden="true" size={14} /> Customer</dt>
                        <dd>{ticket.customer_name}</dd>
                      </div>
                      <div>
                        <dt>Assigned to</dt>
                        <dd>{ticket.assigned_agent || 'Awaiting admin assignment'}</dd>
                      </div>
                      <div>
                        <dt>Category</dt>
                        <dd>{ticket.category}</dd>
                      </div>
                      <div>
                        <dt>Priority</dt>
                        <dd>
                          <select
                            aria-label="Set ticket priority"
                            className="ticket-detail-edit-select"
                            disabled={isSaving}
                            onChange={(event) => saveTicketChanges({ priority: event.target.value })}
                            value={ticket.priority}
                          >
                            {['Critical', 'High', 'Medium', 'Low'].map((priority) => (
                              <option key={priority} value={priority}>{priority}</option>
                            ))}
                          </select>
                        </dd>
                      </div>
                      <div>
                        <dt>Status</dt>
                        <dd>
                          <select
                            aria-label="Set ticket status"
                            className="ticket-detail-edit-select"
                            disabled={isSaving}
                            onChange={(event) => saveTicketChanges({ status: event.target.value })}
                            value={ticket.status}
                          >
                            {['Open', 'In Progress', 'Waiting for Customer', 'Resolved', 'Closed'].map((status) => (
                              <option key={status} value={status}>{status}</option>
                            ))}
                          </select>
                        </dd>
                      </div>
                      <div>
                        <dt><Clock3 aria-hidden="true" size={14} /> Created</dt>
                        <dd>{formatDate(ticket.created_at)}</dd>
                      </div>
                      <div>
                        <dt>First response</dt>
                        <dd>{formatDate(ticket.first_response_at)}</dd>
                      </div>
                      {ticket.customer_satisfaction && (
                        <div>
                          <dt>Customer rating</dt>
                          <dd>{ticket.customer_satisfaction} / 5</dd>
                        </div>
                      )}
                    </dl>
                    {actionError && <p aria-live="assertive" className="ticket-detail-action-error">{actionError}</p>}
                  </section>
                </aside>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  )
}

export default TicketDetails
