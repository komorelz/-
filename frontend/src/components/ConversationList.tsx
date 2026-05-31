import React, { useEffect, useState } from 'react';
import type { ConversationListItem } from '../types';
import { listConversations, deleteConversation } from '../api/chat';

interface Props {
  currentId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  refreshTrigger: number;
}

const ConversationList: React.FC<Props> = ({ currentId, onSelect, onNew, onDelete, refreshTrigger }) => {
  const [conversations, setConversations] = useState<ConversationListItem[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    listConversations().then((list) => {
      setConversations(list);
      setLoading(false);
    }).catch(() => setLoading(false));
  }, [refreshTrigger]);

  const formatDate = (dateStr: string) => {
    try {
      const d = new Date(dateStr);
      return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
    } catch {
      return dateStr;
    }
  };

  const handleDelete = (e: React.MouseEvent, convId: string) => {
    e.stopPropagation();
    onDelete(convId);
  };

  return (
    <div className="conversation-list">
      <div className="sidebar-header">
        <h3>会话列表</h3>
        <button className="new-chat-btn" onClick={onNew}>＋ 新会话</button>
      </div>
      <div className="conversation-items">
        {loading && <div className="sidebar-loading">加载中...</div>}
        {!loading && conversations.length === 0 && (
          <div className="sidebar-empty">暂无会话</div>
        )}
        {conversations.map((conv) => (
          <div
            key={conv.conversation_id}
            className={`conversation-item ${conv.conversation_id === currentId ? 'active' : ''}`}
            onClick={() => onSelect(conv.conversation_id)}
          >
            <div className="conv-title">{conv.title || '新对话'}</div>
            <div className="conv-meta">
              <span className={`conv-status ${conv.status}`}>{conv.status}</span>
              <span className="conv-time">{formatDate(conv.updated_at)}</span>
            </div>
            <button
              className="delete-conv-btn"
              onClick={(e) => handleDelete(e, conv.conversation_id)}
              title="删除会话"
            >×</button>
          </div>
        ))}
      </div>
    </div>
  );
};

export default ConversationList;
