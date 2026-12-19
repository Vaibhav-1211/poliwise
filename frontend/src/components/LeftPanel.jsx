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
      <div className="flex items-center justify-center py-12 lg:h-full text-gray-500 text-sm">
        Loading conversation…
      </div>
    )
  }

  const { customer, brand, order, messages } = conversation

  return (
    <div className="flex flex-col lg:h-full lg:min-h-0">
      {/* ── Header ── */}
      <div className="px-4 sm:px-5 py-3.5 sm:py-4 border-b border-gray-100 bg-white">
        <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600 mb-0.5 break-words">
          {brand?.name}
        </p>
        <h2 className="text-base sm:text-lg font-bold text-gray-900 break-words">{customer?.name}</h2>
      </div>

      {/* ── Order Info ── */}
      {order && (
        <div className="mx-3 sm:mx-4 my-3 rounded-xl border border-gray-200 bg-gray-50 p-3.5 sm:p-4 min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-2">
            Order Details
          </p>
          <p className="text-sm font-semibold text-gray-800 break-words">{order.product_name}</p>
          <div className="mt-2 space-y-1.5 text-xs text-gray-600">
            <div className="flex flex-wrap justify-between gap-x-3 gap-y-0.5">
              <span>Order date</span>
              <span className="text-gray-800 font-medium text-right">{formatDate(order.order_date)}</span>
            </div>
            <div className="flex flex-wrap justify-between gap-x-3 gap-y-0.5">
              <span>Delivered</span>
              <span className="text-gray-800 font-medium text-right">{formatDate(order.delivery_date)}</span>
            </div>
            <div className="flex flex-wrap justify-between items-center gap-x-3 gap-y-1 pt-0.5">
              <span>Status</span>
              <StatusBadge status={order.status} />
            </div>
          </div>
        </div>
      )}

      {/* ── Conversation History ── */}
      <div className="lg:flex-1 lg:overflow-y-auto px-3 sm:px-4 py-2 pb-4 messages-scroll min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-3 px-1">
          Conversation
        </p>
        {messages && messages.length > 0 ? (
          messages.map((msg) => <MessageBubble key={msg.id} message={msg} />)
        ) : (
          <p className="text-sm text-gray-500 text-center my-6">No messages yet.</p>
        )}
      </div>
    </div>
  )
}
