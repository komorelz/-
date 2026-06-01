import React, { useState, useRef, useEffect, useCallback } from 'react';

interface Message {
  role: 'user' | 'assistant';
  content: string;
}

const WIDGET_CSS = `
.chat-widget-btn {
  position: fixed;
  bottom: 24px;
  right: 24px;
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: #059669;
  color: #fff;
  border: none;
  font-size: 24px;
  cursor: pointer;
  box-shadow: 0 4px 16px rgba(5,150,105,.4);
  z-index: 999;
  transition: transform .2s, box-shadow .2s;
  display: flex;
  align-items: center;
  justify-content: center;
}
.chat-widget-btn:hover {
  transform: scale(1.1);
  box-shadow: 0 6px 24px rgba(5,150,105,.5);
}
.chat-widget-panel {
  position: fixed;
  bottom: 92px;
  right: 24px;
  width: 400px;
  height: 520px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 8px 32px rgba(0,0,0,.15);
  z-index: 998;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.chat-widget-header {
  background: linear-gradient(135deg, #059669, #047857);
  color: #fff;
  padding: 12px 16px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
}
.chat-widget-close {
  background: none;
  border: none;
  color: #fff;
  font-size: 18px;
  cursor: pointer;
  padding: 0 4px;
  opacity: 0.8;
  transition: opacity .2s;
}
.chat-widget-close:hover { opacity: 1; }
.chat-widget-messages {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  background: #ECFDF5;
}
.chat-widget-msg {
  margin-bottom: 8px;
  display: flex;
  flex-direction: column;
}
.chat-widget-msg.user { align-items: flex-end; }
.chat-widget-msg.assistant { align-items: flex-start; }
.chat-widget-msg-bubble {
  max-width: 85%;
  padding: 8px 12px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
}
.chat-widget-msg.user .chat-widget-msg-bubble {
  background: #059669;
  color: #fff;
  border-bottom-right-radius: 4px;
}
.chat-widget-msg.assistant .chat-widget-msg-bubble {
  background: #fff;
  color: #064E3B;
  border-bottom-left-radius: 4px;
  box-shadow: 0 1px 3px rgba(0,0,0,.06);
}
.chat-widget-input-area {
  padding: 10px 12px;
  border-top: 1px solid #D1FAE5;
  display: flex;
  gap: 8px;
  background: #fff;
}
.chat-widget-input-area input {
  flex: 1;
  padding: 8px 10px;
  border: 1px solid #D1FAE5;
  border-radius: 20px;
  font-size: 13px;
  outline: none;
  background: #ECFDF5;
}
.chat-widget-input-area input:focus { border-color: #059669; background: #fff; }
.chat-widget-send {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: #059669;
  color: #fff;
  border: none;
  font-size: 16px;
  cursor: pointer;
  flex-shrink: 0;
  transition: background .2s, transform .15s;
}
.chat-widget-send:hover { background: #047857; }
.chat-widget-send:active { transform: scale(.95); }
.chat-widget-send:disabled { background: #A7F3D0; cursor: not-allowed; }
.chat-widget-loading {
  display: flex;
  gap: 4px;
  padding: 8px 12px;
}
.chat-widget-loading span {
  width: 6px; height: 6px;
  background: #10B981;
  border-radius: 50%;
  animation: bounce1 1.4s ease-in-out infinite;
}
.chat-widget-loading span:nth-child(2) { animation-delay: .2s; }
.chat-widget-loading span:nth-child(3) { animation-delay: .4s; }
@keyframes bounce1 {
  0%,80%,100% { transform: scale(0); }
  40% { transform: scale(1); }
}
`;

