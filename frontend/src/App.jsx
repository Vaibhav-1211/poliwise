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
import { fetchConversation } from './api.js'

const CONVERSATION_ID = 1

export default function App() {
  const [conversation, setConversation] = useState(null)
  const [loadError, setLoadError] = useState(null)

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

  if (loadError) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="bg-red-50 border border-red-200 rounded-2xl px-8 py-6 max-w-sm text-center">
          <p className="text-red-700 font-semibold mb-1">Connection Error</p>
          <p className="text-red-500 text-sm">{loadError}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col">
      {/* ── Top Bar ── */}
      <header className="bg-white border-b border-gray-200 px-6 py-3 flex items-center gap-3">
        <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center text-white font-bold text-sm">
          PW
        </div>
        <div>
          <h1 className="text-sm font-bold text-gray-900 leading-none">Poliwise</h1>
          <p className="text-xs text-gray-400">Policy-grounded replies for support teams</p>
        </div>
        {conversation && (
          <div className="ml-auto text-xs text-gray-400">
            Conversation #{conversation.id} · {conversation.brand?.name}
          </div>
        )}
      </header>

      {/* ── Main Split Layout ── */}
      <main className="flex-1 flex overflow-hidden">
        {/* Left Panel */}
        <aside className="w-[42%] min-w-[300px] bg-white border-r border-gray-200 flex flex-col overflow-hidden">
          <LeftPanel conversation={conversation} />
        </aside>

        {/* Right Panel */}
        <section className="flex-1 bg-white flex flex-col overflow-hidden">
          <RightPanel conversation={conversation} onApproved={handleApproved} />
        </section>
      </main>
    </div>
  )
}
