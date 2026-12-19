/**
 * App — top-level layout for Poliwise.
 *
 * Layout: two-column split
 *   Left (40%)  — LeftPanel: customer info, order, conversation history
 *   Right (60%) — RightPanel: latest message, AI reply workflow
 *
 * On mount, fetches conversation ID 1 (the seeded demo conversation).
 * When the agent approves a reply, re-fetches GET /conversations/{id} so the
 * left panel displays the persisted "ai" message stored by the backend.
 */

import React, { useEffect, useState } from 'react'
import LeftPanel from './components/LeftPanel.jsx'
import RightPanel from './components/RightPanel.jsx'
import { fetchConversation, resetConversation } from './api.js'

const CONVERSATION_ID = 1

export default function App() {
  const [conversation, setConversation] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [panelResetKey, setPanelResetKey] = useState(0)
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false)
  const [isResetting, setIsResetting] = useState(false)
  const [resetDisabled, setResetDisabled] = useState(false)
  const [resetError, setResetError] = useState(null)

  useEffect(() => {
    fetchConversation(CONVERSATION_ID)
      .then(setConversation)
      .catch((err) => {
        console.error(err)
        setLoadError('Could not load conversation. Is the backend running?')
      })
  }, [])

  /**
   * Called by RightPanel after the agent approves a reply.
   * Re-fetches the conversation from the backend so the left panel displays
   * the persisted message without duplicating local state.
   */
  async function handleApproved() {
    try {
      const updated = await fetchConversation(CONVERSATION_ID)
      setConversation(updated)
    } catch (err) {
      console.error(err)
    }
  }

  async function handleResetConfirm() {
    setIsResetting(true)
    setResetError(null)
    try {
      await resetConversation(CONVERSATION_ID)
      const updated = await fetchConversation(CONVERSATION_ID)
      setConversation(updated)
      setPanelResetKey((k) => k + 1)
      setResetConfirmOpen(false)
    } catch (err) {
      const status = err?.response?.status
      const detail = err?.response?.data?.detail
      if (status === 403) {
        setResetDisabled(true)
        setResetConfirmOpen(false)
        setResetError(detail || 'Demo reset is disabled on this server.')
      } else {
        setResetConfirmOpen(false)
        setResetError(detail || 'Could not reset conversation. Please try again.')
      }
    } finally {
      setIsResetting(false)
    }
  }

  if (loadError) {
    return (
      <div className="min-h-screen min-h-[100dvh] flex items-center justify-center bg-gray-50 p-4">
        <div className="bg-red-50 border border-red-200 rounded-2xl px-6 sm:px-8 py-6 max-w-sm w-full text-center">
          <p className="text-red-700 font-semibold mb-1">Connection Error</p>
          <p className="text-red-500 text-sm break-words">{loadError}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen min-h-[100dvh] lg:h-[100dvh] lg:overflow-hidden bg-slate-100 flex flex-col">
      {/* ── Top Bar ── */}
      <header className="bg-white border-b border-gray-200 px-3 sm:px-6 py-2.5 sm:py-3 flex flex-wrap items-center justify-between gap-2 sm:gap-3 shrink-0">
        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
          <div className="w-8 h-8 shrink-0 rounded-lg bg-indigo-600 flex items-center justify-center text-white font-bold text-sm">
            PW
          </div>
          <div className="min-w-0">
            <h1 className="text-sm font-bold text-gray-900 leading-tight truncate">Poliwise</h1>
            <p className="hidden sm:block text-xs text-gray-500 truncate">
              Policy-grounded replies for support teams
            </p>
          </div>
        </div>
        {conversation && (
          <div className="flex flex-wrap items-center gap-2 min-w-0 ml-auto">
            <span className="text-xs text-gray-500 truncate max-w-[165px] sm:max-w-none">
              Conversation #{conversation.id}
              <span className="hidden md:inline"> · {conversation.brand?.name}</span>
            </span>
            <button
              type="button"
              onClick={() => {
                setResetError(null)
                setResetConfirmOpen(true)
              }}
              disabled={isResetting || resetDisabled}
              title={resetDisabled ? 'Demo reset is disabled on this server' : 'Clear all replies in this demo conversation'}
              className="shrink-0 min-h-[36px] sm:min-h-[34px] px-2.5 sm:px-3 py-1.5 text-xs font-medium text-gray-700 bg-white hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed border border-gray-200 rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-300"
            >
              {isResetting ? 'Clearing…' : 'Start fresh'}
            </button>
          </div>
        )}
      </header>

      {/* ── Reset Error Banner ── */}
      {resetError && (
        <div
          role="alert"
          className="bg-red-50 border-b border-red-200 px-3 sm:px-6 py-2 flex items-center justify-between gap-3 text-xs sm:text-sm text-red-700 shrink-0"
        >
          <span className="break-words">{resetError}</span>
          <button
            type="button"
            onClick={() => setResetError(null)}
            aria-label="Dismiss reset error"
            className="shrink-0 rounded-md px-2 py-1 text-red-600 hover:bg-red-100 focus:outline-none focus:ring-2 focus:ring-red-300"
          >
            ✕
          </button>
        </div>
      )}

      {/* ── Start Fresh Confirmation Modal ── */}
      {resetConfirmOpen && (
        <div
          className="fixed inset-0 z-50 bg-gray-900/40 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="reset-dialog-title"
        >
          <div className="bg-white border border-gray-200 rounded-2xl shadow-lg max-w-sm w-full p-5 space-y-4">
            <div>
              <h2 id="reset-dialog-title" className="text-sm font-bold text-gray-900">
                Start fresh?
              </h2>
              <p className="text-sm text-gray-600 mt-1 leading-relaxed">
                This clears all replies in this demo conversation. Continue?
              </p>
            </div>
            <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
              <button
                type="button"
                onClick={() => setResetConfirmOpen(false)}
                disabled={isResetting}
                className="w-full sm:w-auto min-h-[44px] sm:min-h-[38px] px-4 py-2 text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 disabled:opacity-50 border border-gray-200 rounded-xl transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-300"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleResetConfirm}
                disabled={isResetting}
                className="w-full sm:w-auto min-h-[44px] sm:min-h-[38px] px-4 py-2 text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 rounded-xl transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-300"
              >
                {isResetting ? 'Clearing…' : 'Clear'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Main Split Layout ── */}
      <main className="flex-1 flex flex-col lg:flex-row lg:overflow-hidden min-h-0">
        {/* Left Panel */}
        <aside className="w-full lg:w-[40%] lg:min-w-[320px] lg:max-w-[520px] bg-white border-b lg:border-b-0 lg:border-r border-gray-200 flex flex-col lg:overflow-hidden lg:min-h-0">
          <LeftPanel conversation={conversation} />
        </aside>

        {/* Right Panel */}
        <section className="w-full lg:flex-1 bg-white flex flex-col lg:overflow-hidden lg:min-h-0">
          <RightPanel
            key={panelResetKey}
            conversation={conversation}
            onApproved={handleApproved}
          />
        </section>
      </main>
    </div>
  )
}
