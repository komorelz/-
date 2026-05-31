import React from 'react';
import type { Message } from '../types';

interface Props {
  message: Message;
}

const ChatMessage: React.FC<Props> = ({ message }) => {
  const isUser = message.role === 'user';
  const isTool = message.role === 'tool';

  if (isTool) {
    // Tool call result - shown as a compact info box
    const toolCallId = message.metadata?.tool_call_id;
    return (
      <div className="message tool-message">
        <div className="tool-header">🔧 工具结果{toolCallId ? ` (${toolCallId.slice(0, 8)})` : ''}</div>
        <div className="tool-content">{message.content}</div>
      </div>
    );
  }

  // Check if this assistant message has tool_calls (no content, just tool calls metadata)
  const hasToolCalls = message.role === 'assistant' && !message.content && message.metadata?.tool_calls;

  if (hasToolCalls) {
    const agent = message.metadata?.agent || 'assistant';
    return (
      <div className="message assistant-message">
        <div className="message-agent">🤖 {agent === 'master' ? '主控' : agent} 调用工具</div>
        {message.metadata!.tool_calls!.map((tc, i) => (
          <div key={i} className="tool-call-item">
            <span className="tool-call-name">{tc.name}</span>
            <pre className="tool-call-args">{JSON.stringify(tc.args, null, 2)}</pre>
          </div>
        ))}
      </div>
    );
  }

  // Normal message (user or assistant)
  if (!message.content) return null;

  return (
    <div className={`message ${isUser ? 'user-message' : 'assistant-message'}`}>
      <div className="message-role">{isUser ? '👤 你' : '🤖 客服'}</div>
      <div className="message-content">{message.content}</div>
    </div>
  );
};

export default ChatMessage;
