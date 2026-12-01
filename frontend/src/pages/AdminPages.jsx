import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  Check,
  ChevronDown,
  Clock3,
  Download,
  Eye,
  FileText,
  Filter,
  RefreshCw,
  Search,
  ShieldCheck,
  Headset,
  Ticket,
  Trash2,
  Upload,
  UserRound,
  Users,
} from 'lucide-react'
import AdminLayout from '../components/AdminLayout'
import api from '../services/api'

function formatFileSize(bytes) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function AnalyticsBreakdown({ rows, variant, emptyLabel }) {
  if (!rows.length) return <p className="admin-analytics-empty">{emptyLabel}</p>

  const sortedRows = [...rows].sort((first, second) => second.count - first.count)
  const maximumCount = Math.max(...sortedRows.map((item) => item.count), 1)

  return (
    <div className={`admin-analytics-breakdown ${variant}`}>
      {sortedRows.map((item) => (
        <div className="admin-analytics-breakdown-row" key={item.name}>
          <span className="admin-analytics-breakdown-label">{item.name}</span>
          <span className="admin-analytics-breakdown-track">
            <i style={{ width: `${(item.count / maximumCount) * 100}%` }} />
          </span>
          <strong>{item.count.toLocaleString()}</strong>
        </div>
      ))}
    </div>
  )
}

