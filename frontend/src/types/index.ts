export interface Message {
  id?: number;
  role: 'user' | 'assistant' | 'tool' | 'system';
  content: string | null;
  turn_number: number;
  created_at?: string;
  metadata?: {
    agent?: string;
    tool_calls?: Array<{
      name: string;
      args: Record<string, unknown>;
    }>;
    tool_call_id?: string;
  } | null;
}

export interface ChatRequest {
  message: string;
  conversation_id?: string;
  user_id?: string;
}

export interface ChatResponse {
  type: 'ask_user' | 'final_answer';
  content: string;
  conversation_id: string;
}

export interface ConversationListItem {
  conversation_id: string;
  title: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationHistoryResponse {
  conversation_id: string;
  messages: Message[];
}

export interface SSEEvent {
  event: string;
  data: Record<string, unknown>;
}
