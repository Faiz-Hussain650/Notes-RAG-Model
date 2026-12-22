import { type FormEvent, useEffect, useState, useRef } from 'react'
import { v4 as uuidv4 } from 'uuid'
import { AlertCircle, X, ChevronDown, ChevronUp, FileText, ArrowRight, FaceSlightlySmilingIcon, HelpCircle } from 'lucide-react'
import { Header } from './components/Header'
import { DocumentUpload } from './components/DocumentUpload'
import { ChatMessageItem } from './components/ChatMessageItem'
import { ChatInput } from './components/ChatInput'
import { LoadingIndicator } from './components/LoadingIndicator'
import type { ChatMessage, ProcessingStage } from './types/chat'
import { express_api } from './axios'
import { getErrorMessage } from './utils/error'

const SUGGESTION_PROMPTS = [
  'Summarize the core syllabus units',
  'What are the key exam-oriented topics?',
  'List high-yield definitions and formulas',
]

const POLL_INTERVAL = 2000
const MAX_POLLS = 300 // 10 minutes, the first PDF is slow because Docling downloads its models

function App() {
  const [question, setQuestion] = useState('')
  const [notesFiles, setNotesFiles] = useState<File[]>([])
  const [syllabusFiles, setSyllabusFiles] = useState<File[]>([])
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loading, setLoading] = useState(false)
  const [stage, setStage] = useState<ProcessingStage>('idle')
  const [chat, setChat] = useState(false)
  const [error, setError] = useState('')
  const [uid, setUid] = useState(() => uuidv4())
  const [isDocsCollapsed, setIsDocsCollapsed] = useState(false)
  const [advanceTextDetection, setAdvanceTextDetection] = useState(false)

  const messagesEndRef = useRef<HTMLDivElement>(null)

  const isFormValid =
    question.trim().length > 0 &&
    notesFiles.length > 0 &&
    notesFiles.length <= 3 &&
    syllabusFiles.length === 1

  useEffect(() => {
    if (messages.length > 0 || loading) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages, loading, stage])

  const handleResetSession = () => {
    if (loading) return
    setUid(uuidv4())
    setNotesFiles([])
    setSyllabusFiles([])
    setMessages([])
    setQuestion('')
    setChat(false)
    setError('')
    setStage('idle')
    setIsDocsCollapsed(false)
    setAdvanceTextDetection(false)
  }

  const addMessage = (question: string, answer: string, isError = false) => {
    const message: ChatMessage = {
      id: uuidv4(),
      question,
      answer,
      createdAt: new Date().toISOString(),
      isError,
    }
    setMessages((prev) => [...prev, message])
  }

  const showError = (err: unknown) => {
    const reason = getErrorMessage(err, 'Something went wrong. Please try again.')
    setError(reason)
    return reason
  }

  const askQuestion = async (question: string) => {
    setStage('answering')
    const { data } = await express_api.post('/api/chat', { session_id: uid, question })

    if (data.error || !data.answer) {
      throw new Error(data.error || 'The AI service did not return an answer.')
    }
    addMessage(question, data.answer)
  }

  const uploadDocuments = async (question: string) => {
    setStage('uploading')
    const formData = new FormData()
    formData.append('session_id', uid)
    formData.append('question', question)
    formData.append('enable_advance_text_detection', String(advanceTextDetection))
    notesFiles.forEach((file) => formData.append('notes_pdfs', file))
    syllabusFiles.forEach((file) => formData.append('syllabus_pdf', file))

    await express_api.post('/express/upload', formData)
  }

  // The worker handles the PDFs in the background, so keep asking until it is done
  const waitForProcessing = async () => {
    setStage('processing')

    for (let attempt = 0; attempt < MAX_POLLS; attempt++) {
      await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL))

      // one failed poll is not a reason to give up
      const result = await express_api.get(`/express/result/${uid}`).catch(() => null)

      if (result?.data.status === 'success') return
      if (result?.data.status === 'failed') throw new Error(result.data.error)
    }

    throw new Error('Processing is taking too long. Check that the worker is running.')
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const currentQ = question.trim()
    if (!isFormValid || loading) return

    setLoading(true)
    setError('')

    let indexed = false
    try {
      await uploadDocuments(currentQ)
      await waitForProcessing()

      // from here on it's a normal chat, even if this first answer fails
      indexed = true
      setChat(true)
      setIsDocsCollapsed(true)
      setQuestion('')
      await askQuestion(currentQ)
    } catch (err) {
      const reason = showError(err)
      if (indexed) {
        addMessage(currentQ, reason, true)
      } else {
        // new session, so a retry doesn't index the same PDFs twice
        setUid(uuidv4())
      }
    } finally {
      setLoading(false)
      setStage('idle')
    }
  }

  const handleSubmitChat = async (event: FormEvent) => {
    event.preventDefault()
    const currentQ = question.trim()
    if (!currentQ || loading) return

    setLoading(true)
    setError('')
    setQuestion('')

    try {
      await askQuestion(currentQ)
    } catch (err) {
      addMessage(currentQ, showError(err), true)
    } finally {
      setLoading(false)
      setStage('idle')
    }
  }

  return (
    <div className="page-shell">
      <Header
        onReset={handleResetSession}
        notesCount={notesFiles.length}
        hasSyllabus={syllabusFiles.length === 1}
        isChatActive={chat}
      />

      <main className="main-content">
        {error && (
          <div className="status-toast error-toast" role="alert">
            <AlertCircle size={18} className="toast-icon" />
            <span className="toast-text">{error}</span>
            <button
              type="button"
              onClick={() => setError('')}
              className="toast-close-btn"
              aria-label="Dismiss error"
            >
              <X size={15} />
            </button>
          </div>
        )}

        {/* Landing view, before the first question */}
        {!chat && (
          <div className="hero-panel">
            <div className="hero-badge">
              <FaceSlightlySmilingIcon size={16} />
              <span>Next-Gen RAG Engine</span>
            </div>
            <h1 className="hero-title">
              Chat with your <span className="gradient-text">Notes &amp; Syllabus</span>
            </h1>
            <p className="hero-description">
              Upload your lecture notes, textbook chapters, or academic papers alongside your course
              syllabus. NotesAssist indexes your documents and generates precise, grounded answers in
              seconds.
            </p>
          </div>
        )}

        {chat && (
          <div className="active-docs-bar">
            <div className="docs-bar-info">
              <div className="docs-status-indicator">
                <span className="pulse-dot" />
                <span className="docs-bar-heading">Active Knowledge Base</span>
              </div>
              <div className="docs-bar-tags">
                <span className="doc-tag">
                  <FileText size={13} />
                  {notesFiles.length} Notes PDF{notesFiles.length > 1 ? 's' : ''}
                </span>
                <span className="doc-tag">
                  <FileText size={13} />
                  1 Syllabus PDF
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => setIsDocsCollapsed((prev) => !prev)}
              className="docs-toggle-btn"
              aria-expanded={!isDocsCollapsed}
              title={isDocsCollapsed ? 'Show document files' : 'Hide document files'}
            >
              <span>{isDocsCollapsed ? 'Show Documents' : 'Collapse'}</span>
              {isDocsCollapsed ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
            </button>
          </div>
        )}

        {/* Stays mounted before the chat starts, collapsible afterwards */}
        {(!chat || !isDocsCollapsed) && (
          <div className={chat ? 'documents-drawer' : ''}>
            <DocumentUpload
              notesFiles={notesFiles}
              syllabusFiles={syllabusFiles}
              onNotesChange={setNotesFiles}
              onSyllabusChange={setSyllabusFiles}
              disabled={loading || chat}
              onError={setError}
            />
          </div>
        )}

        {!chat && (
          <section className="initial-query-section">
            <form className="query-card" onSubmit={handleSubmit}>
              <div className="query-header">
                <div className="query-header-titles">
                  <label htmlFor="initial-question" className="query-label">
                    Ask your first question
                  </label>
                  <span className="query-sub">Grounds the index and generates your first answer</span>
                </div>

                <div className={`advance-toggle-container ${advanceTextDetection ? 'active' : ''}`}>
                  <label htmlFor="advance-text-switch" className="advance-toggle-label">
                    Advance text detection
                  </label>
                  <div className="tooltip-trigger-wrapper">
                    <button
                      type="button"
                      className="info-tooltip-btn"
                      aria-label="Information about advance text detection"
                    >
                      <HelpCircle size={15} />
                    </button>
                    <div className="tooltip-bubble" role="tooltip">
                      Enables OCR, Layout Analysis, and Chart Extraction.
                      Processing might take longer. <br />
                      Disable for faster results.
                    </div>
                  </div>
                  <label className="toggle-switch" htmlFor="advance-text-switch" title="Toggle advance text detection">
                    <input
                      id="advance-text-switch"
                      type="checkbox"
                      checked={advanceTextDetection}
                      onChange={(e) => setAdvanceTextDetection(e.target.checked)}
                      disabled={loading}
                    />
                    <span className="toggle-slider" />
                  </label>
                </div>
              </div>

              <div className="query-input-box">
                <textarea
                  id="initial-question"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="e.g., Explain the principal theorems in Unit 2 with examples from the syllabus..."
                  rows={2}
                  disabled={loading}
                  className="initial-textarea"
                />

                <div className="query-footer">
                  <div className="requirements-summary">
                    <span className={`req-item ${notesFiles.length > 0 ? 'req-met' : ''}`}>
                      &bull; Notes PDF ({notesFiles.length}/3)
                    </span>
                    <span className={`req-item ${syllabusFiles.length === 1 ? 'req-met' : ''}`}>
                      &bull; Syllabus PDF ({syllabusFiles.length}/1)
                    </span>
                  </div>

                  <button
                    type="submit"
                    className="generate-button"
                    disabled={loading || !isFormValid}
                  >
                    <span>{loading ? 'Processing…' : 'Generate Answer'}</span>
                    <ArrowRight size={17} />
                  </button>
                </div>
              </div>
            </form>
          </section>
        )}

        {messages.length > 0 && (
          <section className="chat-thread" aria-label="Conversation thread">
            {messages.map((message) => (
              <ChatMessageItem key={message.id} message={message} />
            ))}
          </section>
        )}

        {loading && <LoadingIndicator stage={stage} />}

        <div ref={messagesEndRef} className="scroll-anchor" />
      </main>

      {chat && (
        <footer className="sticky-footer">
          <div className="sticky-footer-inner">
            <ChatInput
              value={question}
              onChange={setQuestion}
              onSubmit={handleSubmitChat}
              loading={loading}
              isSticky
              placeholder="Ask a follow-up question about your notes or syllabus..."
              suggestionPrompts={messages.length === 1 ? SUGGESTION_PROMPTS : undefined}
              onSelectSuggestion={setQuestion}
            />
          </div>
        </footer>
      )}
    </div>
  )
}

export default App
