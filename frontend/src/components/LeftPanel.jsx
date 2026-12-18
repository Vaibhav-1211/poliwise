/**
 * LeftPanel — displays customer context and conversation history.
 *
 * Sections:
 *  1. Brand badge + customer name
 *  2. Order info card (product, dates, status badge)
 *  3. Conversation message history (scrollable)
 */

import React from 'react'
import MessageBubble from './MessageBubble.jsx'

function StatusBadge({ status }) {
  const colours = {
    delivered: 'bg-green-100 text-green-700',
    shipped: 'bg-blue-100 text-blue-700',
    processing: 'bg-yellow-100 text-yellow-700',
    cancelled: 'bg-red-100 text-red-700',
  }
  const cls = colours[status?.toLowerCase()] || 'bg-gray-100 text-gray-600'
  return (
    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full capitalize ${cls}`}>
      {status}
    </span>
  )
}

function formatDate(dateStr) {
  if (!dateStr) return '—'
  return new Date(dateStr).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

export default function LeftPanel({ conversation }) {
  if (!conversation) {
    return (
      <div className="flex items-center justify-center h-full text-gray-400 text-sm">
        Loading conversation…
      </div>
    )
  }

  const { customer, brand, order, messages } = conversation

  return (
    <div className="flex flex-col h-full">
      {/* ── Header ── */}
      <div className="px-5 py-4 border-b border-gray-100 bg-white">
        <p className="text-xs font-semibold uppercase tracking-wider text-indigo-500 mb-0.5">
          {brand?.name}
        </p>
        <h2 className="text-lg font-bold text-gray-900">{customer?.name}</h2>
      </div>

      {/* ── Order Info ── */}
      {order && (
        <div className="mx-4 my-3 rounded-xl border border-gray-200 bg-gray-50 p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">
            Order Details
          </p>
          <p className="text-sm font-semibold text-gray-800">{order.product_name}</p>
          <div className="mt-2 space-y-1 text-xs text-gray-500">
            <div className="flex justify-between">
              <span>Order date</span>
              <span className="text-gray-700 font-medium">{formatDate(order.order_date)}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivered</span>
              <span className="text-gray-700 font-medium">{formatDate(order.delivery_date)}</span>
            </div>
            <div className="flex justify-between items-center mt-1">
              <span>Status</span>
              <StatusBadge status={order.status} />
            </div>
          </div>
        </div>
      )}

      {/* ── Conversation History ── */}
      <div className="flex-1 overflow-y-auto px-4 py-2 messages-scroll">
        <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-3 px-1">
          Conversation
        </p>
        {messages && messages.length > 0 ? (
          messages.map((msg) => <MessageBubble key={msg.id} message={msg} />)
        ) : (
          <p className="text-sm text-gray-400 text-center mt-8">No messages yet.</p>
        )}
      </div>
    </div>
  )
}
