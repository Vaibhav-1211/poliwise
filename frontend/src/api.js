/**
 * Axios API helpers for Poliwise.
 *
 * All requests target the backend URL defined in VITE_API_URL env var,
 * defaulting to http://localhost:8000 for local development.
 */

import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const api = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
})

/** Fetch full conversation detail (customer, brand, order, messages). */
export async function fetchConversation(conversationId) {
  const { data } = await api.get(`/conversations/${conversationId}`)
  return data
}

/**
 * Ask the backend to generate an AI reply for the latest customer message.
 * Returns: { reply_log_id, ai_generated_response, retrieved_context }
 */
export async function generateReply(conversationId) {
  const { data } = await api.post('/generate-reply', { conversation_id: conversationId })
  return data
}

/**
 * Approve a reply log — stores the agent's (possibly edited) final response.
 * Returns the updated reply log object.
 */
export async function approveReplyLog(logId, { agentEditedResponse, finalResponse }) {
  const { data } = await api.post(`/reply-logs/${logId}`, {
    agent_edited_response: agentEditedResponse,
    final_response: finalResponse,
    status: 'approved',
  })
  return data
}

/**
 * Reset a demo conversation — clears reply_logs and agent/ai messages,
 * keeping customer messages and parent records intact.
 */
export async function resetConversation(conversationId) {
  const { data } = await api.post(`/conversations/${conversationId}/reset`)
  return data
}
