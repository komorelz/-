import React, { useState, useRef, useCallback, useEffect } from 'react';
import type { Message } from './types';
import { sendMessage, sendMessageStream, getConversationHistory, deleteConversation } from './api/chat';
import ChatMessage from './components/ChatMessage';
import ChatInput from './components/ChatInput';
import ConversationList from './components/ConversationList';
import './App.css';

const App: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [streamingText, setStreamingText] = useState('');
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Use refs to avoid stale closure issues
  const streamingTextRef = useRef('');
  const loadingRef = useRef(false);

  // Sync refs with state
  useEffect(() => { streamingTextRef.current = streamingText; }, [streamingText]);
  useEffect(() => { loadingRef.current = loading; }, [loading]);

  // Auto scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingText]);

  const loadHistory = useCallback(async (convId: string) => {
    const history = await getConversationHistory(convId);
    if (history) {
      setMessages(history.messages);
      setConversationId(convId);
    }
  }, []);

  const handleNewConversation = useCallback(() => {
    setConversationId(null);
    setMessages([]);
    setStreamingText('');
  }, []);

  const handleDeleteConversation = useCallback(async (convId: string) => {
    const ok = await deleteConversation(convId);
    if (ok) {
      if (convId === conversationId) {
        setConversationId(null);
        setMessages([]);
        setStreamingText('');
      }
      setRefreshTrigger(prev => prev + 1);
    }
  }, [conversationId]);

  const handleSelectConversation = useCallback((convId: string) => {
    loadHistory(convId);
  }, [loadHistory]);

  const finishWithText = useCallback((text: string, convId: string | null) => {
    if (text) {
      setMessages(prev => {
        const turn = prev.filter(m => m.role === 'user').length;
        // Avoid duplicates
        const last = prev[prev.length - 1];
        if (last?.role === 'assistant' && last.content === text) return prev;
        return [...prev, { role: 'assistant' as const, content: text, turn_number: turn }];
      });
    }
    setStreamingText('');
    setLoading(false);
    if (convId) setConversationId(convId);
    setRefreshTrigger(prev => prev + 1);
  }, []);

  const handleSend = useCallback((text: string) => {
    if (loadingRef.current) return;
    setLoading(true);
    setStreamingText('');
    streamingTextRef.current = '';

    const userMsg: Message = {
      role: 'user',
      content: text,
      turn_number: messages.filter(m => m.role === 'user').length + 1,
    };
    setMessages(prev => [...prev, userMsg]);

    let usedStream = false;
    let doneCalled = false;              // ← 防止 onDone 被重复调用
    let streamConvId: string | null = null; // ← 记录 SSE 创建的会话 ID
    const currentConvId = conversationId;

    const onDone = () => {
      if (doneCalled) return;            // ← 防重复 guard
      doneCalled = true;
      const finalText = streamingTextRef.current;
      if (finalText) {
        setMessages(prev => {
          const turn = prev.filter(m => m.role === 'user').length;
          const last = prev[prev.length - 1];
          if (last?.role === 'assistant' && last.content === finalText) return prev;
          return [...prev, { role: 'assistant' as const, content: finalText, turn_number: turn }];
        });
        setStreamingText('');
      }
      setLoading(false);
      setRefreshTrigger(prev => prev + 1);
    };

    const controller = sendMessageStream(
      { message: text, conversation_id: currentConvId || undefined },
      (event, data) => {
        usedStream = true;
        switch (event) {
          case 'message':
          case 'sub_agent_call': {
            const content = (data.content as string) || '';
            streamingTextRef.current = content;
            setStreamingText(content);
            break;
          }
          case 'tool_call':
            // 不显示工具调用通知，保持对话界面干净
            break;
          case 'info':
            if (data.conversation_id) {
              streamConvId = data.conversation_id as string;
              setConversationId(streamConvId);
            }
            break;
          case 'done':
            if (data.conversation_id) {
              streamConvId = data.conversation_id as string;
              setConversationId(streamConvId);
            }
            onDone();
            break;
          case 'error':
            setMessages(prev => [...prev, {
              role: 'assistant' as const,
              content: `❌ 错误: ${(data.message as string) || '未知错误'}`,
              turn_number: prev.filter(m => m.role === 'user').length,
            }]);
            setLoading(false);
            break;
        }
      },
      (err) => {
        console.warn('SSE failed, will fall back to sync:', err);
      },
      () => {
        // stream ended without 'done' event
        if (usedStream && !doneCalled) {
          onDone();
        }
      },
    );

    // Fallback to sync if SSE doesn't produce events within 3s
    setTimeout(async () => {
      if (!usedStream && loadingRef.current) {
        controller.abort();
        try {
          // 复用 SSE info 事件中的 conversationId，避免重复创建
          const convId = streamConvId || currentConvId || undefined;
          const res = await sendMessage({ message: text, conversation_id: convId });
          finishWithText(res.content, res.conversation_id);
        } catch (err) {
          setMessages(prev => [...prev, {
            role: 'assistant' as const,
            content: `❌ ${(err as Error).message}`,
            turn_number: prev.filter(m => m.role === 'user').length,
          }]);
          setLoading(false);
        }
      }
    }, 3000);
  }, [conversationId, messages, finishWithText]);

  return (
    <div className="app-container">
      <ConversationList
        currentId={conversationId}
        onSelect={handleSelectConversation}
        onNew={handleNewConversation}
        onDelete={handleDeleteConversation}
        refreshTrigger={refreshTrigger}
      />
      <div className="chat-area">
        <div className="chat-header">
          <h2>智能客服 Demo</h2>
          {conversationId && (
            <span className="conv-id">会话: {conversationId.slice(0, 8)}...</span>
          )}
        </div>
        <div className="messages-container">
          {messages.length === 0 && !loading && (
            <div className="welcome-message">
              <h3>👋 欢迎使用智能客服</h3>
              <p>您可以询问以下内容：</p>
              <ul>
                <li>📦 订单查询 — 如"我的订单 20240501001 到哪了？"</li>
                <li>🚚 物流跟踪 — 如"查一下 20240501001 的物流"</li>
                <li>📋 FAQ 问答 — 如"退换货政策是什么？"</li>
                <li>🔧 售后服务 — 如"商品保修多久？"</li>
              </ul>
            </div>
          )}
          {messages.map((msg, i) => (
            <ChatMessage key={i} message={msg} />
          ))}
          {streamingText && (
            <div className="message assistant-message streaming">
              <div className="message-role">🤖 客服</div>
              <div className="message-content">{streamingText}</div>
            </div>
          )}
          {loading && !streamingText && (
            <div className="message assistant-message">
              <div className="message-role">🤖 客服</div>
              <div className="message-content loading-dots">
                <span>.</span><span>.</span><span>.</span>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>
        <ChatInput onSend={handleSend} disabled={loading} />
      </div>
    </div>
  );
};

export default App;
