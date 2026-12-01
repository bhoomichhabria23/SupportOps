import { useEffect, useMemo, useState } from 'react'
import {
  ArrowDown,
  ArrowDownWideNarrow,
  ArrowUp,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Clock3,
  Download,
  Plus,
  RefreshCw,
  Rows3,
  Search,
  Ticket as TicketIcon,
  Trash2,
  X,
} from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import api from '../services/api'
import WorkspaceNavbar from '../components/WorkspaceNavbar'
import { useAuth } from '../auth/useAuth'
import './CreateTicket.css'
import './Tickets.css'

const pageSize = 20
const statuses = ['Open', 'In Progress', 'Waiting for Customer', 'Resolved', 'Closed']
const priorities = ['Critical', 'High', 'Medium', 'Low']

function getInitials(name) {
  if (!name) return '—'
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()
}

function exportTickets(tickets) {
  const headers = [
    'Ticket ID',
    'Subject',
    'Customer',
    'Status',
    'Priority',
    'Assignee',
    'Category',
    'Channel',
    'Source',
  ]
  const escapeCell = (value) => `"${String(value ?? '').replaceAll('"', '""')}"`
  const rows = tickets.map((ticket) => [
    ticket.ticket_id,
    ticket.subject,
    ticket.customer_name,
    ticket.status,
    ticket.priority,
    ticket.assigned_agent || 'Unassigned',
    ticket.category,
    ticket.channel,
    ticket.source,
  ])
  const csv = [headers, ...rows].map((row) => row.map(escapeCell).join(',')).join('\r\n')
  const downloadUrl = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const downloadLink = document.createElement('a')
  downloadLink.href = downloadUrl
  downloadLink.download = 'supportops-tickets.csv'
  downloadLink.click()
  URL.revokeObjectURL(downloadUrl)
}

function TicketStatus({ status }) {
  const className = status.toLowerCase().replaceAll(' ', '-')
  return <span className={`tickets-status ${className}`}>{status}</span>
}

function TicketPriority({ priority }) {
  const Icon = priority === 'Low' ? ArrowDown : priority === 'Medium' ? Rows3 : ArrowUp
  const className = priority.toLowerCase()
  return (
    <span className={`tickets-priority ${className}`}>
      <Icon aria-hidden="true" size={13} />
      {priority}
    </span>
  )
}

function getTicketErrorMessage(error) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string'
    ? detail
    : 'Ticket data could not be loaded. Start the SupportOps API and check the database connection.'
}

