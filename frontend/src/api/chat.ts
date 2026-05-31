import type { ChatRequest, ChatResponse, ConversationListItem, ConversationHistoryResponse } from '../types';

const BASE = '';

export async function sendMessage(req: ChatRequest): Promise<ChatResponse> {
  const res = await fetch(`${BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || '请求失败');
  }
  return res.json();
}

export function sendMessageStream(
  req: ChatRequest,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  onError: (err: Error) => void,
  onDone: () => void,
): AbortController {
  const controller = new AbortController();

  fetch(`${BASE}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal: controller.signal,
  }).then(async (response) => {
    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: response.statusText }));
      onError(new Error(err.detail || '流式请求失败'));
      return;
    }

    const reader = response.body?.getReader();
    if (!reader) {
      onError(new Error('无法读取响应流'));
      return;
    }

    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      let eventType = '';
      for (const line of lines) {
        if (line.startsWith('event: ')) {
          eventType = line.slice(7).trim();
        } else if (line.startsWith('data: ')) {
          try {
            const data = JSON.parse(line.slice(6));
            onEvent(eventType, data);
          } catch {
            // skip malformed JSON
          }
        }
      }
    }
    onDone();
  }).catch((err) => {
    if (err.name !== 'AbortError') {
      onError(err);
    }
  });

  return controller;
}

export async function listConversations(userId = 'default_user'): Promise<ConversationListItem[]> {
  const res = await fetch(`${BASE}/conversations?user_id=${encodeURIComponent(userId)}`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.conversations || [];
}

export async function getConversationHistory(conversationId: string): Promise<ConversationHistoryResponse | null> {
  const res = await fetch(`${BASE}/conversations/${encodeURIComponent(conversationId)}`);
  if (!res.ok) return null;
  return res.json();
}

export async function createConversation(userId = 'default_user'): Promise<string | null> {
  const res = await fetch(`${BASE}/conversations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id: userId }),
  });
  if (!res.ok) return null;
  const data = await res.json();
  return data.conversation_id;
}

export async function deleteConversation(conversationId: string): Promise<boolean> {
  const res = await fetch(`${BASE}/conversations/${encodeURIComponent(conversationId)}`, {
    method: 'DELETE',
  });
  return res.ok;
}
