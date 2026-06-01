// ========== 管理后台专用类型 ==========

/** 分类 */
export interface AdminCategory {
  id: number;
  name: string;
  parent_id: number | null;
}

/** 分类树节点 */
export interface CategoryTreeNode extends AdminCategory {
  children: CategoryTreeNode[];
}

/** 商品表单 */
export interface ProductForm {
  name: string;
  description: string;
  category_id: number;
  price: number;
  stock: number;
  image_url?: string;
}

/** 管理端订单 */
export interface AdminOrder {
  id: number;
  order_no: string;
  total_amount: number;
  status: string;
  shipping_address?: string;
  created_at: string;
  updated_at?: string;
  items: AdminOrderItem[];
  user: AdminOrderUser;
}

export interface AdminOrderItem {
  product_id: number;
  product_name: string;
  product_price: number;
  quantity: number;
  subtotal: number;
}

export interface AdminOrderUser {
  user_id: number;
  username: string;
  email: string;
}

/** 售后记录 */
export interface AdminAfterSale {
  id: number;
  order_id: number;
  user_id: number;
  type: 'refund' | 'return';
  reason: string;
  status: 'pending' | 'approved' | 'rejected' | 'completed';
  refund_amount: number;
  created_at: string;
  updated_at?: string;
  user: {
    username: string;
    email: string;
  };
}

/** 仪表盘统计 */
export interface DashboardStats {
  product_count: number;
  order_count: number;
  pending_after_sales: number;
  today_revenue: number;
}