export function AdminDashboard() {
  const [dashboard, setDashboard] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.get('/admin/dashboard')
      .then((response) => setDashboard(response.data))
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Admin dashboard could not be loaded.'))
  }, [])
  if (error) return <AdminLayout activePage="dashboard" title="Admin Dashboard"><div className="admin-save-notice">{error}</div></AdminLayout>
  if (!dashboard) return <AdminLayout activePage="dashboard" title="Admin Dashboard"><div className="admin-save-notice">Loading dashboard…</div></AdminLayout>
  return (
    <AdminLayout activePage="dashboard" eyebrow="PLATFORM OVERVIEW" title="Admin Dashboard" description="Monitor support operations, team activity and platform health.">
      <div className="admin-stat-grid">
        {[
          ['Total tickets', dashboard.total_tickets.toLocaleString(), null, 'stored records', 'ticket'],
          ['Open tickets', dashboard.open_tickets.toLocaleString(), null, 'stored records', 'open'],
          ['Resolved tickets', dashboard.resolved_tickets.toLocaleString(), null, 'stored records', 'resolution'],
          ['SLA compliance', dashboard.sla_compliance == null ? '—' : `${dashboard.sla_compliance}%`, null, 'stored records', 'response'],
        ].map(([label, value, change, detail]) => (
          <article className="admin-stat-card" key={label}>
            <div><span>{label}</span><Activity size={18} /></div>
            <strong>{value}</strong>
            <small>{change ? <span className={change.startsWith('-') ? 'down' : ''}>{change}</span> : null} <span>{detail}</span></small>
          </article>
        ))}
      </div>

      <div className="admin-dashboard-grid">
        <section className="admin-panel admin-wide">
          <div className="admin-panel-heading"><div><h2>Resolution time</h2><p>Average across stored resolved tickets</p></div></div>
          <div className="admin-health-score"><div><strong>{dashboard.average_resolution_hours == null ? '—' : `${dashboard.average_resolution_hours}h`}</strong><span>Average resolution</span></div></div>
        </section>

        <section className="admin-panel">
          <div className="admin-panel-heading"><div><h2>Customer satisfaction</h2><p>Stored ratings</p></div></div>
          <div className="admin-health-score"><div><strong>{dashboard.customer_satisfaction == null ? '—' : `${dashboard.customer_satisfaction}/5`}</strong><span>Average rating</span></div></div>
        </section>

        <section className="admin-panel admin-wide">
          <div className="admin-panel-heading"><div><h2>Agent workload</h2><p>Active tickets assigned by name</p></div></div>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead><tr><th>Agent</th><th>Active tickets</th></tr></thead>
              <tbody>
                {(dashboard.agent_workload || []).map((row) => (
                  <tr key={row.agent}><td><strong>{row.agent}</strong></td><td>{row.active}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </AdminLayout>
  )
}

export function AdminTicketAssignments() {
  const [tickets, setTickets] = useState([])
  const [agents, setAgents] = useState([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [successNotice, setSuccessNotice] = useState('')
  const [savingTicketId, setSavingTicketId] = useState('')
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let active = true
    Promise.all([api.get('/admin/tickets'), api.get('/admin/agents')])
      .then(([ticketResponse, agentResponse]) => {
        if (!active) return
        setTickets(ticketResponse.data.tickets || [])
        setAgents(agentResponse.data.agents || [])
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Ticket assignments could not be loaded.')
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [])

  const filteredTickets = useMemo(() => {
    const searchTerm = query.trim().toLowerCase()
    return tickets.filter((ticket) => (
      `${ticket.ticket_id} ${ticket.subject} ${ticket.customer_name} ${ticket.assigned_agent || ''}`
        .toLowerCase()
        .includes(searchTerm)
    ))
  }, [tickets, query])

  async function assignTicket(ticket, value) {
    const assignedAgent = value || null
    setError('')
    setSuccessNotice('')
    setSavingTicketId(ticket.ticket_id)
    try {
      await api.patch(`/admin/tickets/${encodeURIComponent(ticket.ticket_id)}/assignment`, {
        assigned_agent: assignedAgent,
      })
      setTickets((current) => current.map((item) => item.ticket_id === ticket.ticket_id
        ? { ...item, assigned_agent: assignedAgent }
        : item))
      setSuccessNotice(assignedAgent
        ? `${ticket.ticket_id} is assigned to ${assignedAgent}. The customer has been notified.`
        : `${ticket.ticket_id} is back in the unassigned queue.`)
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'The ticket could not be assigned.')
    } finally {
      setSavingTicketId('')
    }
  }

  return (
    <AdminLayout activePage="tickets" eyebrow="CUSTOMER SUPPORT" title="Ticket assignments" description="Route new customer requests to an active support agent. Customers are notified when an agent is assigned.">
      {error && <div className="admin-assignment-feedback error" role="alert">{error}</div>}
      {successNotice && <div aria-live="polite" className="admin-assignment-feedback success">{successNotice}</div>}
      <section className="admin-panel admin-assignment-panel">
        <div className="admin-panel-heading">
          <div><h2>Customer tickets</h2><p>Assign an owner so the agent can follow up.</p></div>
          <span className="admin-assignment-count">{tickets.length} total</span>
        </div>
        <label className="admin-search admin-assignment-search">
          <Search aria-hidden="true" size={16} />
          <input aria-label="Search tickets" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by ticket, subject, customer or agent…" />
        </label>
        {isLoading ? (
          <div className="admin-assignment-empty">Loading customer tickets…</div>
        ) : filteredTickets.length === 0 ? (
          <div className="admin-assignment-empty">{query ? 'No tickets match your search.' : 'No customer tickets have been submitted yet.'}</div>
        ) : (
          <div className="admin-table-wrap">
            <table className="admin-table admin-assignment-table">
              <thead><tr><th>Ticket</th><th>Customer</th><th>Status</th><th>Priority</th><th>Assign agent</th></tr></thead>
              <tbody>
                {filteredTickets.map((ticket) => (
                  <tr key={ticket.ticket_id}>
                    <td><div className="admin-assignment-ticket"><strong>{ticket.subject || 'Untitled ticket'}</strong><small>{ticket.ticket_id} · {ticket.category}</small></div></td>
                    <td>{ticket.customer_name || 'Customer'}</td>
                    <td><span className={`admin-assignment-status ${ticket.status?.toLowerCase().replaceAll(' ', '-') || 'open'}`}>{ticket.status || 'Open'}</span></td>
                    <td>{ticket.priority || 'Medium'}</td>
                    <td>
                      <select
                        aria-label={`Assign ${ticket.ticket_id} to an agent`}
                        className="admin-assignment-select"
                        disabled={savingTicketId === ticket.ticket_id}
                        onChange={(event) => assignTicket(ticket, event.target.value)}
                        value={ticket.assigned_agent || ''}
                      >
                        <option value="">Unassigned</option>
                        {ticket.assigned_agent && !agents.includes(ticket.assigned_agent) && (
                          <option value={ticket.assigned_agent}>{ticket.assigned_agent} (inactive)</option>
                        )}
                        {agents.map((agent) => <option key={agent} value={agent}>{agent}</option>)}
                      </select>
                      {savingTicketId === ticket.ticket_id && <small className="admin-assignment-saving">Saving…</small>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!agents.length && <p className="admin-assignment-no-agents">No active agents are available. Activate an agent in Team Management before assigning tickets.</p>}
          </div>
        )}
      </section>
    </AdminLayout>
  )
}

export function TeamManagement() {
  const [agentName, setAgentName] = useState('')
  const [agentEmail, setAgentEmail] = useState('')
  const [query, setQuery] = useState('')
  const [roleFilter, setRoleFilter] = useState('all')
  const [sortOrder, setSortOrder] = useState('asc')
  const [members, setMembers] = useState([])
  const [error, setError] = useState('')
  const [successNotice, setSuccessNotice] = useState('')
  const [createdCredentials, setCreatedCredentials] = useState(null)
  const [isCreatingAgent, setIsCreatingAgent] = useState(false)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let active = true
    api.get('/admin/team')
      .then((response) => {
        if (active) setMembers(response.data.members || [])
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Team members could not be loaded.')
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const filtered = useMemo(
    () => members
      .filter((member) => (
        member.role !== 'admin'
        && (roleFilter === 'all' || member.role === roleFilter)
        && `${member.full_name} ${member.email} ${member.role}`.toLowerCase().includes(query.trim().toLowerCase())
      ))
      .sort((first, second) => first.full_name.localeCompare(second.full_name, undefined, { sensitivity: 'base' }) * (sortOrder === 'asc' ? 1 : -1)),
    [members, query, roleFilter, sortOrder],
  )
  const visibleMembers = members.filter((member) => member.role !== 'admin')
  const supportAgentCount = visibleMembers.filter((member) => member.role === 'agent').length
  const customerCount = visibleMembers.filter((member) => member.role === 'customer').length

  async function createAgent(event) {
    event.preventDefault()
    setError('')
    setSuccessNotice('')
    setCreatedCredentials(null)
    setIsCreatingAgent(true)
    try {
      const response = await api.post('/admin/agents', {
        full_name: agentName.trim(),
        email: agentEmail.trim(),
      })
      const { agent, temporary_password: temporaryPassword } = response.data
      setMembers((current) => [...current, { ...agent, _id: agent.id, role: 'agent' }])
      setCreatedCredentials({ ...agent, temporaryPassword })
      setAgentName('')
      setAgentEmail('')
      setSuccessNotice(`${agent.full_name} was created. Copy the temporary password now; it will not be shown again.`)
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'The support agent could not be created.')
    } finally {
      setIsCreatingAgent(false)
    }
  }

  return (
    <AdminLayout activePage="team" eyebrow="PEOPLE & ACCESS" title="Team Members" description="Manage support agents and customers.">
      {error && <div className="admin-save-notice">{error}</div>}
      {successNotice && <div aria-live="polite" className="admin-save-notice">{successNotice}</div>}
      <div className="admin-stat-grid admin-team-stat-grid">
        <article className="admin-stat-card">
          <div><span>Total members</span><Users aria-hidden="true" size={17} /></div>
          <strong>{isLoading ? '—' : visibleMembers.length}</strong>
        </article>
        <article className="admin-stat-card">
          <div><span>Support agents</span><Headset aria-hidden="true" size={17} /></div>
          <strong>{isLoading ? '—' : supportAgentCount}</strong>
        </article>
        <article className="admin-stat-card">
          <div><span>Customers</span><UserRound aria-hidden="true" size={17} /></div>
          <strong>{isLoading ? '—' : customerCount}</strong>
        </article>
      </div>
      <form className="admin-team-create-form" onSubmit={createAgent}>
        <div><strong>Create support agent</strong><small>New agents must replace the temporary password at first sign-in.</small></div>
        <label>Full name<input autoComplete="name" maxLength={100} minLength={2} onChange={(event) => setAgentName(event.target.value)} required value={agentName} /></label>
        <label>Email address<input autoComplete="email" maxLength={254} onChange={(event) => setAgentEmail(event.target.value)} required type="email" value={agentEmail} /></label>
        <button className="admin-primary-button" disabled={isCreatingAgent} type="submit">{isCreatingAgent ? 'Creating…' : 'Create agent'}</button>
      </form>
      {createdCredentials && (
        <div className="admin-temporary-credential" role="status">
          <strong>Temporary password for {createdCredentials.full_name}</strong>
          <code>{createdCredentials.temporaryPassword}</code>
          <small>Share this securely with the agent. It is displayed only until you leave this page.</small>
        </div>
      )}
      <section className="admin-panel admin-team-panel">
        <div className="admin-toolbar">
          <label className="admin-search"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search team members..." /></label>
          <label className="admin-filter admin-filter-select">
            <Filter aria-hidden="true" size={15} />
            <select aria-label="Filter team members by role" onChange={(event) => setRoleFilter(event.target.value)} value={roleFilter}>
              <option value="all">All roles</option>
              <option value="agent">Support agents</option>
              <option value="customer">Customers</option>
            </select>
            <ChevronDown aria-hidden="true" size={14} />
          </label>
          <label className="admin-filter admin-filter-select">
            <select aria-label="Sort team members by name" onChange={(event) => setSortOrder(event.target.value)} value={sortOrder}>
              <option value="asc">Name A–Z</option>
              <option value="desc">Name Z–A</option>
            </select>
            <ChevronDown aria-hidden="true" size={14} />
          </label>
        </div>
        <div className="admin-table-wrap">
          <table className="admin-table team-table">
            <thead>
              <tr>
                <th><span>Name</span><small>Member's name</small></th>
                <th><span>Email</span><small>Contact information</small></th>
                <th><span>Role</span><small>Support agent / Customer</small></th>
              </tr>
            </thead>
            <tbody>
              {isLoading
                ? <tr><td className="team-table-message" colSpan="3">Loading team members…</td></tr>
                : filtered.length
                  ? filtered.map((member) => (
                    <tr key={member._id}>
                      <td><div className="admin-person"><span className="admin-person-avatar sage">{(member.full_name || 'Team Member').split(' ').map((part) => part[0]).join('').slice(0, 2)}</span><span><strong>{member.full_name}</strong></span></div></td>
                      <td>{member.email}</td>
                      <td><span className="admin-role">{member.role === 'customer' ? 'Customer' : 'Support agent'}</span></td>
                    </tr>
                  ))
                  : <tr><td className="team-table-message" colSpan="3">{query || roleFilter !== 'all' ? 'No team members match these filters.' : 'No team members are available yet.'}</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </AdminLayout>
  )
}

export function KnowledgeBase() {
  const [query, setQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [files, setFiles] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [searchResults, setSearchResults] = useState(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [isSearching, setIsSearching] = useState(false)
  const fileInput = useRef(null)

  useEffect(() => {
    let active = true
    api.get('/admin/knowledge/documents')
      .then((response) => {
        if (active) setFiles(response.data.documents || [])
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Documents could not be loaded.')
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const pdfFiles = files.filter((file) => (file.name || '').toLowerCase().endsWith('.pdf'))
  const totalPdfSize = pdfFiles.reduce((total, file) => total + (Number(file.size) || 0), 0)
  const indexedPages = files.reduce(
    (total, file) => total + (file.status === 'indexed' ? Number(file.page_count) || 0 : 0),
    0,
  )
  const processingCount = files.filter((file) => file.status === 'processing').length
  const hasProcessingDocuments = processingCount > 0

  useEffect(() => {
    if (!hasProcessingDocuments) return undefined
    let active = true
    let timer
    async function pollDocumentStatus() {
      try {
        const response = await api.get('/admin/knowledge/documents')
        if (!active) return
        const documents = response.data.documents || []
        setFiles(documents)
        if (documents.some((document) => document.status === 'processing')) {
          timer = window.setTimeout(pollDocumentStatus, 1500)
        }
      } catch (requestError) {
        if (active) setError(requestError.response?.data?.detail || 'Document indexing status could not be refreshed.')
      }
    }
    timer = window.setTimeout(pollDocumentStatus, 1500)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [hasProcessingDocuments])

  const filtered = files.filter((file) => {
    const matchesName = (file.name || '').toLowerCase().includes(query.trim().toLowerCase())
    const matchesType = typeFilter === 'all' || (file.name || '').toLowerCase().endsWith(`.${typeFilter}`)
    return matchesName && matchesType
  })

  async function refreshDocuments() {
    setError('')
    setNotice('')
    setSearchResults(null)
    setIsRefreshing(true)
    try {
      const response = await api.get('/admin/knowledge/documents')
      setFiles(response.data.documents || [])
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Documents could not be refreshed.')
    } finally {
      setIsRefreshing(false)
    }
  }

  async function uploadFile(event) {
    const file = event.target.files?.[0]
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    setError('')
    setNotice('')
    setIsUploading(true)
    try {
      const uploadResponse = await api.post('/admin/knowledge/documents', form, { timeout: 120000 })
      const response = await api.get('/admin/knowledge/documents')
      const documents = response.data.documents || []
      setFiles(documents)
      setSearchResults(null)
      const uploadedDocument = documents.find((document) => document._id === uploadResponse.data.document_id)
      setNotice(uploadedDocument?.status === 'indexed'
        ? `${file.name} was uploaded and indexed.`
        : `${file.name} was uploaded. It will be searchable when indexing finishes.`)
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Document could not be uploaded.')
    } finally {
      event.target.value = ''
      setIsUploading(false)
    }
  }

  async function deleteFile(documentId) {
    setError('')
    setNotice('')
    try {
      await api.delete(`/admin/knowledge/documents/${encodeURIComponent(documentId)}`)
      setFiles((current) => current.filter((file) => file._id !== documentId))
      setSearchResults(null)
      setNotice('Document deleted.')
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Document could not be deleted.')
    }
  }

  async function searchContent() {
    if (!query.trim()) {
      setError('Enter a search term to search document content.')
      setSearchResults(null)
      return
    }
    setError('')
    setNotice('')
    setIsSearching(true)
    try {
      const response = await api.post('/admin/knowledge/search', { query: query.trim() })
      setSearchResults(response.data.matches || [])
    } catch (requestError) {
      setSearchResults(null)
      setError(requestError.response?.data?.detail || 'Knowledge search could not be completed.')
    } finally {
      setIsSearching(false)
    }
  }

  return (
    <AdminLayout activePage="knowledge" eyebrow="DOCUMENT MANAGEMENT" title="Knowledge Base" description="Upload policies, manage indexed documents and retrieve grounded content." actions={<button className="admin-primary-button" disabled={isUploading} type="button" onClick={() => fileInput.current?.click()}><Upload size={16} />{isUploading ? 'Uploading…' : 'Upload PDF'}</button>}>
      <input ref={fileInput} type="file" accept=".pdf,application/pdf" onChange={uploadFile} hidden />
      {error && <div aria-live="assertive" className="admin-error-notice">{error}</div>}
      {notice && <div aria-live="polite" className="admin-save-notice">{notice}</div>}
      <div className="admin-stat-grid knowledge-stats">
        {[
          ['Total documents', files.length, 'All knowledge sources'],
          ['Indexed pages', indexedPages, 'Across indexed documents'],
          ['PDF files', pdfFiles.length, `${formatFileSize(totalPdfSize)} stored`],
        ].map(([label, value, note]) => (
          <article className="admin-stat-card" key={label}><div><span>{label}</span><FileText size={18} /></div><strong>{value}</strong><small>{note}</small></article>
        ))}
      </div>
      <section className="admin-panel">
        <div className="admin-panel-heading"><div><h2>Knowledge documents</h2><p>Files available to support agents and AI responses</p></div></div>
        <div className="admin-toolbar">
          <label className="admin-search"><Search size={16} /><input aria-label="Search documents; press Enter to search indexed content" onChange={(event) => { setQuery(event.target.value); setSearchResults(null) }} onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); searchContent() } }} value={query} placeholder="Search documents…" /></label>
          <label className="admin-filter admin-filter-select">
            <Filter aria-hidden="true" size={15} />
            <select aria-label="Filter documents by type" onChange={(event) => setTypeFilter(event.target.value)} value={typeFilter}>
              <option value="all">All types</option>
              <option value="pdf">PDF</option>
            </select>
            <ChevronDown aria-hidden="true" size={14} />
          </label>
          <button className="admin-filter" disabled={isRefreshing} onClick={refreshDocuments} type="button"><RefreshCw className={isRefreshing ? 'admin-refreshing' : ''} size={15} />{isRefreshing ? 'Refreshing…' : 'Refresh'}</button>
        </div>
        <p className="admin-search-hint">Search filenames as you type. Press Enter to search indexed PDF content.</p>
        {isSearching && <p aria-live="polite" className="admin-search-status">Searching indexed content…</p>}
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead><tr><th>Document</th><th>Type</th><th>Size</th><th>Uploaded</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {isLoading
                ? <tr><td className="admin-document-empty" colSpan="6">Loading documents…</td></tr>
                : filtered.length
                  ? filtered.map((file) => (
                    <tr key={file._id}><td><div className="admin-document"><span><FileText size={16} /></span><strong>{file.name}</strong></div></td><td>PDF</td><td>{file.size ? formatFileSize(file.size) : '—'}</td><td>{file.created_at ? new Date(file.created_at).toLocaleString() : '—'}</td><td><span className={`admin-index-state ${file.status === 'processing' || file.status === 'failed' ? 'processing' : ''}`}><i />{file.status || 'unknown'}</span></td><td><div className="admin-document-actions"><button className="admin-icon-button quiet admin-delete-document-button" type="button" onClick={() => deleteFile(file._id)} aria-label={`Delete ${file.name}`} title="Delete document"><Trash2 aria-hidden="true" size={16} /></button></div></td></tr>
                  ))
                  : <tr><td className="admin-document-empty" colSpan="6">{files.length ? 'No documents match these filters.' : 'No documents have been uploaded yet.'}</td></tr>}
            </tbody>
          </table>
        </div>
        {searchResults !== null && (
          <div aria-live="polite" className="admin-knowledge-search-results">
            <h3>Search results</h3>
            {searchResults.length
              ? searchResults.map((result, index) => (
                <article key={`${result.source?.chunk_id || index}`}>
                  <strong>{result.source?.document_name || 'Knowledge document'}{result.source?.page_number ? ` · page ${result.source.page_number}` : ''}</strong>
                  <small>{Math.round((result.similarity || 0) * 100)}% relevance</small>
                  <p>{result.text}</p>
                </article>
              ))
              : <p>No matching content was found in the indexed documents.</p>}
          </div>
        )}
      </section>
    </AdminLayout>
  )
}

export function AdminAnalytics() {
  const [analytics, setAnalytics] = useState(null)
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [filters, setFilters] = useState({
    date_from: '',
    date_to: '',
    category: '',
    priority: '',
    status: '',
    agent: '',
  })
  useEffect(() => {
    let active = true
    const params = Object.fromEntries(Object.entries(filters).filter(([, value]) => value))
    api.get('/admin/analytics', { params })
      .then((response) => {
        if (active) {
          setAnalytics(response.data)
          setError('')
        }
      })
      .catch((requestError) => {
        if (active) {
          setAnalytics(null)
          setError(requestError.response?.data?.detail || 'Analytics could not be loaded.')
        }
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [filters])
  const updateFilter = (key, value) => {
      setIsLoading(true)
      setFilters((current) => ({ ...current, [key]: value }))
  }
  const clearFilters = () => {
      setIsLoading(true)
      setFilters({
        date_from: '',
        date_to: '',
        category: '',
        priority: '',
        status: '',
        agent: '',
      })
  }
  const categoryRows = analytics?.categories || []
  const sentimentRows = analytics?.sentiments || []
  const priorityRows = analytics?.priorities || []
  const statusRows = analytics?.statuses || []
  const agentRows = analytics?.agents || []
  const metricCards = [
    { label: 'Total tickets', value: analytics?.total_tickets ?? '—', Icon: Ticket },
    { label: 'Open tickets', value: analytics?.open_tickets ?? '—', Icon: Activity },
    { label: 'Resolved tickets', value: analytics?.resolved_tickets ?? '—', Icon: Check },
    {
      label: 'Avg. resolution',
      value: analytics?.average_resolution_hours == null
        ? '—'
        : `${analytics.average_resolution_hours} hrs`,
      Icon: Clock3,
    },
  ]

  return (
    <AdminLayout activePage="analytics" eyebrow="OPERATIONS INTELLIGENCE" title="Analytics" description="Explore ticket performance and customer trends using the filters below.">
      {error && <div aria-live="assertive" className="admin-save-notice">{error}</div>}
      <section aria-label="Analytics filters" className="admin-panel admin-analytics-filter-panel">
        <div className="admin-panel-heading admin-analytics-filter-heading">
          <div>
            <h2>Report filters</h2>
            <p>Choose a date range and ticket details to refine the report.</p>
          </div>
          <button className="admin-secondary-button" onClick={clearFilters} type="button">Reset filters</button>
        </div>
        <div className="admin-analytics-filter-grid">
          <label className="admin-analytics-filter-control">
            <span>From</span>
            <input aria-label="Analytics start date" onChange={(event) => updateFilter('date_from', event.target.value)} type="date" value={filters.date_from} />
          </label>
          <label className="admin-analytics-filter-control">
            <span>To</span>
            <input aria-label="Analytics end date" onChange={(event) => updateFilter('date_to', event.target.value)} type="date" value={filters.date_to} />
          </label>
          <label className="admin-analytics-filter-control">
            <span>Category</span>
            <select aria-label="Filter by category" onChange={(event) => updateFilter('category', event.target.value)} value={filters.category}>
              <option value="">All categories</option>
              {categoryRows.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </label>
          <label className="admin-analytics-filter-control">
            <span>Priority</span>
            <select aria-label="Filter by priority" onChange={(event) => updateFilter('priority', event.target.value)} value={filters.priority}>
              <option value="">All priorities</option>
              {priorityRows.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </label>
          <label className="admin-analytics-filter-control">
            <span>Status</span>
            <select aria-label="Filter by status" onChange={(event) => updateFilter('status', event.target.value)} value={filters.status}>
              <option value="">All statuses</option>
              {statusRows.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </label>
          <label className="admin-analytics-filter-control">
            <span>Agent</span>
            <select aria-label="Filter by agent" onChange={(event) => updateFilter('agent', event.target.value)} value={filters.agent}>
              <option value="">All agents</option>
              {agentRows.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </label>
        </div>
      </section>

      <div className="admin-stat-grid admin-analytics-stat-grid">
        {metricCards.map(({ label, value, Icon }) => (
          <article className="admin-stat-card admin-analytics-stat-card" key={label}>
            <div><span>{label}</span><Icon aria-hidden="true" size={18} /></div>
            <strong>{value}</strong>
          </article>
        ))}
      </div>

      {isLoading && (
        <div aria-live="polite" className="admin-analytics-loading">
          {analytics ? 'Updating analytics…' : 'Loading analytics…'}
        </div>
      )}
      {analytics && (
        <div className="admin-analytics-grid">
          <section className="admin-panel admin-analytics-card">
            <div className="admin-panel-heading">
              <div><h2>Ticket categories</h2><p>Ticket volume by category</p></div>
            </div>
            <AnalyticsBreakdown emptyLabel="No category data for these filters." rows={categoryRows} variant="categories" />
          </section>
          <section className="admin-panel admin-analytics-card">
            <div className="admin-panel-heading">
              <div><h2>Customer sentiment</h2><p>Recorded sentiment across matching tickets</p></div>
            </div>
            <AnalyticsBreakdown emptyLabel="No sentiment data for these filters." rows={sentimentRows} variant="sentiment" />
          </section>
          <section className="admin-panel admin-analytics-card">
            <div className="admin-panel-heading">
              <div><h2>Priority distribution</h2><p>Ticket count by priority</p></div>
            </div>
            <AnalyticsBreakdown emptyLabel="No priority data for these filters." rows={priorityRows} variant="priorities" />
          </section>
          <section className="admin-panel admin-analytics-card">
            <div className="admin-panel-heading">
              <div><h2>Ticket status</h2><p>Current status breakdown</p></div>
            </div>
            <AnalyticsBreakdown emptyLabel="No status data for these filters." rows={statusRows} variant="statuses" />
          </section>
        </div>
      )}
      {!isLoading && !analytics && !error && (
        <div className="admin-analytics-empty">No analytics data is available.</div>
      )}
    </AdminLayout>
  )
}

export function AdminSettings() {
  const [tab, setTab] = useState('SLA Policies')
  const [saveState, setSaveState] = useState('')
  const [sla, setSla] = useState({ first_response_hours: 4, critical: 2, high: 8, medium: 24, low: 72 })
  const [categories, setCategories] = useState([])
  const [integrations, setIntegrations] = useState(null)
  useEffect(() => {
    api.get('/admin/settings/sla')
      .then((response) => setSla(response.data))
      .catch(() => setSaveState('SLA settings could not be loaded'))
    api.get('/admin/settings/categories')
      .then((response) => setCategories(response.data.categories || []))
      .catch((requestError) => setSaveState(requestError.response?.data?.detail || 'Category settings could not be loaded'))
    api.get('/admin/settings/integrations')
      .then((response) => setIntegrations(response.data))
      .catch((requestError) => setSaveState(requestError.response?.data?.detail || 'Integration status could not be loaded'))
  }, [])
  async function save() {
    try {
      if (tab === 'SLA Policies') {
        await api.put('/admin/settings/sla', sla)
      } else if (tab === 'Categories') {
        const response = await api.put('/admin/settings/categories', { categories })
        setCategories(response.data.categories || [])
      } else {
        return
      }
      setSaveState('Settings saved')
    } catch (requestError) {
      setSaveState(requestError.response?.data?.detail || 'Settings could not be saved')
    }
    window.setTimeout(() => setSaveState(''), 1800)
  }

  return (
    <AdminLayout activePage="settings" eyebrow="SYSTEM CONTROL" title="Settings" description="Configure SLA policies and ticket categories; view active AI and integration configuration." actions={['SLA Policies', 'Categories'].includes(tab) && <button className="admin-primary-button" type="button" onClick={save}><Check size={16} />Save changes</button>}>
      <section className="admin-panel">
        <div className="admin-tabs">{['SLA Policies','Categories','AI Configuration','Integrations'].map((item) => <button className={tab === item ? 'active' : ''} onClick={() => setTab(item)} type="button" key={item}>{item}</button>)}</div>
        {saveState && <div className="admin-save-notice">{saveState}</div>}
        {tab === 'SLA Policies' ? (
          <div className="admin-settings-grid">
            <article className="admin-setting-row"><div><span className="admin-badge">First response</span><small>Initial customer response</small></div><label>Target (hours)<input type="number" min="1" max="720" value={sla.first_response_hours} onChange={(event) => setSla((current) => ({ ...current, first_response_hours: Number(event.target.value) }))} /></label></article>
            {[['Critical','critical'],['High','high'],['Medium','medium'],['Low','low']].map(([priority,key]) => (
              <article className="admin-setting-row" key={priority}><div><span className={`admin-badge ${priority.toLowerCase()}`}>{priority}</span><small>Priority policy</small></div><label>Resolution target (hours)<input type="number" min="1" max="720" value={sla[key]} onChange={(event) => setSla((current) => ({ ...current, [key]: Number(event.target.value) }))} /></label></article>
            ))}
          </div>
        ) : tab === 'Categories' ? (
          <div className="admin-category-settings">
            {categories.map((category) => (
              <label key={category.name}>
                <span><i />{category.name}</span>
                <button
                  type="button"
                  aria-label={`${category.is_active ? 'Disable' : 'Enable'} ${category.name}`}
                  aria-pressed={category.is_active}
                  className={`admin-switch${category.is_active ? ' on' : ''}`}
                  onClick={() => setCategories((current) => current.map((item) => item.name === category.name ? { ...item, is_active: !item.is_active } : item))}
                ><span /></button>
              </label>
            ))}
            {!categories.length && <p>Category settings could not be loaded. Refresh the page to try again.</p>}
          </div>
        ) : tab === 'AI Configuration' ? (
          <div className="admin-settings-grid ai-settings">
            <article className="admin-setting-row"><div><span className="admin-badge">Ticket analysis and reply drafts</span><small>AI availability is determined by the server configuration.</small></div><strong>{integrations ? (integrations.groq_ai?.configured ? 'Configured' : 'Not configured') : 'Loading…'}</strong></article>
            <p>Response rules and retrieval thresholds are currently managed by the backend. This page does not offer editable controls for them.</p>
          </div>
        ) : (
          <div className="admin-integrations">
            {integrations ? Object.entries(integrations).map(([key, integration]) => (
              <div key={key}>
                <span className="admin-integration-icon"><Activity size={17} /></span>
                <span><strong>{key.replaceAll('_', ' ')}</strong><small>{integration.description}</small></span>
                <span className="admin-status-connected">{integration.configured ? 'Configured' : 'Not configured'}</span>
              </div>
            )) : <p>Integration status is loading or unavailable.</p>}
          </div>
        )}
      </section>
    </AdminLayout>
  )
}

export function AuditLogs() {
  const [query, setQuery] = useState('')
  const [eventType, setEventType] = useState('all')
  const [dateRange, setDateRange] = useState('today')
  const [logs, setLogs] = useState([])
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [selectedLog, setSelectedLog] = useState(null)
  const detailsDialogRef = useRef(null)

  useEffect(() => {
    let active = true
    api.get('/admin/audit')
      .then((response) => {
        if (active) setLogs(response.data.logs || [])
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Audit logs could not be loaded.')
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    const dialog = detailsDialogRef.current
    if (!dialog) return
    if (selectedLog && !dialog.open) dialog.showModal()
    if (!selectedLog && dialog.open) dialog.close()
  }, [selectedLog])

  const eventTypes = useMemo(
    () => [...new Set(logs.map((row) => row.action).filter(Boolean))].sort(),
    [logs],
  )
  const filtered = useMemo(() => {
    const now = new Date()
    const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate())
    const rangeStart = dateRange === 'today'
      ? todayStart
      : dateRange === '7'
        ? new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000)
        : dateRange === '30'
          ? new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000)
          : null
    const search = query.trim().toLowerCase()

    return logs.filter((row) => {
      const matchesType = eventType === 'all' || row.action === eventType
      const matchesSearch = `${row.action || ''} ${row.actor_name || ''} ${row.target || ''}`.toLowerCase().includes(search)
      const timestamp = row.created_at ? new Date(row.created_at) : null
      const matchesDate = !rangeStart || (timestamp && !Number.isNaN(timestamp.getTime()) && timestamp >= rangeStart)
      return matchesType && matchesSearch && matchesDate
    })
  }, [dateRange, eventType, logs, query])

  function exportLogs() {
    const csv = [
      'Timestamp,Actor,Action,Target',
      ...filtered.map((row) => [
        row.created_at || '',
        row.actor_name || '',
        row.action || '',
        row.target || '',
      ].map((value) => `"${String(value).replaceAll('"', '""')}"`).join(',')),
    ].join('\n')
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'supportops-audit-log.csv'
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <AdminLayout activePage="audit" eyebrow="ACCOUNTABILITY" title="Audit Logs" description="Track ticket changes, agent actions and AI approval activity." actions={<button className="admin-secondary-button" type="button" onClick={exportLogs}><Download size={16} />Export logs</button>}>
      {error && <div className="admin-save-notice">{error}</div>}
      <section className="admin-panel">
        <div className="admin-toolbar">
          <label className="admin-search"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search audit events…" /></label>
          <label className="admin-filter admin-filter-select">
            <Filter aria-hidden="true" size={15} />
            <select aria-label="Filter audit logs by event type" onChange={(event) => setEventType(event.target.value)} value={eventType}>
              <option value="all">All event types</option>
              {eventTypes.map((type) => <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}
            </select>
            <ChevronDown aria-hidden="true" size={14} />
          </label>
          <label className="admin-filter admin-filter-select">
            <select aria-label="Filter audit logs by date" onChange={(event) => setDateRange(event.target.value)} value={dateRange}>
              <option value="today">Today</option>
              <option value="7">Last 7 days</option>
              <option value="30">Last 30 days</option>
              <option value="all">All time</option>
            </select>
            <ChevronDown aria-hidden="true" size={14} />
          </label>
        </div>
        <div className="admin-audit-list">
          {isLoading
            ? <p className="admin-audit-empty">Loading audit events…</p>
            : filtered.length
              ? filtered.map((row) => (
            <article key={row._id}>
              <span className="admin-audit-icon sage"><ShieldCheck size={16} /></span>
              <div><strong>{(row.action || 'Unknown event').replaceAll('_', ' ')}</strong><p><b>{row.actor_name || 'Unknown user'}</b> · {row.target || '—'}</p></div>
              <span className="admin-audit-type">Audit</span>
              <time>{row.created_at ? new Date(row.created_at).toLocaleString() : '—'}</time>
              <button className="admin-icon-button quiet" type="button" aria-label={`View details for ${row.action || 'audit event'}`} onClick={() => setSelectedLog(row)}><Eye size={17} /></button>
            </article>
              ))
              : <p className="admin-audit-empty">{logs.length ? 'No audit events match these filters.' : 'No audit events have been recorded yet.'}</p>}
        </div>
      </section>
      <dialog
        aria-labelledby="audit-details-title"
        className="admin-audit-dialog"
        onCancel={(event) => {
          event.preventDefault()
          setSelectedLog(null)
        }}
        onClick={(event) => {
          if (event.target === event.currentTarget) setSelectedLog(null)
        }}
        ref={detailsDialogRef}
      >
        {selectedLog && (
          <>
            <div className="admin-audit-dialog-header">
              <div>
                <span className="admin-eyebrow">AUDIT EVENT</span>
                <h2 id="audit-details-title">{(selectedLog.action || 'Unknown event').replaceAll('_', ' ')}</h2>
              </div>
              <button aria-label="Close event details" className="admin-modal-close" onClick={() => setSelectedLog(null)} type="button">×</button>
            </div>
            <dl className="admin-audit-details">
              <div><dt>Actor</dt><dd>{selectedLog.actor_name || 'Unknown user'}</dd></div>
              <div><dt>Target</dt><dd>{selectedLog.target || '—'}</dd></div>
              <div><dt>Time</dt><dd>{selectedLog.created_at ? new Date(selectedLog.created_at).toLocaleString() : '—'}</dd></div>
              {selectedLog.metadata && Object.keys(selectedLog.metadata).length > 0 && (
                <div><dt>Additional details</dt><dd><pre>{JSON.stringify(selectedLog.metadata, null, 2)}</pre></dd></div>
              )}
            </dl>
          </>
        )}
      </dialog>
    </AdminLayout>
  )
}