const ChatWidget: React.FC = () => {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(false);
  const [streamingText, setStreamingText] = useState('');
  const [conversationId, setConversationId] = useState<string>('');
  const msgsEnd = useRef<HTMLDivElement>(null);
  const aborter = useRef<AbortController | null>(null);

  useEffect(() => {
    msgsEnd.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingText]);

  const sendMessage = useCallback(async () => {
    const msg = text.trim();
    if (!msg || loading) return;
    setText('');
    setLoading(true);
    setStreamingText('');

    const userMsg: Message = { role: 'user', content: msg };
    setMessages(prev => [...prev, userMsg]);

    const controller = new AbortController();
    aborter.current = controller;

    let fullText = '';
    let done = false;

    try {
      const res = await fetch('/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: msg, conversation_id: conversationId }),
        signal: controller.signal,
      });

      if (!res.ok) {
        const errText = await res.text().catch(() => '');
        console.error('[ChatWidget] API error', res.status, errText.slice(0, 200));
        setMessages(prev => [...prev, { role: 'assistant', content: `抱歉，服务暂时不可用（${res.status}），请稍后再试。` }]);
        setLoading(false);
        return;
      }

      const reader = res.body?.getReader();
      if (!reader) throw new Error('No reader');

      const decoder = new TextDecoder();
      let buf = '';

      while (true) {
        const { value, done: streamDone } = await reader.read();
        if (streamDone) break;
        buf += decoder.decode(value, { stream: true });

        const lines = buf.split('\n');
        buf = lines.pop() || '';

        let event = '';
        let data = '';
        for (const line of lines) {
          if (!line.trim()) continue;
          if (line.startsWith('event: ')) {
            event = line.slice(7).trim();
            continue;
          }
          if (line.startsWith('data: ')) {
            data = line.slice(6).trim();
          } else {
            continue;
          }

          try {
            const parsed = JSON.parse(data);
            if (event === 'message' || event === 'sub_agent_call') {
              if (parsed.content) {
                fullText = parsed.content;
                setStreamingText(fullText);
              }
            } else if (event === 'info' && parsed.conversation_id) {
              setConversationId(parsed.conversation_id);
            } else if (event === 'done') {
              if (parsed.conversation_id) setConversationId(parsed.conversation_id);
              done = true;
            } else if (event === 'error') {
              setMessages(prev => [...prev, { role: 'assistant', content: '抱歉，出了点问题，请稍后再试。' }]);
              done = true;
            }
            event = '';
            data = '';
          } catch {
            // skip malformed lines
          }
        }
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        setMessages(prev => [...prev, { role: 'assistant', content: '网络错误，请稍后再试。' }]);
      }
    }

    if (fullText) {
      setMessages(prev => [...prev, { role: 'assistant', content: fullText }]);
    } else if (!done) {
      setMessages(prev => [...prev, { role: 'assistant', content: '抱歉，没有收到回复，请稍后再试。' }]);
    }
    setStreamingText('');
    setLoading(false);
    aborter.current = null;
  }, [text, loading, conversationId]);

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const handleToggle = () => {
    console.log('[ChatWidget] toggle, current open:', open);
    setOpen(!open);
  };

  if (!open) {
    return (
      <>
        <style>{WIDGET_CSS}</style>
        <button className="chat-widget-btn" onClick={handleToggle} title="智能客服">
          💬
        </button>
      </>
    );
  }

  return (
    <>
      <style>{WIDGET_CSS}</style>
      <div className="chat-widget-panel">
        <div className="chat-widget-header">
          <span>💬 智能客服</span>
          <button className="chat-widget-close" onClick={handleToggle}>✕</button>
        </div>
        <div className="chat-widget-messages">
          {messages.length === 0 && !loading && (
            <div style={{ textAlign: 'center', color: '#999', fontSize: 13, marginTop: 60 }}>
              <div style={{ fontSize: 36, marginBottom: 8 }}>💬</div>
              您好，有什么可以帮您？
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`chat-widget-msg ${m.role}`}>
              <div className="chat-widget-msg-bubble">{m.content}</div>
            </div>
          ))}
          {streamingText && (
            <div className="chat-widget-msg assistant">
              <div className="chat-widget-msg-bubble">{streamingText}</div>
            </div>
          )}
          {loading && !streamingText && (
            <div className="chat-widget-loading"><span/><span/><span/></div>
          )}
          <div ref={msgsEnd} />
        </div>
        <div className="chat-widget-input-area">
          <input
            type="text"
            placeholder="输入您的问题..."
            value={text}
            onChange={e => setText(e.target.value)}
            onKeyDown={handleKey}
            disabled={loading}
          />
          <button className="chat-widget-send" onClick={sendMessage} disabled={loading || !text.trim()}>
            ➤
          </button>
        </div>
      </div>
    </>
  );
};

export default ChatWidget;