function Tickets() {
  const [searchParams] = useSearchParams()
  const isMineView = searchParams.get('view') === 'mine'
  const { user } = useAuth()
  const currentAgent = user?.full_name || ''
  const [ticketData, setTicketData] = useState(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [query, setQuery] = useState('')
  const [selectedStatus, setSelectedStatus] = useState('')
  const [selectedPriority, setSelectedPriority] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('')
  const [sortOrder, setSortOrder] = useState('newest')
  const [currentPage, setCurrentPage] = useState(1)
  const [deletingTicketId, setDeletingTicketId] = useState('')
  const [deleteErrorMessage, setDeleteErrorMessage] = useState('')
  const isLoading = !ticketData && !errorMessage

  useEffect(() => {
    const controller = new AbortController()
    api
      .get('/tickets', { signal: controller.signal })
      .then((response) => setTicketData(response.data))
      .catch((error) => {
        if (!controller.signal.aborted) setErrorMessage(getTicketErrorMessage(error))
      })
    return () => controller.abort()
  }, [])

  const filteredTickets = useMemo(() => {
    if (!ticketData) return []
    const searchTerm = query.trim().toLowerCase()
    const filtered = ticketData.tickets.filter((ticket) => {
      const matchesSearch =
        !searchTerm ||
        [
          ticket.ticket_id,
          ticket.subject,
          ticket.customer_name,
          ticket.category,
          ticket.assigned_agent,
        ]
          .filter(Boolean)
          .some((value) => value.toLowerCase().includes(searchTerm))
      const matchesStatus = !selectedStatus || ticket.status === selectedStatus
      const matchesPriority = !selectedPriority || ticket.priority === selectedPriority
      const matchesCategory = !selectedCategory || ticket.category === selectedCategory
      const matchesAgent = !isMineView || (
        currentAgent && ticket.assigned_agent === currentAgent
      )
      return matchesSearch && matchesStatus && matchesPriority && matchesCategory && matchesAgent
    })

    return filtered.sort((first, second) => {
      if (sortOrder === 'priority') {
        return priorities.indexOf(first.priority) - priorities.indexOf(second.priority)
      }
      const firstDate = new Date(first.created_at).getTime()
      const secondDate = new Date(second.created_at).getTime()
      return sortOrder === 'oldest' ? firstDate - secondDate : secondDate - firstDate
    })
  }, [
    currentAgent,
    isMineView,
    query,
    selectedCategory,
    selectedPriority,
    selectedStatus,
    sortOrder,
    ticketData,
  ])

  const pageCount = Math.max(1, Math.ceil(filteredTickets.length / pageSize))
  const visiblePage = Math.min(currentPage, pageCount)
  const firstVisible = filteredTickets.length ? (visiblePage - 1) * pageSize + 1 : 0
  const lastVisible = Math.min(visiblePage * pageSize, filteredTickets.length)
  const visibleTickets = filteredTickets.slice(firstVisible - 1, lastVisible)

  function clearFilters() {
    setQuery('')
    setSelectedStatus('')
    setSelectedPriority('')
    setSelectedCategory('')
    setCurrentPage(1)
  }

  function retryLoad() {
    setTicketData(null)
    setErrorMessage('')
    api
      .get('/tickets')
      .then((response) => setTicketData(response.data))
      .catch((error) => setErrorMessage(getTicketErrorMessage(error)))
  }

  async function deleteTicket(ticket) {
    const confirmed = window.confirm(
      `Permanently delete ticket ${ticket.ticket_id}, including its messages and attachments? This cannot be undone.`,
    )
    if (!confirmed) return

    setDeleteErrorMessage('')
    setDeletingTicketId(ticket.ticket_id)
    try {
      await api.delete(`/tickets/${encodeURIComponent(ticket.ticket_id)}`)
      setTicketData((current) => {
        if (!current) return current
        const tickets = current.tickets.filter((item) => item.ticket_id !== ticket.ticket_id)
        const counts = tickets.reduce(
          (result, item) => {
            if (item.status === 'Open' || item.status === 'In Progress') result.open += 1
            else if (item.status === 'Waiting for Customer') result.pending += 1
            else if (item.status === 'Resolved' || item.status === 'Closed') result.resolved += 1
            return result
          },
          { open: 0, pending: 0, resolved: 0 },
        )
        return {
          ...current,
          tickets,
          total_tickets: tickets.length,
          counts,
          categories: [...new Set(tickets.map((item) => item.category))],
        }
      })
    } catch (error) {
      const detail = error.response?.data?.detail
      setDeleteErrorMessage(
        typeof detail === 'string' ? detail : 'Ticket could not be deleted. Please try again.',
      )
    } finally {
      setDeletingTicketId('')
    }
  }

  function updateFilter(setter) {
    return (event) => {
      setter(event.target.value)
      setCurrentPage(1)
    }
  }

  return (
    <div className="create-ticket-page tickets-page">
      <WorkspaceNavbar activePage="tickets" />

      <div className="create-ticket-main">
        <header className="create-ticket-topbar">
          <div className="create-ticket-breadcrumb">
            <Link to="/dashboard">Workspace</Link>
            <ChevronRight aria-hidden="true" size={15} />
            <strong>{isMineView ? 'My tickets' : 'Ticket Management'}</strong>
          </div>
        </header>

        <main className="create-ticket-content tickets-content">
          <div className="tickets-heading-row">
            <div>
              <span className="create-ticket-eyebrow">
                {isMineView ? 'YOUR WORK QUEUE' : 'SUPPORT INBOX'}
              </span>
              <h1>{isMineView ? 'My tickets' : 'Ticket Management'}</h1>
              <p>
                {isMineView
                  ? currentAgent
                    ? `Conversations assigned to ${currentAgent}.`
                    : 'Sign in with an agent account to see assigned conversations.'
                  : 'Find a conversation, check ownership, and see what needs attention.'}
              </p>
            </div>
            <div className="tickets-heading-actions">
              <button
                className="tickets-export-button"
                disabled={!filteredTickets.length}
                onClick={() => exportTickets(filteredTickets)}
                type="button"
              >
                <Download aria-hidden="true" size={15} /> Export
              </button>
              <Link className="tickets-new-button" to="/tickets/new">
                <Plus aria-hidden="true" size={16} /> New ticket
              </Link>
            </div>
          </div>

          {isLoading && (
            <div aria-live="polite" className="tickets-state-card">
              <span className="tickets-spinner" />
              <strong>Loading SupportOps tickets…</strong>
            </div>
          )}

          {!isLoading && errorMessage && (
            <div aria-live="assertive" className="tickets-state-card tickets-error">
              <CircleAlert aria-hidden="true" size={20} />
              <span>
                <strong>Tickets are unavailable</strong>
                <small>{errorMessage}</small>
              </span>
              <button onClick={retryLoad} type="button">
                <RefreshCw aria-hidden="true" size={14} /> Try again
              </button>
            </div>
          )}

          {!isLoading && !errorMessage && ticketData && (
            <>
              {!isMineView && <section aria-label="Ticket totals" className="tickets-metrics">
                <article className="tickets-metric-card total">
                  <span className="tickets-metric-label">
                    <TicketIcon aria-hidden="true" size={14} /> Total tickets
                  </span>
                  <strong>{ticketData.total_tickets.toLocaleString()}</strong>
                  <small>From the SupportOps database</small>
                </article>
                <article className="tickets-metric-card open">
                  <span className="tickets-metric-label">
                    <ArrowUp aria-hidden="true" size={14} /> Open
                  </span>
                  <strong>{ticketData.counts.open.toLocaleString()}</strong>
                  <small>Open or in progress</small>
                </article>
                <article className="tickets-metric-card pending">
                  <span className="tickets-metric-label">
                    <Clock3 aria-hidden="true" size={14} /> Pending
                  </span>
                  <strong>{ticketData.counts.pending.toLocaleString()}</strong>
                  <small>Waiting for customer</small>
                </article>
                <article className="tickets-metric-card resolved">
                  <span className="tickets-metric-label">
                    <CheckCircle2 aria-hidden="true" size={14} /> Resolved
                  </span>
                  <strong>{ticketData.counts.resolved.toLocaleString()}</strong>
                  <small>Resolved or closed</small>
                </article>
              </section>}

              <section aria-label="Ticket list" className="tickets-table-panel">
                {deleteErrorMessage && (
                  <p aria-live="assertive" className="tickets-delete-error">{deleteErrorMessage}</p>
                )}
                <div className="tickets-toolbar">
                  <label className="tickets-search">
                    <Search aria-hidden="true" size={16} />
                    <input
                      onChange={updateFilter(setQuery)}
                      placeholder="Search tickets by subject, customer, or ID…"
                      type="search"
                      value={query}
                    />
                    {query && (
                      <button
                        aria-label="Clear search"
                        onClick={() => {
                          setQuery('')
                          setCurrentPage(1)
                        }}
                        type="button"
                      >
                        <X aria-hidden="true" size={15} />
                      </button>
                    )}
                  </label>

                  <div className="tickets-toolbar-filters">
                    <label className="tickets-select-wrap">
                      <span className="visually-hidden">Filter by status</span>
                      <select onChange={updateFilter(setSelectedStatus)} value={selectedStatus}>
                        <option value="">All statuses</option>
                        {statuses.map((status) => (
                          <option key={status} value={status}>{status}</option>
                        ))}
                      </select>
                    </label>
                    <label className="tickets-select-wrap">
                      <span className="visually-hidden">Filter by priority</span>
                      <select onChange={updateFilter(setSelectedPriority)} value={selectedPriority}>
                        <option value="">All priorities</option>
                        {priorities.map((priority) => (
                          <option key={priority} value={priority}>{priority}</option>
                        ))}
                      </select>
                    </label>
                    <label className="tickets-select-wrap category-filter">
                      <span className="visually-hidden">Filter by category</span>
                      <select onChange={updateFilter(setSelectedCategory)} value={selectedCategory}>
                        <option value="">All categories</option>
                        {ticketData.categories.map((category) => (
                          <option key={category} value={category}>{category}</option>
                        ))}
                      </select>
                    </label>
                    <label className="tickets-select-wrap sort-filter">
                      <ArrowDownWideNarrow aria-hidden="true" size={14} />
                      <span className="visually-hidden">Sort tickets</span>
                      <select onChange={updateFilter(setSortOrder)} value={sortOrder}>
                        <option value="newest">Newest first</option>
                        <option value="oldest">Oldest first</option>
                        <option value="priority">Priority order</option>
                      </select>
                    </label>
                  </div>
                </div>

                <div className="tickets-table-scroll">
                  <table className="tickets-table">
                    <thead>
                      <tr>
                        <th scope="col">ID</th>
                        <th scope="col">Subject</th>
                        <th scope="col">Status</th>
                        <th scope="col">Priority</th>
                        <th scope="col">Assignee</th>
                        <th scope="col">Category</th>
                        <th scope="col"><span className="visually-hidden">Actions</span></th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleTickets.map((ticket) => {
                        return (
                          <tr key={ticket.ticket_id}>
                            <td className="ticket-id-cell">
                              <Link
                                className="ticket-id-link"
                                to={`/tickets/${encodeURIComponent(ticket.ticket_id)}`}
                              >
                                <strong>{ticket.ticket_id}</strong>
                                <small>{ticket.source === 'manual' ? 'Agent-created' : 'Customer-created'}</small>
                              </Link>
                            </td>
                            <td className="ticket-subject-cell">
                              <Link
                                className="ticket-subject-link"
                                title={ticket.subject}
                                to={`/tickets/${encodeURIComponent(ticket.ticket_id)}`}
                              >
                                <strong>{ticket.subject}</strong>
                              </Link>
                              <small>{ticket.customer_name}</small>
                            </td>
                            <td><TicketStatus status={ticket.status} /></td>
                            <td><TicketPriority priority={ticket.priority} /></td>
                            <td>
                              {ticket.assigned_agent ? (
                                <span className="ticket-assignee">
                                  <i>{getInitials(ticket.assigned_agent)}</i>
                                  <span>{ticket.assigned_agent}</span>
                                </span>
                              ) : (
                                <span className="ticket-unassigned">
                                  <i /> Unassigned
                                </span>
                              )}
                            </td>
                            <td>
                              <span className="ticket-category-cell" title={ticket.category}>
                                {ticket.category}
                              </span>
                            </td>
                            <td>
                              <button
                                aria-label={`Permanently delete ticket ${ticket.ticket_id}`}
                                className="ticket-delete-button"
                                disabled={Boolean(deletingTicketId)}
                                onClick={() => deleteTicket(ticket)}
                                title="Permanently delete ticket"
                                type="button"
                              >
                                <Trash2 aria-hidden="true" size={16} />
                              </button>
                            </td>
                          </tr>
                        )
                      })}
                      {!visibleTickets.length && (
                        <tr>
                          <td className="tickets-empty-cell" colSpan={7}>
                            <Search aria-hidden="true" size={21} />
                            <strong>No tickets match these filters.</strong>
                            <button onClick={clearFilters} type="button">Clear filters</button>
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>

                <footer className="tickets-pagination">
                  <span>
                    Showing <strong>{firstVisible}–{lastVisible}</strong> of{' '}
                    <strong>{filteredTickets.length.toLocaleString()}</strong> tickets
                  </span>
                  <div>
                    <button
                      aria-label="Previous page"
                      disabled={visiblePage <= 1}
                      onClick={() => setCurrentPage((page) => Math.max(1, page - 1))}
                      type="button"
                    >
                      <ChevronLeft aria-hidden="true" size={16} />
                    </button>
                    <span>Page {visiblePage} of {pageCount}</span>
                    <button
                      aria-label="Next page"
                      disabled={visiblePage >= pageCount}
                      onClick={() => setCurrentPage((page) => Math.min(pageCount, page + 1))}
                      type="button"
                    >
                      <ChevronRight aria-hidden="true" size={16} />
                    </button>
                  </div>
                </footer>
              </section>
            </>
          )}
        </main>
      </div>
    </div>
  )
}

export default Tickets
