import { useEffect, useRef, useState } from "react"

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"

const suggestions = [
  { icon: "↗", title: "Check an order", prompt: "Can you check the status of order 1?" },
  { icon: "◈", title: "Payment issue", prompt: "My payment was deducted but my order is not confirmed. Please check order 1." },
  { icon: "⌕", title: "Find a policy", prompt: "What is the refund policy for a cancelled order?" }
]

function Icon({ name, size = 18 }) {
  const paths = {
    spark: <><path d="m12 3 1.6 5.4L19 10l-5.4 1.6L12 17l-1.6-5.4L5 10l5.4-1.6L12 3Z" /><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z" /></>,
    plus: <><path d="M12 5v14" /><path d="M5 12h14" /></>,
    panel: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16" /></>,
    search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
    book: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v17H6.5A2.5 2.5 0 0 1 4 17.5v-12Z" /><path d="M4 16h16M8 7h8M8 11h6" /></>,
    box: <><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 8 9 5 9-5M3 8v9l9 5 9-5V8M12 13v9" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    arrow: <><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></>,
    chevron: <path d="m9 18 6-6-6-6" />,
    stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
    check: <path d="m5 12 4 4L19 6" />,
    terminal: <><path d="m4 17 6-5-6-5" /><path d="M12 19h8" /></>,
    mic: <><rect x="9" y="3" width="6" height="12" rx="3" /><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8" /></>
  }
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>
}

