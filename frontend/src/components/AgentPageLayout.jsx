import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import WorkspaceNavbar from './WorkspaceNavbar'
import '../pages/CreateTicket.css'
import '../pages/AgentPages.css'

function AgentPageLayout({ activePage, eyebrow, title, description, children }) {
  return (
    <div className="create-ticket-page agent-feature-page">
      <WorkspaceNavbar activePage={activePage} />
      <div className="create-ticket-main agent-feature-main">
        <header className="create-ticket-topbar agent-feature-topbar">
          <div className="create-ticket-breadcrumb">
            <Link to="/dashboard">Workspace</Link>
            <ChevronRight aria-hidden="true" size={15} />
            <strong>{title}</strong>
          </div>
        </header>
        <main className="create-ticket-content agent-feature-content">
          <div className="agent-feature-heading">
            <span className="create-ticket-eyebrow">{eyebrow}</span>
            <h1>{title}</h1>
            <p>{description}</p>
          </div>
          {children}
        </main>
      </div>
    </div>
  )
}

export default AgentPageLayout
