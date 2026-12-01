import { useEffect, useMemo, useState } from 'react'
import { RefreshCw, Send, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import AgentPageLayout from '../components/AgentPageLayout'
import api from '../services/api'

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string' ? detail : 'The AI review queue could not be loaded.'
}

function AIResponseReview() {
  const [drafts, setDrafts] = useState([])
  const [selectedId, setSelectedId] = useState('')
  const [editedBodies, setEditedBodies] = useState({})
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const selectedDraft = useMemo(
    () => drafts.find((draft) => draft.draft_id === selectedId),
    [drafts, selectedId],
  )
  const body = selectedDraft
    ? editedBodies[selectedDraft.draft_id] ?? selectedDraft.body
    : ''

  useEffect(() => {
    let active = true
    api.get('/agents/ai-review')
      .then((response) => {
        if (!active) return
        const items = response.data.drafts || []
        setDrafts(items)
        setSelectedId((current) => items.some((item) => item.draft_id === current)
          ? current
          : items[0]?.draft_id || '')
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

  async function regenerateDraft() {
    if (!selectedDraft) return
    setIsSaving(true)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const response = await api.post(
        `/agents/ai-review/${encodeURIComponent(selectedDraft.draft_id)}/regenerate`,
        {},
        { timeout: 45000 },
      )
      setDrafts((current) => current.map((draft) => (
        draft.draft_id === response.data.draft_id
          ? { ...draft, body: response.data.body, created_at: response.data.created_at }
          : draft
      )))
      setEditedBodies((current) => ({ ...current, [response.data.draft_id]: response.data.body }))
      setSuccessMessage('A new draft is ready. Review it before approving.')
    } catch (error) {
      setErrorMessage(getErrorMessage(error))
    } finally {
      setIsSaving(false)
    }
  }

  async function reviewDraft(action) {
    if (!selectedDraft) return
    setIsSaving(true)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const response = await api.patch(
        `/agents/ai-review/${encodeURIComponent(selectedDraft.draft_id)}`,
        { action, body },
      )
      setDrafts((current) => current.filter((draft) => draft.draft_id !== selectedDraft.draft_id))
      setEditedBodies((current) => {
        const next = { ...current }
        delete next[selectedDraft.draft_id]
        return next
      })
      setSelectedId('')
      setSuccessMessage(response.data.status === 'approved'
        ? 'Reply sent to the customer conversation.'
        : 'Reply rejected and removed from the review queue.')
    } catch (error) {
      setErrorMessage(getErrorMessage(error))
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <AgentPageLayout
      activePage="aiReview"
      description="Edit each AI suggestion and approve the replies you want to send to customers."
      eyebrow="HUMAN-IN-THE-LOOP"
      title="AI Response Review"
    >
      <div className="agent-feature-notice">
        Approval posts the reviewed reply to the customer's ticket conversation and sends an in-app
        notification. It does not send email.
      </div>
      {errorMessage && <div aria-live="assertive" className="agent-feature-error">{errorMessage}</div>}
      {successMessage && <div aria-live="polite" className="agent-feature-success">{successMessage}</div>}
      {isLoading ? (
        <div className="agent-feature-empty">Loading response drafts…</div>
      ) : drafts.length === 0 ? (
        <div className="agent-feature-empty">
          No replies are waiting for review. Create a draft from <Link to="/ai-insights">AI Ticket Insights</Link>.
        </div>
      ) : (
        <div className="agent-feature-two-column">
          <section aria-label="Pending AI drafts" className="agent-feature-panel">
            <h2>Pending drafts <span className="agent-feature-count">{drafts.length}</span></h2>
            <div className="agent-feature-queue">
              {drafts.map((draft) => (
                <button
                  className={`agent-feature-queue-item${selectedId === draft.draft_id ? ' selected' : ''}`}
                  key={draft.draft_id}
                  onClick={() => setSelectedId(draft.draft_id)}
                  type="button"
                >
                  <strong>{draft.subject || draft.ticket_id}</strong>
                  <span>{draft.ticket_id} · {draft.category} · {draft.priority}</span>
                  <span>Generated {new Date(draft.created_at).toLocaleString()}</span>
                </button>
              ))}
            </div>
          </section>

          <section aria-label="Review selected draft" className="agent-feature-panel">
            {selectedDraft ? (
              <>
                <div className="agent-feature-panel-heading">
                  <div>
                    <span className="create-ticket-eyebrow">{selectedDraft.ticket_id}</span>
                    <h2>{selectedDraft.subject}</h2>
                  </div>
                  <Link className="agent-feature-text-link" to={`/tickets/${encodeURIComponent(selectedDraft.ticket_id)}`}>
                    Open ticket
                  </Link>
                </div>
                <label className="agent-feature-field" htmlFor="review-draft-body">
                  Edit AI-generated reply
                  <textarea
                    id="review-draft-body"
                    maxLength={10000}
                    onChange={(event) => setEditedBodies((current) => ({
                      ...current,
                      [selectedDraft.draft_id]: event.target.value,
                    }))}
                    value={body}
                  />
                </label>
                {selectedDraft.rag_status === 'unavailable' && (
                  <div className="agent-feature-notice" role="status">
                    Knowledge retrieval was unavailable. Review policy details carefully before approving.
                  </div>
                )}
                {selectedDraft.rag_status === 'no_relevant_sources' && (
                  <div className="agent-feature-notice" role="status">
                    No relevant knowledge source was found. Verify any policy or account-specific statements.
                  </div>
                )}
                {selectedDraft.rag_sources?.length > 0 && (
                  <div className="agent-feature-notice">
                    <strong>Knowledge sources</strong>
                    <ul className="agent-feature-list">
                      {selectedDraft.rag_sources.map((source, index) => (
                        <li key={`${source.source?.chunk_id}-${index}`}>
                          {source.source?.document_name || 'Document'} · page {source.source?.page_number || '?'}
                          {' '}· {Math.round((source.similarity || 0) * 100)}% match
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="agent-feature-actions agent-feature-review-actions">
                  <button
                    className="agent-feature-button secondary"
                    disabled={isSaving}
                    onClick={regenerateDraft}
                    type="button"
                  >
                    <RefreshCw aria-hidden="true" size={15} /> Regenerate
                  </button>
                  <button
                    className="agent-feature-button danger"
                    disabled={isSaving}
                    onClick={() => reviewDraft('reject')}
                    type="button"
                  >
                    <X aria-hidden="true" size={15} /> Reject
                  </button>
                  <button
                    className="agent-feature-button"
                    disabled={isSaving || !body.trim()}
                    onClick={() => reviewDraft('approve')}
                    type="button"
                  >
                    <Send aria-hidden="true" size={15} /> Approve &amp; send
                  </button>
                </div>
              </>
            ) : (
              <div className="agent-feature-empty">Select a draft to review.</div>
            )}
          </section>
        </div>
      )}
    </AgentPageLayout>
  )
}

export default AIResponseReview
