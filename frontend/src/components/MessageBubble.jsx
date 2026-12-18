/**
 * MessageBubble — renders a single chat message with sender-specific styling.
 *
 * sender variants:
 *   "customer" — right-aligned blue bubble
 *   "agent"    — left-aligned slate bubble (human agent reply)
 *   "ai"       — left-aligned purple bubble (AI-assisted reply that was sent)
 */

import React from 'react'

const SENDER_STYLES = {
  customer: {
    wrapper: 'justify-end',
    bubble: 'bg-blue-500 text-white',
    label: 'text-right text-blue-600',
  },
  agent: {
    wrapper: 'justify-start',
    bubble: 'bg-slate-100 text-slate-800',
    label: 'text-left text-slate-500',
  },
  ai: {
    wrapper: 'justify-start',
    bubble: 'bg-purple-50 text-purple-900 border border-purple-200',
    label: 'text-left text-purple-500',
  },
}

const SENDER_LABELS = {
  customer: 'Customer',
  agent: 'Agent',
  ai: 'AI (Sent)',
}

export default function MessageBubble({ message }) {
  const styles = SENDER_STYLES[message.sender] || SENDER_STYLES.agent
  const label = SENDER_LABELS[message.sender] || message.sender

  const time = message.created_at
    ? new Date(message.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : ''

  return (
    <div className={`flex ${styles.wrapper} mb-3`}>
      <div className="max-w-[80%]">
        <p className={`text-xs mb-1 font-medium ${styles.label}`}>
          {label} {time && <span className="font-normal text-gray-400 ml-1">{time}</span>}
        </p>
        <div className={`px-4 py-2.5 rounded-2xl text-sm leading-relaxed ${styles.bubble}`}>
          {message.content}
        </div>
      </div>
    </div>
  )
}
