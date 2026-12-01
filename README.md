# SupportOps – AI-Powered Customer Support Management System

SupportOps is a full-stack customer support management platform designed to streamline ticket handling through role-based access, AI-powered assistance, and SLA monitoring. It provides dedicated workspaces for customers, support agents, and administrators.

## **Features**

- **Role-Based Access:** Separate dashboards for Customers, Support Agents, and Administrators.
- **Ticket Management:** Create, assign, track, update, and resolve support tickets.
- **AI Ticket Analysis:** Generate ticket summaries, sentiment analysis, priority suggestions, and recommendations.
- **AI Response Assistance:** Generate and review AI-powered customer response drafts before approval.
- **SLA Monitoring:** Track response and resolution deadlines and manage escalations.
- **Knowledge Management:** Upload PDF documents for AI-powered knowledge retrieval.
- **Analytics Dashboard:** Monitor ticket volume, resolution time, SLA compliance, and agent performance.
- **Team Management:** Create and manage support agent accounts.
- **Notifications:** Keep customers updated on ticket activities.
- **Audit Logs:** Track administrative activities.

## **Technology Stack**

| Frontend | Backend | Database & AI |
|---|---|---|
| React | Python | MongoDB |
| Vite | FastAPI | 
| React Router | Uvicorn | Groq API |
| Tailwind CSS | PyMongo | Sentence Transformers |
| Recharts |

## **User Roles**

**Customer**
- Create and track support tickets.
- Reply to support agents.
- Receive notifications.
- Rate resolved tickets.
- Manage profile details.

**Support Agent**
- Manage assigned tickets.
- Respond to customer queries.
- Update ticket status and priority.
- Use AI-powered ticket insights and response assistance.
- Monitor SLAs and view analytics.

**Administrator**
- Assign tickets to support agents.
- Create and manage agent accounts.
- Configure SLA settings and ticket categories.
- Manage knowledge documents.
- View analytics and audit logs.

## **Application Workflow**

1. Customers create support tickets.
2. Administrators assign tickets to support agents.
3. Agents review tickets and respond to customers.
4. AI assists agents with ticket analysis and response suggestions.
5. SLA monitoring tracks response and resolution deadlines.
6. Customers track progress and rate resolved tickets.

## **Project Structure**

```text
SupportOps/
├── backend/
│   ├── app/
│   │   ├── routes/
│   │   ├── services/
│   │   ├── main.py
│   │   ├── config.py
│   │   └── database.py
│   ├── scripts/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── auth/
│   │   ├── components/
│   │   ├── pages/
│   │   └── services/
│   └── package.json
│
└── README.md
```

## **Installation and Setup**

### Backend Setup

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
```

Activate the virtual environment and install dependencies:

```bash
pip install -r backend/requirements.txt
```

Configure the required environment variables in the root `.env` file.

Start the backend:

```bash
cd backend
python -m uvicorn app.main:app --reload --env-file ..\.env --port 8003
```

### Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```
