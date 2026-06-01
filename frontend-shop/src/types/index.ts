// ========== 用户 ==========
export interface User {
  id: number;
  username: string;
  email: string;
  phone?: string;
  address?: string;
  role?: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

// ========== 商品 ==========
export interface Product {
  id: number;
  name: string;
  description?: string;
  category: string;
  price: number;
  stock: number;
  image_url?: string;
  status: string;
}

export interface PaginatedResponse<T> {
  code: number;
  data: T[];
  page: number;
  size: number;
  total: number;
  message: string;
}

// ========== 购物车 ==========
export interface CartItem {
  product_id: number;
  product_name: string;
  price: number;
  quantity: number;
  subtotal: number;
}

export interface CartResponse {
  items: CartItem[];
  total_amount: number;
}

// ========== 订单 ==========
export interface OrderItem {
  product_id: number;
  product_name: string;
  product_price: number;
  quantity: number;
  subtotal: number;
}

export interface Order {
  id: number;
  order_no: string;
  total_amount: number;
  status: string;
  shipping_address?: string;
  created_at: string;
  updated_at?: string;
  items?: OrderItem[];
}

// ========== 物流 ==========
export interface LogisticsNode {
  time: string;
  status: string;
  location: string;
}

export interface Logistics {
  id: number;
  order_id: number;
  carrier?: string;
  tracking_no?: string;
  status: string;
  estimated_delivery?: string;
  nodes: LogisticsNode[];
  created_at: string;
}

// ========== 售后 ==========
export interface AfterSale {
  id: number;
  order_id: number;
  type: string;
  reason?: string;
  status: string;
  refund_amount?: number;
  created_at: string;
}

// ========== 聊天 ==========
export interface ChatMessage {
  role: 'user' | 'assistant' | 'tool';
  content: string;
  turn_number?: number;
}

export interface ChatRequest {
  message: string;
  conversation_id?: string;
}

export interface ChatResponse {
  type: string;
  content: string;
  conversation_id?: string;
}
