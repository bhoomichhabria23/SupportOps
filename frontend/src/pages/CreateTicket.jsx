import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  ChevronRight,
  FileText,
  MessageCircle,
  Paperclip,
  Plus,
  ShieldAlert,
  Ticket,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import WorkspaceNavbar from '../components/WorkspaceNavbar'
import api from '../services/api'
import './CreateTicket.css'

const priorities = ['Low', 'Medium', 'High', 'Critical']
const statuses = ['Open', 'In Progress', 'Waiting for Customer']
const acceptedExtensions = new Set([
  '.csv',
  '.docx',
  '.gif',
  '.jpeg',
  '.jpg',
  '.pdf',
  '.png',
  '.txt',
  '.webp',
  '.xlsx',
])
const maxFiles = 5
const maxFileSize = 5 * 1024 * 1024
const initialForm = {
  customer_name: '',
  customer_email: '',
  category: '',
  subject: '',
  status: 'Open',
  priority: 'Medium',
  message: '',
}
function formatFileSize(size) {
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function CreateTicket() {
  const fileInputRef = useRef(null)
  const [form, setForm] = useState(initialForm)
  const [files, setFiles] = useState([])
  const [errorMessage, setErrorMessage] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [createdTicket, setCreatedTicket] = useState(null)
  const [categories, setCategories] = useState([])

  useEffect(() => {
    let active = true
    api.get('/agents/categories')
      .then((response) => {
        if (active) setCategories(response.data.categories || [])
      })
      .catch((error) => {
        if (active) setErrorMessage(error.response?.data?.detail || 'Ticket categories could not be loaded.')
      })
    return () => {
      active = false
    }
  }, [])

  function updateField(event) {
    const { name, value } = event.target
    setForm((current) => ({ ...current, [name]: value }))
  }

  function addFiles(fileList) {
    const candidates = Array.from(fileList || [])
    const nextFiles = [...files]
    let validationMessage = ''

    for (const file of candidates) {
      const extension = `.${file.name.split('.').pop().toLowerCase()}`
      if (!acceptedExtensions.has(extension)) {
        validationMessage = `${file.name} is not a supported file type.`
        continue
      }
      if (file.size > maxFileSize) {
        validationMessage = `${file.name} is larger than the 5 MB limit.`
        continue
      }
      if (nextFiles.some((existing) => existing.name === file.name && existing.size === file.size)) {
        continue
      }
      if (nextFiles.length >= maxFiles) {
        validationMessage = `You can attach up to ${maxFiles} files.`
        break
      }
      nextFiles.push(file)
    }

    setFiles(nextFiles)
    setErrorMessage(validationMessage)
  }

  function removeFile(indexToRemove) {
    setFiles((current) => current.filter((_, index) => index !== indexToRemove))
    setErrorMessage('')
  }

  async function submitTicket(event) {
    event.preventDefault()
    setErrorMessage('')
    setIsSubmitting(true)

    const payload = new FormData()
    for (const [key, value] of Object.entries(form)) {
      payload.append(key, value)
    }
    files.forEach((file) => payload.append('attachments', file))

    try {
      const response = await api.post('/tickets', payload)
      setCreatedTicket(response.data)
    } catch (error) {
      const detail = error.response?.data?.detail
      setErrorMessage(
        typeof detail === 'string'
          ? detail
          : 'The ticket could not be saved. Check that the SupportOps API and database are running, then try again.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  function createAnotherTicket() {
    setForm(initialForm)
    setFiles([])
    setCreatedTicket(null)
    setErrorMessage('')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <div className="create-ticket-page">
      <WorkspaceNavbar activePage="tickets" />

      <div className="create-ticket-main">
        <header className="create-ticket-topbar">
          <div className="create-ticket-breadcrumb">
            <Link to="/dashboard">Workspace</Link>
            <ChevronRight aria-hidden="true" size={15} />
            <Link to="/dashboard#queue">Tickets</Link>
            <ChevronRight aria-hidden="true" size={15} />
            <strong>New ticket</strong>
          </div>
          <Link className="create-ticket-back-link" to="/dashboard">
            Back to dashboard <ArrowUpRight aria-hidden="true" size={14} />
          </Link>
        </header>

        <main className="create-ticket-content">
          <div className="create-ticket-heading">
            <div>
              <span className="create-ticket-eyebrow">SUPPORT OPERATIONS</span>
              <h1>Create a new ticket</h1>
              <p>Capture the customer’s issue, add context, and route it to the right team.</p>
            </div>
            <span className="create-ticket-heading-mark">
              <Ticket aria-hidden="true" size={21} />
            </span>
          </div>

          {createdTicket ? (
            <section aria-live="polite" className="ticket-created-card">
              <span className="ticket-created-icon">
                <Check aria-hidden="true" size={25} />
              </span>
              <span className="ticket-created-eyebrow">TICKET SAVED</span>
              <h2>Your ticket is in the workspace.</h2>
              <p>
                Ticket <strong>{createdTicket.ticket_id}</strong> was saved with{' '}
                {createdTicket.attachments.length === 1
                  ? '1 attachment'
                  : `${createdTicket.attachments.length} attachments`}
                .
              </p>
              <div className="ticket-created-actions">
                <button className="create-ticket-button secondary" onClick={createAnotherTicket} type="button">
                  <Plus aria-hidden="true" size={16} /> Create another
                </button>
                <Link className="create-ticket-button primary" to="/dashboard">
                  Back to dashboard <ArrowUpRight aria-hidden="true" size={15} />
                </Link>
              </div>
            </section>
          ) : (
            <form className="create-ticket-layout" onSubmit={submitTicket}>
              <div className="create-ticket-form-column">
                <section aria-labelledby="ticket-details-title" className="create-ticket-card">
                  <div className="create-ticket-card-heading">
                    <span className="create-ticket-section-icon">
                      <FileText aria-hidden="true" size={17} />
                    </span>
                    <span>
                      <h2 id="ticket-details-title">Ticket details</h2>
                      <p>Tell us who needs help and what happened.</p>
                    </span>
                  </div>

                  <div className="create-ticket-field-grid">
                    <label className="create-ticket-field full">
                      <span>Category / department <i>*</i></span>
                      <select
                        autoComplete="off"
                        name="category"
                        onChange={updateField}
                        required
                        value={form.category}
                      >
                        <option disabled value="">Choose a category</option>
                        {categories.map((category) => (
                          <option key={category} value={category}>{category}</option>
                        ))}
                      </select>
                    </label>

                    <label className="create-ticket-field">
                      <span>Customer name <i>*</i></span>
                      <input
                        autoComplete="name"
                        maxLength={100}
                        name="customer_name"
                        onChange={updateField}
                        placeholder="Name of the person requesting help"
                        required
                        value={form.customer_name}
                      />
                    </label>
                    <label className="create-ticket-field">
                      <span>Customer email</span>
                      <input
                        autoComplete="email"
                        maxLength={254}
                        name="customer_email"
                        onChange={updateField}
                        placeholder="name@example.com"
                        type="email"
                        value={form.customer_email}
                      />
                    </label>

                    <label className="create-ticket-field">
                      <span>Ticket subject <i>*</i></span>
                      <input
                        maxLength={150}
                        name="subject"
                        onChange={updateField}
                        placeholder="Summarize the customer’s issue"
                        required
                        value={form.subject}
                      />
                    </label>
                    <label className="create-ticket-field">
                      <span>Ticket number</span>
                      <input
                        className="ticket-number-field"
                        readOnly
                        value="Assigned when ticket is created"
                      />
                    </label>

                    <label className="create-ticket-field">
                      <span>Status</span>
                      <select name="status" onChange={updateField} value={form.status}>
                        {statuses.map((status) => (
                          <option key={status} value={status}>{status}</option>
                        ))}
                      </select>
                    </label>
                    <label className="create-ticket-field">
                      <span>Priority <i>*</i></span>
                      <select name="priority" onChange={updateField} value={form.priority}>
                        {priorities.map((priority) => (
                          <option key={priority} value={priority}>{priority}</option>
                        ))}
                      </select>
                    </label>
                  </div>

                  <label className="create-ticket-field message-field">
                    <span>Message <i>*</i></span>
                    <textarea
                      maxLength={10000}
                      name="message"
                      onChange={updateField}
                      placeholder="Describe the issue, what the customer has tried, and any useful context."
                      required
                      rows={7}
                      value={form.message}
                    />
                    <small>{form.message.length.toLocaleString()} / 10,000 characters</small>
                  </label>
                </section>

                <div className="create-ticket-form-actions">
                  <Link className="create-ticket-cancel" to="/dashboard">
                    <ArrowLeft aria-hidden="true" size={15} /> Cancel
                  </Link>
                  <button
                    className="create-ticket-button primary"
                    disabled={isSubmitting}
                    type="submit"
                  >
                    {isSubmitting ? 'Creating ticket…' : 'Create ticket'}
                    {!isSubmitting && <ArrowUpRight aria-hidden="true" size={15} />}
                  </button>
                </div>
              </div>

              <aside className="create-ticket-side-column">
                <section aria-labelledby="attachments-title" className="create-ticket-card upload-card">
                  <div className="create-ticket-card-heading">
                    <span className="create-ticket-section-icon coral">
                      <Paperclip aria-hidden="true" size={17} />
                    </span>
                    <span>
                      <h2 id="attachments-title">Attachments</h2>
                      <p>Add screenshots or documents.</p>
                    </span>
                    <span className="attachment-count">{files.length}/{maxFiles}</span>
                  </div>

                  <div
                    className={`ticket-drop-zone${isDragging ? ' is-dragging' : ''}`}
                    onDragEnter={(event) => {
                      event.preventDefault()
                      setIsDragging(true)
                    }}
                    onDragLeave={(event) => {
                      event.preventDefault()
                      setIsDragging(false)
                    }}
                    onDragOver={(event) => event.preventDefault()}
                    onDrop={(event) => {
                      event.preventDefault()
                      setIsDragging(false)
                      addFiles(event.dataTransfer.files)
                    }}
                  >
                    <span className="ticket-drop-icon">
                      <UploadCloud aria-hidden="true" size={22} />
                    </span>
                    <strong>Drag files here to upload</strong>
                    <span>or</span>
                    <button
                      className="ticket-browse-button"
                      onClick={() => fileInputRef.current?.click()}
                      type="button"
                    >
                      Browse files
                    </button>
                    <input
                      accept=".csv,.docx,.gif,.jpeg,.jpg,.pdf,.png,.txt,.webp,.xlsx"
                      aria-label="Choose ticket attachments"
                      className="ticket-file-input"
                      multiple
                      onChange={(event) => {
                        addFiles(event.target.files)
                        event.target.value = ''
                      }}
                      ref={fileInputRef}
                      type="file"
                    />
                    <small>PDF, images, text, CSV, DOCX or XLSX · 5 MB each</small>
                  </div>

                  {files.length > 0 && (
                    <ul aria-label="Selected attachments" className="ticket-file-list">
                      {files.map((file, index) => (
                        <li key={`${file.name}-${file.size}-${file.lastModified}`}>
                          <span className="ticket-file-icon">
                            <FileText aria-hidden="true" size={16} />
                          </span>
                          <span className="ticket-file-details">
                            <strong title={file.name}>{file.name}</strong>
                            <small>{formatFileSize(file.size)}</small>
                          </span>
                          <button
                            aria-label={`Remove ${file.name}`}
                            className="ticket-file-remove"
                            onClick={() => removeFile(index)}
                            type="button"
                          >
                            <Trash2 aria-hidden="true" size={15} />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section aria-labelledby="priority-guide-title" className="create-ticket-help-card">
                  <span className="ticket-help-icon">
                    <ShieldAlert aria-hidden="true" size={18} />
                  </span>
                  <div>
                    <h2 id="priority-guide-title">A useful handoff starts here.</h2>
                    <p>
                      Add steps already tried and any relevant order or account details. Choose
                      priority based on the customer impact.
                    </p>
                  </div>
                  <Link to="/dashboard#queue">
                    View ticket queue <ArrowUpRight aria-hidden="true" size={14} />
                  </Link>
                </section>
              </aside>

              {errorMessage && (
                <div aria-live="assertive" className="create-ticket-error">
                  <MessageCircle aria-hidden="true" size={17} />
                  <span>{errorMessage}</span>
                </div>
              )}
            </form>
          )}

          <p className="create-ticket-data-note">
            New tickets and their attachments are stored in your configured SupportOps database.
          </p>
        </main>
      </div>
    </div>
  )
}

export default CreateTicket
