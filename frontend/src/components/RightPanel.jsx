/**
 * RightPanel — the agent's workspace for reviewing and approving AI replies.
 *
 * Flow:
 *  1. Shows the latest customer message at the top.
 *  2. "Generate Reply" button calls POST /generate-reply → populates the textarea.
 *  3. Agent can freely edit the textarea.
 *  4. "Regenerate" calls the same endpoint again (replaces the current draft).
 *  5. "Approve" calls POST /reply-logs/{id} with the current textarea content,
 *     then adds the approved message to the conversation history as sender="ai".
 *
 * GUARDRAIL UX NOTE:
 *  The "Retrieved Context" section shows which KB entries were used to ground the AI response.
 *  This gives the agent full transparency into what the model was (and wasn't) told,
 *  allowing them to catch any policy misapplication before approving.
 */

import React, { useState } from 'react'
import { generateReply, approveReplyLog } from '../api.js'
import { renderFormattedContent } from './MessageBubble.jsx'

function CategoryBadge({ category }) {
  const colours = {
    refund: 'bg-red-50 text-red-600 border-red-200',
    return: 'bg-orange-50 text-orange-600 border-orange-200',
    shipping: 'bg-blue-50 text-blue-600 border-blue-200',
    cancellation: 'bg-gray-50 text-gray-600 border-gray-300',
  }
  const cls = colours[category] || 'bg-gray-50 text-gray-600 border-gray-200'
  return (
    <span className={`text-xs font-semibold px-2 py-0.5 rounded border capitalize ${cls}`}>
      {category}
    </span>
  )
}