function formatValue(value) {
  if (typeof value === "string") return value
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function App() {
  const [threadId, setThreadId] = useState(() => crypto.randomUUID())
  const [messages, setMessages] = useState([])
  const [activity, setActivity] = useState([])
  const [draft, setDraft] = useState("")
  const [streaming, setStreaming] = useState(false)
  const [pendingApproval, setPendingApproval] = useState(null)
  const [showActivity, setShowActivity] = useState(true)
  const [error, setError] = useState("")
  const abortRef = useRef(null)
  const feedRef = useRef(null)
  const inputRef = useRef(null)
  const activeAssistantId = useRef(null)

  useEffect(() => {
    feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight, behavior: "smooth" })
  }, [messages, activity, pendingApproval])

  const addActivity = (kind, title, detail = "", state = "complete", id = crypto.randomUUID()) => {
    setActivity(previous => [...previous, { id, kind, title, detail, state, time: new Date() }])
    return id
  }

  const updateToolStep = (toolId, patch) => {
    setMessages(previous => previous.map(message => message.id === "active-assistant"
      ? { ...message, steps: message.steps.map(step => step.id === toolId ? { ...step, ...patch } : step) }
      : message))
  }

  const streamRequest = async ({ message, approved }) => {
    setError("")
    setStreaming(true)
    setPendingApproval(null)
    const assistantId = message ? crypto.randomUUID() : activeAssistantId.current || crypto.randomUUID()
    activeAssistantId.current = assistantId
    if (message) {
      setMessages(previous => [
        ...previous,
        { id: crypto.randomUUID(), role: "user", content: message },
        { id: assistantId, role: "assistant", content: "", steps: [] }
      ])
    }
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const response = await fetch(`${API_URL}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ thread_id: threadId, message, approved }),
        signal: controller.signal
      })
      if (!response.ok || !response.body) throw new Error(`Chat service returned ${response.status}`)
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ""
      let activeToolIds = []
      const handleEvent = payload => {
        if (payload.event === "status") {
          addActivity("status", payload.data.message || "Working", "Agent workflow", "running")
        }
        if (payload.event === "thinking") {
          addActivity("model", "Bedrock is thinking", "Customer support model", "running")
        }
        if (payload.event === "token") {
          setMessages(previous => previous.map(item => item.id === assistantId
            ? { ...item, content: item.content + (payload.data.text || "") }
            : item))
        }
        if (payload.event === "tool_start") {
          const toolId = crypto.randomUUID()
          activeToolIds.push({ name: payload.data.name, id: toolId })
          setMessages(previous => previous.map(item => item.id === assistantId
            ? { ...item, steps: [...item.steps, { id: toolId, name: payload.data.name, input: payload.data.input, state: "running" }] }
            : item))
          addActivity("tool", payload.data.name, formatValue(payload.data.input), "running", toolId)
        }
        if (payload.event === "tool_end") {
          const index = activeToolIds.findLastIndex(item => item.name === payload.data.name)
          const toolId = index >= 0 ? activeToolIds.splice(index, 1)[0].id : null
          if (toolId) updateToolStep(toolId, { output: payload.data.output, state: "complete" })
          setActivity(previous => previous.map(item => item.id === toolId
            ? { ...item, detail: formatValue(payload.data.output), state: "complete" }
            : item))
        }
        if (payload.event === "approval_required") {
          setPendingApproval(payload.data)
          setActivity(previous => previous.map(item => item.state === "running" ? { ...item, state: "complete" } : item))
          addActivity("approval", "Human approval required", payload.data.message || "Ticket creation", "waiting")
        }
        if (payload.event === "done") {
          if (payload.data.answer) {
            setMessages(previous => previous.map(item => item.id === assistantId
              ? { ...item, content: payload.data.answer }
              : item))
          }
          setStreaming(false)
          setActivity(previous => previous.map(item => item.state === "running" ? { ...item, state: "complete" } : item))
          activeAssistantId.current = null
          addActivity("done", "Turn completed", "Response delivered", "complete")
        }
        if (payload.event === "error") {
          setError(payload.data.message || "The chat request failed.")
          setStreaming(false)
          setActivity(previous => previous.map(item => item.state === "running" ? { ...item, state: "failed" } : item))
          addActivity("error", "Request failed", payload.data.message || "Unknown error", "failed")
        }
      }
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const frames = buffer.split(/\r?\n\r?\n/)
        buffer = frames.pop() || ""
        for (const frame of frames) {
          const lines = frame.split(/\r?\n/)
          const event = lines.find(line => line.startsWith("event:"))?.slice(6).trim()
          const data = lines.find(line => line.startsWith("data:"))?.slice(5).trim()
          if (event && data) handleEvent({ event, data: JSON.parse(data) })
        }
      }
      if (buffer.trim()) {
        const event = buffer.split(/\r?\n/).find(line => line.startsWith("event:"))?.slice(6).trim()
        const data = buffer.split(/\r?\n/).find(line => line.startsWith("data:"))?.slice(5).trim()
        if (event && data) handleEvent({ event, data: JSON.parse(data) })
      }
    } catch (requestError) {
      if (requestError.name !== "AbortError") {
        setError(requestError.message || "Could not reach the chat service.")
        addActivity("error", "Connection error", requestError.message || "Could not reach the chat service", "failed")
      }
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
  }

  const sendMessage = async value => {
    const message = (value ?? draft).trim()
    if (!message || streaming) return
    setDraft("")
    await streamRequest({ message })
  }

  const startNewChat = () => {
    if (streaming) abortRef.current?.abort()
    setThreadId(crypto.randomUUID())
    setMessages([])
    activeAssistantId.current = null
    setActivity([])
    setPendingApproval(null)
    setError("")
    setStreaming(false)
    setDraft("")
  }

  const handleSubmit = event => {
    event.preventDefault()
    sendMessage()
  }

  const hasMessages = messages.length > 0

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <div className="brand-mark"><Icon name="spark" size={20} /></div>
          <div className="brand-name">Northstar <span>SUPPORT</span></div>
          <button className="icon-button sidebar-toggle" onClick={() => setShowActivity(value => !value)} aria-label="Toggle activity"><Icon name="panel" /></button>
        </div>
        <button className="new-chat" onClick={startNewChat}><Icon name="plus" size={17} /> New conversation <span>⌘ K</span></button>
        <div className="side-label">WORKSPACE</div>
        <button className="nav-item selected"><span className="nav-icon"><Icon name="spark" size={16} /></span> Support chat <span className="nav-live" /></button>
        <button className="nav-item"><span className="nav-icon"><Icon name="book" size={16} /></span> Knowledge base <span className="nav-count">3</span></button>
        <button className="nav-item"><span className="nav-icon"><Icon name="box" size={16} /></span> Support tools <Icon name="chevron" size={14} /></button>
        <div className="side-label recent-label">RECENT</div>
        <button className="recent-item active-recent"><span className="recent-dot" /> Payment not confirmed</button>
        <button className="recent-item"><span className="recent-dot" /> Refund policy question</button>
        <button className="recent-item"><span className="recent-dot" /> Order status lookup</button>
        <div className="sidebar-bottom">
          <div className="workspace-card">
            <div className="workspace-orb">N</div>
            <div className="workspace-copy"><strong>Support workspace</strong><span>Bedrock connected</span></div>
            <span className="connection-dot" />
          </div>
          <div className="profile-row"><div className="avatar">TN</div><div><strong>Thena</strong><span>Personal workspace</span></div><span className="profile-menu">···</span></div>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="breadcrumbs"><span>Customer support</span><Icon name="chevron" size={14} /><strong>{hasMessages ? "New conversation" : "Support assistant"}</strong></div>
          <div className="topbar-actions"><div className="status-pill"><span /> Ready</div><button className="icon-button" onClick={() => setShowActivity(value => !value)} aria-label="Toggle run activity"><Icon name="panel" /></button><button className="share-button">Share <span>↗</span></button></div>
        </header>

        <section className={`chat-stage ${hasMessages ? "has-messages" : "welcome-stage"}`} ref={feedRef}>
          {!hasMessages ? (
            <div className="welcome-content">
              <div className="welcome-badge"><Icon name="spark" size={15} /> CUSTOMER SUPPORT · BEDROCK</div>
              <h1>How can I help<br /><em>your customers?</em></h1>
              <p className="welcome-description">Ask about orders, payments, or support policies. I’ll check the right records and show my work as I go.</p>
              <div className="suggestion-grid">
                {suggestions.map(item => <button className="suggestion-card" key={item.title} onClick={() => sendMessage(item.prompt)}><span className="suggestion-icon">{item.icon}</span><span><strong>{item.title}</strong><small>{item.prompt}</small></span><Icon name="arrow" size={15} /></button>)}
              </div>
              <Composer draft={draft} setDraft={setDraft} onSubmit={handleSubmit} streaming={streaming} locked={streaming || Boolean(pendingApproval)} stop={() => abortRef.current?.abort()} inputRef={inputRef} />
              <div className="welcome-footnote"><span className="secure-icon">✳</span> Answers grounded in your support data and policies</div>
            </div>
          ) : (
            <div className="conversation-content">
              <div className="conversation-heading"><div className="eyebrow">SUPPORT SESSION</div><h2>Customer support assistant</h2><div className="session-meta"><span><i /> Bedrock · RAG</span><span>Session {threadId.slice(0, 8)}</span></div></div>
              {messages.map(message => <article key={message.id} className={`message message-${message.role}`}>
                {message.role === "user" ? <><div className="message-avatar user-avatar">TN</div><div className="message-body"><div className="message-author">You <span>just now</span></div><div className="user-bubble">{message.content}</div></div></> : <><div className="message-avatar assistant-avatar"><Icon name="spark" size={16} /></div><div className="message-body"><div className="message-author">Support assistant <span className="model-tag">BEDROCK</span></div>{message.steps?.map(step => <ToolCard key={step.id} step={step} />)}{message.content ? <div className="assistant-copy">{message.content}</div> : streaming ? <div className="thinking-line"><span className="pulse-dot" /> Working through the request</div> : null}</div></>}
              </article>)}
              {pendingApproval && <div className="approval-card"><div className="approval-icon">!</div><div className="approval-content"><strong>Approval needed</strong><p>{pendingApproval.message || "Approve creating this support ticket?"}</p><div className="approval-details">{pendingApproval.issue && <span>{pendingApproval.issue}</span>}{pendingApproval.order_id && <span>Order #{pendingApproval.order_id}</span>}</div><div className="approval-actions"><button className="approve-button" disabled={streaming} onClick={() => streamRequest({ approved: true })}><Icon name="check" size={15} /> Approve ticket</button><button className="reject-button" disabled={streaming} onClick={() => streamRequest({ approved: false })}>Decline</button></div></div></div>}
              {error && <div className="inline-error">{error}</div>}
              <Composer draft={draft} setDraft={setDraft} onSubmit={handleSubmit} streaming={streaming} locked={streaming || Boolean(pendingApproval)} stop={() => abortRef.current?.abort()} inputRef={inputRef} compact />
              <div className="conversation-footnote">Support assistant can make mistakes. Verify important account actions.</div>
            </div>
          )}
        </section>
      </main>

      {showActivity && <aside className="activity-panel">
        <div className="activity-header"><div><div className="activity-kicker">LIVE SESSION</div><h3>Run activity</h3></div><button className="icon-button" onClick={() => setShowActivity(false)} aria-label="Close activity"><Icon name="panel" /></button></div>
        <div className="run-summary"><div className="run-summary-top"><span className="run-pulse" />{streaming ? "IN PROGRESS" : pendingApproval ? "NEEDS APPROVAL" : hasMessages ? "COMPLETED" : "READY"}<span className="run-menu">···</span></div><div className="run-title">{hasMessages ? "Support conversation" : "Waiting for a message"}</div><div className="run-meta"><span><Icon name="clock" size={13} /> {activity.length ? "Live trace" : "No activity yet"}</span><span className="run-id">{threadId.slice(0, 8)}</span></div></div>
        <div className="trace-heading"><span>TRACE</span><span>{activity.length} EVENTS</span></div>
        {activity.length === 0 ? <div className="trace-empty"><div className="trace-empty-icon"><Icon name="terminal" size={18} /></div><strong>Your agent trace will appear here</strong><p>Model thinking, retrieval, and tool calls stream into this panel.</p></div> : <div className="trace-list">{activity.map((item, index) => <div className={`trace-item ${item.state}`} key={item.id}><div className="trace-rail"><div className={`trace-node node-${item.kind}`}>{item.state === "complete" && item.kind !== "done" ? <Icon name="check" size={11} /> : item.kind === "tool" ? <Icon name="terminal" size={12} /> : item.kind === "model" ? <Icon name="spark" size={12} /> : item.kind === "approval" ? "!" : index + 1}</div>{index < activity.length - 1 && <div className="trace-line" />}</div><div className="trace-event"><div className="trace-event-title">{item.title}<span className={`event-state ${item.state}`}>{item.state === "running" ? "RUNNING" : item.state === "waiting" ? "WAITING" : item.state === "failed" ? "FAILED" : "DONE"}</span></div><div className="trace-event-sub">{item.detail}</div><time>{item.time.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</time></div></div>)}</div>}
        <div className="trace-footer"><span className="green-check"><Icon name="check" size={12} /></span><span>Tool calls require verified data</span></div>
      </aside>}
    </div>
  )
}

function ToolCard({ step }) {
  const [expanded, setExpanded] = useState(false)
  return <div className={`tool-card ${step.state}`}><button className="tool-card-head" onClick={() => setExpanded(value => !value)}><span className="tool-terminal"><Icon name="terminal" size={14} /></span><span className="tool-name">{step.name}</span><span className={`tool-state ${step.state}`}>{step.state === "running" ? "Running" : "Complete"}</span><Icon name="chevron" size={14} /></button>{expanded && <div className="tool-card-content"><div className="tool-section-label">INPUT</div><pre>{formatValue(step.input)}</pre>{step.output !== undefined && <><div className="tool-section-label output-label">OUTPUT</div><pre>{formatValue(step.output)}</pre></>}</div>}</div>
}

function Composer({ draft, setDraft, onSubmit, streaming, locked, stop, inputRef, compact = false }) {
  return <form className={`composer ${compact ? "composer-compact" : ""}`} onSubmit={onSubmit}><textarea ref={inputRef} value={draft} onChange={event => setDraft(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); onSubmit(event) } }} placeholder="Message your support assistant…" rows={compact ? 1 : 2} disabled={locked} /><div className="composer-toolbar"><div className="composer-context"><span className="context-indicator" /><span>Support agent</span><span className="context-divider">·</span><span>RAG enabled</span><button type="button" className="composer-tool" aria-label="Voice input"><Icon name="mic" size={15} /></button></div><div className="composer-actions"><span className="key-hint">↵ to send</span>{streaming ? <button type="button" className="send-button stop-button" onClick={stop}><Icon name="stop" size={15} /></button> : <button type="submit" className="send-button" disabled={!draft.trim() || locked} aria-label="Send message"><Icon name="arrow" size={17} /></button>}</div></div></form>
}

export default App
