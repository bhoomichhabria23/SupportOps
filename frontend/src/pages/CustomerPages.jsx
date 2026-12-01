import { useEffect, useMemo, useState } from 'react'
import { ArrowRight, Bell, CheckCircle2, Clock3, Headset, Mail, Plus, Search, Send, ShieldCheck, Star, Ticket, UserRound } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import CustomerLayout from '../components/CustomerLayout'
import api from '../services/api'
import { useAuth } from '../auth/useAuth'

function getError(error, fallback) {
  return typeof error.response?.data?.detail === 'string'
    ? error.response.data.detail
    : fallback
}

function getStatusClass(status) {
  return typeof status === 'string' ? status.toLowerCase().replaceAll(' ', '-') : ''
}

export function CustomerDashboard() {
  const [tickets, setTickets] = useState([])
  const [notifications, setNotifications] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const { user } = useAuth()

  useEffect(() => {
    let active = true
    Promise.all([api.get('/customer/tickets'), api.get('/customer/notifications')])
      .then(([ticketResponse, notificationResponse]) => {
        if (!active) return
        setTickets(ticketResponse.data.tickets || [])
        setNotifications(notificationResponse.data.notifications || [])
      })
      .catch((requestError) => {
        if (active) setError(getError(requestError, 'Your support activity could not be loaded.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  const openCount = tickets.filter((ticket) => !['Resolved', 'Closed'].includes(ticket.status)).length
  const resolvedCount = tickets.filter((ticket) => ['Resolved', 'Closed'].includes(ticket.status)).length

  return (
    <CustomerLayout activePage="dashboard" eyebrow="CUSTOMER PORTAL" title="My support" actions={<Link className="customer-primary-button" to="/customer/tickets/new"><Plus size={16} />New ticket</Link>}>
      {error && <div className="customer-error">{error}</div>}
      {loading ? <div className="customer-empty">Loading your tickets…</div> : (
        <>
          <section className="customer-dashboard-hero">
            <div className="customer-dashboard-hero-copy">
              <span>SUPPORT OVERVIEW</span>
              <h2>Welcome back, {user?.full_name?.trim().split(/\s+/)[0] || 'there'}.</h2>
              <p>Keep track of your requests and get back to the conversations that matter.</p>
              <Link to="/customer/tickets">View all tickets <ArrowRight aria-hidden="true" size={15} /></Link>
            </div>
            <div aria-hidden="true" className="customer-dashboard-hero-note">
              <span><Headset size={22} /></span>
              <div><strong>We’re here to help</strong><small>Your support activity, all in one place.</small></div>
            </div>
          </section>
          <div className="customer-stat-grid customer-dashboard-stats">
            <article><div className="customer-stat-label"><span>Total tickets</span><Ticket aria-hidden="true" size={17} /></div><strong>{tickets.length}</strong><small>All your requests</small></article>
            <article><div className="customer-stat-label"><span>Open</span><Clock3 aria-hidden="true" size={17} /></div><strong>{openCount}</strong><small>Awaiting resolution</small></article>
            <article><div className="customer-stat-label"><span>Resolved</span><CheckCircle2 aria-hidden="true" size={17} /></div><strong>{resolvedCount}</strong><small>Completed requests</small></article>
            <article><div className="customer-stat-label"><span>Unread notices</span><Bell aria-hidden="true" size={17} /></div><strong>{notifications.filter((item) => !item.is_read).length}</strong><small>Updates to review</small></article>
          </div>
          <div className="customer-dashboard-grid">
            <section className="customer-panel customer-dashboard-recent">
              <div className="customer-panel-heading">
                <div><span className="customer-section-kicker">YOUR REQUESTS</span><h2>Recent tickets</h2><p>Pick up where you left off.</p></div>
                <Link to="/customer/tickets">View all <ArrowRight aria-hidden="true" size={14} /></Link>
              </div>
              {tickets.length === 0 ? (
                <div className="customer-dashboard-empty">
                  <span><Ticket aria-hidden="true" size={19} /></span>
                  <strong>No tickets yet</strong>
                  <p>Create a request and our team will follow up here.</p>
                  <Link className="customer-secondary-button" to="/customer/tickets/new">Create your first ticket</Link>
                </div>
              ) : (
                <div className="customer-dashboard-ticket-list">
                  {tickets.slice(0, 5).map((ticket) => (
                    <Link className="customer-dashboard-ticket-row" to={`/customer/tickets/${encodeURIComponent(ticket.ticket_id)}`} key={ticket.ticket_id}>
                      <span className="customer-dashboard-ticket-icon"><Ticket aria-hidden="true" size={16} /></span>
                      <span className="customer-dashboard-ticket-copy">
                        <strong>{ticket.subject}</strong>
                        <small>{ticket.ticket_id} <i /> {ticket.category}</small>
                      </span>
                      <span className={`customer-status ${getStatusClass(ticket.status)}`}>{ticket.status}</span>
                      <ArrowRight aria-hidden="true" className="customer-dashboard-ticket-arrow" size={16} />
                    </Link>
                  ))}
                </div>
              )}
            </section>
            <aside className="customer-panel customer-dashboard-activity">
              <div className="customer-panel-heading">
                <div><span className="customer-section-kicker">STAY UP TO DATE</span><h2>Recent activity</h2><p>Updates related to your support.</p></div>
              </div>
              {notifications.length ? (
                <div className="customer-dashboard-notifications">
                  {notifications.slice(0, 4).map((item) => (
                    <article className={item.is_read ? '' : 'unread'} key={item._id}>
                      <span><Bell aria-hidden="true" size={15} /></span>
                      <div><strong>{item.title || 'Support update'}</strong><p>{item.message}</p></div>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="customer-dashboard-activity-empty">You’re all caught up. New ticket updates will appear here.</div>
              )}
              <Link className="customer-dashboard-activity-link" to="/customer/notifications">Open notifications <ArrowRight aria-hidden="true" size={14} /></Link>
            </aside>
          </div>
        </>
      )}
    </CustomerLayout>
  )
}

export function CustomerCreateTicket() {
  const [subject, setSubject] = useState('')
  const [category, setCategory] = useState('')
  const [categories, setCategories] = useState([])
  const [description, setDescription] = useState('')
  const [files, setFiles] = useState([])
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    let active = true
    api.get('/customer/categories')
      .then((response) => {
        if (active) setCategories(response.data.categories || [])
      })
      .catch((requestError) => {
        if (active) setError(getError(requestError, 'Ticket categories could not be loaded.'))
      })
    return () => {
      active = false
    }
  }, [])

  async function submit(event) {
    event.preventDefault()
    setError('')
    setSuccess('')
    if (!subject.trim() || !description.trim()) {
      setError('Enter both a subject and description.')
      return
    }
    const form = new FormData()
    form.append('subject', subject.trim())
    form.append('description', description.trim())
    form.append('category', category)
    Array.from(files).forEach((file) => form.append('attachments', file))
    setSubmitting(true)
    try {
      const response = await api.post('/customer/tickets', form, { timeout: 45000 })
      setSuccess(`Ticket ${response.data.ticket_id} was created.`)
      setSubject('')
      setDescription('')
      setFiles([])
    } catch (requestError) {
      setError(getError(requestError, 'Your ticket could not be created.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <CustomerLayout activePage="create" eyebrow="NEW REQUEST" title="Create a ticket">
      <form className="customer-panel customer-form" onSubmit={submit}>
        {error && <div className="customer-error">{error}</div>}
        {success && <div className="customer-success">{success} <Link to="/customer/tickets">View my tickets</Link></div>}
        <label>Subject<input maxLength={150} required value={subject} onChange={(event) => setSubject(event.target.value)} placeholder="Briefly summarize the issue" /></label>
        <label>Category<select required value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="" disabled>Choose a category</option>
          {categories.map((item) => <option key={item} value={item}>{item}</option>)}
        </select></label>
        <label>Description<textarea maxLength={10000} required value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Describe what happened and what you have already tried" /></label>
        <label>Attachments<input type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.gif,.webp,.txt,.csv,.docx,.xlsx" onChange={(event) => setFiles(event.target.files)} /><small>Up to five files, 5 MB each.</small></label>
        <div className="customer-form-actions"><Link className="customer-secondary-button" to="/customer/tickets">Cancel</Link><button className="customer-primary-button" disabled={submitting} type="submit">{submitting ? 'Creating…' : 'Create ticket'}</button></div>
      </form>
    </CustomerLayout>
  )
}

export function CustomerTickets() {
  const [tickets, setTickets] = useState([])
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('All')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api.get('/customer/tickets')
      .then((response) => {
        if (active) setTickets(response.data.tickets || [])
      })
      .catch((requestError) => {
        if (active) setError(getError(requestError, 'Tickets could not be loaded.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  const filtered = useMemo(() => tickets.filter((ticket) => {
    const matchesQuery = `${ticket.ticket_id} ${ticket.subject} ${ticket.category}`.toLowerCase().includes(query.toLowerCase())
    const matchesFilter = filter === 'All'
      || (filter === 'Open' && !['Resolved', 'Closed'].includes(ticket.status))
      || (filter === 'Resolved' && ['Resolved', 'Closed'].includes(ticket.status))
    return matchesQuery && matchesFilter
  }), [tickets, query, filter])
  const openCount = tickets.filter((ticket) => !['Resolved', 'Closed'].includes(ticket.status)).length
  const resolvedCount = tickets.length - openCount

  return (
    <CustomerLayout activePage="tickets" eyebrow="SUPPORT HISTORY" title="My tickets" actions={<Link className="customer-primary-button" to="/customer/tickets/new"><Plus size={16} />New ticket</Link>}>
      {error && <div className="customer-error">{error}</div>}
      <section className="customer-ticket-intro">
        <div><span>REQUEST HISTORY</span><h2>All your tickets, in one place</h2><p>Search your requests and check the latest status from our support team.</p></div>
        <div className="customer-ticket-total"><strong>{loading ? '—' : tickets.length}</strong><span>Total tickets</span></div>
      </section>
      <section className="customer-panel customer-tickets-panel">
        <div className="customer-tickets-heading">
          <div><span className="customer-section-kicker">TICKET TRACKER</span><h2>Find a request</h2><p>{filtered.length} of {tickets.length} tickets shown</p></div>
        </div>
        <div className="customer-ticket-controls">
          <label className="customer-ticket-search"><Search aria-hidden="true" size={17} /><input aria-label="Search tickets" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by ticket ID, subject, or category…" /></label>
          <div aria-label="Filter tickets by status" className="customer-ticket-filter-tabs" role="group">
            <button aria-pressed={filter === 'All'} className={filter === 'All' ? 'active' : ''} onClick={() => setFilter('All')} type="button">All <span>{tickets.length}</span></button>
            <button aria-pressed={filter === 'Open'} className={filter === 'Open' ? 'active' : ''} onClick={() => setFilter('Open')} type="button">Open <span>{openCount}</span></button>
            <button aria-pressed={filter === 'Resolved'} className={filter === 'Resolved' ? 'active' : ''} onClick={() => setFilter('Resolved')} type="button">Resolved <span>{resolvedCount}</span></button>
          </div>
        </div>
        {loading ? <div className="customer-ticket-loading"><span />Loading your tickets…</div> : filtered.length === 0 ? (
          <div className="customer-ticket-empty">
            <span><Search aria-hidden="true" size={20} /></span>
            <h3>{tickets.length ? 'No matching tickets' : 'No tickets yet'}</h3>
            <p>{tickets.length ? 'Try another search or status filter.' : 'Once you create a request, it will appear here.'}</p>
            {tickets.length
              ? <button className="customer-secondary-button" onClick={() => { setQuery(''); setFilter('All') }} type="button">Clear filters</button>
              : <Link className="customer-primary-button" to="/customer/tickets/new"><Plus aria-hidden="true" size={15} />Create a ticket</Link>}
          </div>
        ) : (
          <div className="customer-request-list">
            {filtered.map((ticket) => (
              <Link className="customer-request-row" to={`/customer/tickets/${encodeURIComponent(ticket.ticket_id)}`} key={ticket.ticket_id}>
                <span className="customer-request-icon"><Ticket aria-hidden="true" size={17} /></span>
                <span className="customer-request-copy">
                  <span className="customer-request-id">{ticket.ticket_id} <i /> {ticket.category}</span>
                  <strong>{ticket.subject}</strong>
                  <small>Priority: {ticket.priority || '—'}</small>
                </span>
                <span className="customer-request-status"><span className={`customer-status ${getStatusClass(ticket.status)}`}>{ticket.status}</span><small>Last updated {ticket.updated_at ? ticket.updated_at.slice(0, 10) : '—'}</small></span>
                <ArrowRight aria-hidden="true" className="customer-request-arrow" size={17} />
              </Link>
            ))}
          </div>
        )}
      </section>
    </CustomerLayout>
  )
}

export function CustomerTicketDetails() {
  const { ticketId } = useParams()
  const { user } = useAuth()
  const [ticket, setTicket] = useState(null)
  const [reply, setReply] = useState('')
  const [rating, setRating] = useState(0)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)

  useEffect(() => {
    let active = true
    api.get(`/customer/tickets/${encodeURIComponent(ticketId)}`)
      .then((response) => {
        if (active) {
          setTicket(response.data)
          setRating(response.data.customer_satisfaction || 0)
        }
      })
      .catch((requestError) => {
        if (active) setError(getError(requestError, 'Ticket could not be loaded.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [ticketId])

  async function sendReply(event) {
    event.preventDefault()
    setError('')
    setSuccess('')
    setSending(true)
    try {
      await api.post(`/customer/tickets/${encodeURIComponent(ticketId)}/messages`, { body: reply })
      setReply('')
      setSuccess('Your reply was sent to the support team.')
      const response = await api.get(`/customer/tickets/${encodeURIComponent(ticketId)}`)
      setTicket(response.data)
    } catch (requestError) {
      setError(getError(requestError, 'Reply could not be sent.'))
    } finally {
      setSending(false)
    }
  }

  async function submitRating(value) {
    setError('')
    setSuccess('')
    try {
      await api.post(`/customer/tickets/${encodeURIComponent(ticketId)}/rating`, { rating: value })
      setRating(value)
      setSuccess('Thank you for rating this support experience.')
    } catch (requestError) {
      setError(getError(requestError, 'Rating could not be saved.'))
    }
  }

  return (
    <CustomerLayout activePage="tickets" eyebrow="TICKET CONVERSATION" title={ticket?.subject || 'Ticket details'}>
      {error && <div className="customer-error">{error}</div>}
      {success && <div className="customer-success">{success}</div>}
      {loading ? <div className="customer-empty">Loading ticket…</div> : ticket ? (
        <div className="customer-detail-grid">
          <section className="customer-panel customer-conversation">
            <div className="customer-panel-heading"><div><h2>Conversation</h2><p>{ticket.ticket_id}</p></div><span className={`customer-status ${getStatusClass(ticket.status)}`}>{ticket.status}</span></div>
            <article className="customer-message original outgoing"><strong>You</strong><p>{ticket.description}</p></article>
            {(ticket.messages || []).map((message) => {
              const isCustomerMessage = message.author_role === 'customer'
                || (!message.author_role && message.author === user?.full_name)
              return (
                <article className={`customer-message ${isCustomerMessage ? 'outgoing' : 'incoming'}`} key={message.message_id}>
                  <strong>{isCustomerMessage ? 'You' : message.author}</strong>
                  <p>{message.body}</p>
                  <small>{new Date(message.created_at).toLocaleString()}</small>
                </article>
              )
            })}
            <form onSubmit={sendReply}>
              <textarea maxLength={10000} required value={reply} onChange={(event) => setReply(event.target.value)} placeholder="Write a reply…" />
              <button className="customer-primary-button" disabled={sending || !reply.trim()} type="submit"><Send size={15} />{sending ? 'Sending…' : 'Send reply'}</button>
            </form>
          </section>
          <aside className="customer-panel customer-ticket-summary">
            <h2>Ticket details</h2>
            <dl><dt>Category</dt><dd>{ticket.category}</dd><dt>Priority</dt><dd>{ticket.priority}</dd>{ticket.assigned_agent && <><dt>Support agent</dt><dd>{ticket.assigned_agent}</dd></>}<dt>Status</dt><dd>{ticket.status}</dd></dl>
            {!ticket.assigned_agent && <p className="customer-assignment-pending">Our support team is reviewing your request. We’ll notify you as soon as an agent is assigned.</p>}
            {['Resolved', 'Closed'].includes(ticket.status) && (
              <div className="customer-rating"><strong>Rate the resolution</strong><div>{[1,2,3,4,5].map((value) => <button aria-label={`${value} stars`} type="button" onClick={() => submitRating(value)} key={value}><Star size={18} fill={value <= rating ? 'currentColor' : 'none'} /></button>)}</div></div>
            )}
          </aside>
        </div>
      ) : null}
    </CustomerLayout>
  )
}

export function CustomerNotifications() {
  const [notifications, setNotifications] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    api.get('/customer/notifications')
      .then((response) => {
        if (active) setNotifications(response.data.notifications || [])
      })
      .catch((requestError) => {
        if (active) setError(getError(requestError, 'Notifications could not be loaded.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  async function markRead(id) {
    try {
      await api.patch(`/customer/notifications/${encodeURIComponent(id)}`)
      setNotifications((current) => current.map((item) => item._id === id ? { ...item, is_read: true } : item))
    } catch (requestError) {
      setError(getError(requestError, 'Notification could not be updated.'))
    }
  }

  return (
    <CustomerLayout activePage="notifications" eyebrow="ACTIVITY" title="Notifications">
      {error && <div className="customer-error">{error}</div>}
      <section className="customer-panel">
        {loading ? <div className="customer-empty">Loading notifications…</div> : notifications.length === 0 ? (
          <div className="customer-empty">No notifications yet.</div>
        ) : notifications.map((item) => (
          <article className={`customer-notification${item.is_read ? '' : ' unread'}`} key={item._id}>
            <span>{item.event_type === 'agent_assigned' ? <UserRound size={16} /> : <Bell size={16} />}</span>
            <div>
              <strong>{item.title}</strong>
              {item.message && <p className="customer-notification-message">{item.message}</p>}
              <small>{new Date(item.created_at).toLocaleString()}</small>
              {item.ticket_id && <Link className="customer-notification-link" to={`/customer/tickets/${encodeURIComponent(item.ticket_id)}`}>View ticket<ArrowRight size={13} /></Link>}
            </div>
            {!item.is_read && <button type="button" onClick={() => markRead(item._id)}>Mark read</button>}
          </article>
        ))}
      </section>
    </CustomerLayout>
  )
}

export function CustomerProfile() {
  const { user, refresh } = useAuth()
  const [fullName, setFullName] = useState(user?.full_name || '')
  const [email, setEmail] = useState(user?.email || '')
  const [feedback, setFeedback] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const initials = (user?.full_name || 'Customer')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part[0])
    .slice(0, 2)
    .join('')
    .toUpperCase()

  async function saveProfile(event) {
    event.preventDefault()
    setFeedback('')
    setIsSaving(true)
    try {
      await api.patch('/auth/profile', { full_name: fullName.trim(), email: email.trim() })
      await refresh()
      setFeedback('Profile updated.')
    } catch (error) {
      setFeedback(getError(error, 'Profile could not be updated.'))
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <CustomerLayout activePage="profile" eyebrow="YOUR ACCOUNT" title="My profile">
      <div className="customer-profile-page">
        <section className="customer-profile-hero">
          <div className="customer-profile-avatar">{initials}</div>
          <div className="customer-profile-identity">
            <span className="customer-profile-role"><UserRound aria-hidden="true" size={14} />Customer account</span>
            <h2>{user?.full_name || 'Customer'}</h2>
            <p><Mail aria-hidden="true" size={15} />{user?.email || 'No email address available'}</p>
          </div>
          <div className="customer-profile-security">
            <span><ShieldCheck aria-hidden="true" size={18} /></span>
            <div><small>ACCOUNT ACCESS</small><strong>Signed in securely</strong></div>
          </div>
        </section>

        <div className="customer-profile-grid">
          <section className="customer-panel customer-profile-details">
            <div className="customer-profile-section-heading">
              <div><span>PROFILE</span><h2>Account information</h2></div>
              <span className="customer-profile-section-icon"><UserRound aria-hidden="true" size={17} /></span>
            </div>
            <dl>
              <div><dt>Full name</dt><dd>{user?.full_name || '—'}</dd></div>
              <div><dt>Email address</dt><dd>{user?.email || '—'}</dd></div>
              <div><dt>Account type</dt><dd><span className="customer-profile-type">Customer</span></dd></div>
            </dl>
            <form className="customer-profile-edit" onSubmit={saveProfile}>
              <label>Full name<input autoComplete="name" maxLength={100} minLength={2} onChange={(event) => setFullName(event.target.value)} required value={fullName} /></label>
              <label>Email address<input autoComplete="email" maxLength={254} onChange={(event) => setEmail(event.target.value)} required type="email" value={email} /></label>
              <div>{feedback && <p aria-live="polite">{feedback}</p>}<button disabled={isSaving} type="submit">{isSaving ? 'Saving…' : 'Save changes'}</button></div>
              <Link to="/change-password">Change password<ArrowRight aria-hidden="true" size={14} /></Link>
            </form>
          </section>

          <aside className="customer-panel customer-profile-help">
            <span className="customer-profile-help-icon"><Headset aria-hidden="true" size={19} /></span>
            <span className="customer-profile-help-label">NEED A HAND?</span>
            <h2>We’re here to help.</h2>
            <p>Create a support request if you need help with your account or contact information.</p>
            <Link className="customer-profile-help-link" to="/customer/tickets/new">Contact support<ArrowRight aria-hidden="true" size={15} /></Link>
          </aside>
        </div>
      </div>
    </CustomerLayout>
  )
}