export default function RightPanel({ conversation, onApproved }) {
  const [isGenerating, setIsGenerating] = useState(false)
  const [isApproving, setIsApproving] = useState(false)
  // draft: the live text in the textarea — updated on every keystroke by the agent.
  const [draft, setDraft] = useState('')
  // aiResponse: the original text returned by the LLM for this generation.
  // Kept separate from `draft` so we can detect whether the agent actually edited anything.
  const [aiResponse, setAiResponse] = useState('')
  const [replyLogId, setReplyLogId] = useState(null)
  const [retrievedContext, setRetrievedContext] = useState([])
  const [approved, setApproved] = useState(false)
  const [error, setError] = useState(null)
  const [contextOpen, setContextOpen] = useState(false)

  if (!conversation) return null

  // Find the latest customer message to display at the top
  const customerMessages = (conversation.messages || []).filter((m) => m.sender === 'customer')
  const latestMessage = customerMessages[customerMessages.length - 1]

  // True only when the agent has typed changes that differ from the original AI output.
  const agentHasEdited = aiResponse !== '' && draft !== aiResponse
  const hasDraft = replyLogId !== null
  const isDraftBlank = !draft.trim()

  async function handleGenerate() {
    setIsGenerating(true)
    setError(null)
    setApproved(false)
    try {
      const result = await generateReply(conversation.id)
      // On Generate OR Regenerate: reset BOTH draft and the stored original AI text.
      // Any edits the agent typed before clicking Regenerate are intentionally discarded
      // here — the agent chose to get a fresh response.
      setDraft(result.ai_generated_response)
      setAiResponse(result.ai_generated_response)
      setReplyLogId(result.reply_log_id)
      setRetrievedContext(result.retrieved_context || [])
      setContextOpen(true)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to generate reply. Check backend logs.')
    } finally {
      setIsGenerating(false)
    }
  }

  async function handleApprove() {
    if (!replyLogId || isDraftBlank) return
    setIsApproving(true)
    setError(null)
    try {
      // Only populate agentEditedResponse if the agent actually changed the text.
      // This keeps the reply_logs audit trail meaningful:
      //   - agentEditedResponse = null  → agent approved the AI draft unchanged
      //   - agentEditedResponse = text  → agent made edits before approving
      const editedText = agentHasEdited ? draft : null
      await approveReplyLog(replyLogId, {
        agentEditedResponse: editedText,
        finalResponse: draft,
      })
      setApproved(true)
      // Notify parent to add the sent message to the conversation history
      onApproved && onApproved(draft)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to approve reply.')
    } finally {
      setIsApproving(false)
    }
  }

  function handleClearDraft() {
    setDraft('')
    setAiResponse('')
    setReplyLogId(null)
    setRetrievedContext([])
    setContextOpen(false)
    setApproved(false)
    setError(null)
  }

  return (
    <div className="flex flex-col lg:h-full lg:min-h-0">
      {/* ── Header ── */}
      <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-gray-100 bg-white">
        <h2 className="text-base font-bold text-gray-900">Reply Draft</h2>
        <p className="text-xs text-gray-500 mt-0.5">Review, edit, and approve AI-generated replies</p>
      </div>

      <div className="flex-1 lg:overflow-y-auto px-4 sm:px-6 py-4 sm:py-5 pb-6 space-y-4 sm:space-y-5 min-w-0">
        {/* ── Latest Customer Message ── */}
        {latestMessage && (
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-2">
              Customer Message
            </p>
            <div className="bg-blue-50 border border-blue-100 rounded-xl px-3.5 sm:px-4 py-3 text-sm text-blue-900 leading-relaxed break-words">
              {latestMessage.content}
            </div>
          </div>
        )}

        {/* ── Generate / Regenerate + Clear Draft Buttons ── */}
        {!approved && (
          <div className="flex flex-col sm:flex-row gap-2.5 sm:gap-3">
            <button
              type="button"
              onClick={handleGenerate}
              disabled={isGenerating}
              className="w-full sm:flex-1 min-h-[44px] bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold py-2.5 px-4 rounded-xl transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-300"
            >
              {isGenerating
                ? '⏳ Generating…'
                : hasDraft
                ? '🔄 Regenerate'
                : '✨ Generate Reply'}
            </button>
            {hasDraft && (
              <button
                type="button"
                onClick={handleClearDraft}
                disabled={isGenerating || isApproving}
                className="w-full sm:w-auto min-h-[44px] px-4 py-2.5 text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 disabled:opacity-50 border border-gray-200 rounded-xl transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-300"
              >
                Clear draft
              </button>
            )}
          </div>
        )}

        {/* ── Error ── */}
        {error && (
          <div className="bg-red-50 border border-red-200 rounded-xl px-3.5 sm:px-4 py-3 text-sm text-red-700 break-words">
            {error}
          </div>
        )}

        {/* ── AI Draft (editable textarea) ── */}
        {hasDraft && !approved && (
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-2 flex flex-wrap items-center gap-2">
              <span>AI Draft — Edit before approving</span>
              {agentHasEdited && (
                <span className="bg-amber-100 text-amber-800 border border-amber-200 px-1.5 py-0.5 rounded text-xs font-semibold normal-case tracking-normal">
                  ✏️ Edited
                </span>
              )}
            </p>
            <textarea
              aria-label="AI draft reply"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={8}
              className="w-full min-h-[180px] border border-gray-200 rounded-xl px-3.5 sm:px-4 py-3 text-base sm:text-sm text-gray-800 leading-relaxed resize-y focus:outline-none focus:ring-2 focus:ring-indigo-300"
            />
          </div>
        )}

        {/* ── Approved / Sent state ── */}
        {approved && (
          <div className="bg-green-50 border border-green-200 rounded-xl px-3.5 sm:px-4 py-3">
            <p className="text-xs font-semibold text-green-700 uppercase tracking-wider mb-1">
              ✅ Sent to Customer
            </p>
            <p className="text-sm text-green-900 leading-relaxed break-words">
              {renderFormattedContent(draft)}
            </p>
          </div>
        )}

        {/* ── Retrieved Context (collapsible) ── */}
        {retrievedContext.length > 0 && (
          <div className="border border-gray-200 rounded-xl overflow-hidden min-w-0">
            <button
              type="button"
              onClick={() => setContextOpen((o) => !o)}
              aria-expanded={contextOpen}
              className="w-full min-h-[44px] flex items-center justify-between gap-2 px-3.5 sm:px-4 py-3 bg-gray-50 text-xs font-semibold text-gray-600 uppercase tracking-wider hover:bg-gray-100 transition-colors focus:outline-none focus:ring-2 focus:ring-inset focus:ring-indigo-300 text-left"
            >
              <span className="break-words">📚 Context used by AI ({retrievedContext.length} entries)</span>
              <span className="shrink-0" aria-hidden="true">{contextOpen ? '▲' : '▼'}</span>
            </button>
            {contextOpen && (
              <div className="divide-y divide-gray-100">
                {retrievedContext.map((entry) => (
                  <div key={entry.id} className="px-3.5 sm:px-4 py-3 min-w-0">
                    <CategoryBadge category={entry.category} />
                    <p className="text-xs text-gray-600 mt-1.5 leading-relaxed break-words">{entry.content}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── Approve Button (sticky footer) ── */}
      {hasDraft && !approved && (
        <div className="sticky bottom-0 lg:static px-4 sm:px-6 pt-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:py-4 border-t border-gray-100 bg-white shrink-0">
          <button
            type="button"
            onClick={handleApprove}
            disabled={isApproving || isDraftBlank}
            className="w-full min-h-[44px] bg-green-600 hover:bg-green-700 disabled:opacity-60 text-white text-sm font-semibold py-2.5 px-4 rounded-xl transition-colors focus:outline-none focus:ring-2 focus:ring-green-400"
          >
            {isApproving ? '⏳ Approving…' : '✅ Approve & Send'}
          </button>
          <p className={`text-xs text-center mt-2 ${isDraftBlank ? 'text-amber-700 font-medium' : 'text-gray-500'}`}>
            {isDraftBlank
              ? "Reply can't be empty"
              : 'Review the draft above before approving. You can edit it freely.'}
          </p>
        </div>
      )}
    </div>
  )
}
