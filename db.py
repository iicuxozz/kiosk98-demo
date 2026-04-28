import sqlite3
import bcrypt
import logging
from typing import Optional, Tuple, List, Dict, Any

logger = logging.getLogger(__name__)

_instance: Optional["BotDB"] = None


class BotDB:
    """Singleton database manager for KIOSK 98 Telegram Bot.
    
    Manages all SQLite operations with WAL mode for parallel reads.
    Includes 13+ tables for users, drops, orders, auctions, battles, and more.
    
    Usage:
        db = BotDB()  # Always returns same instance (Singleton pattern)
        db.create_drop(...)
        db.get_user_stats(user_id)
    """
    
    def __new__(cls):
        global _instance
        if _instance is None:
            _instance = super().__new__(cls)
            _instance._initialized = False
        return _instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        # ЗАЩИТА ТАЙМАУТОМ И ПОТОКАМИ
        self.conn = sqlite3.connect('store.db', check_same_thread=False, timeout=20)
        
        # МАГИЯ ENTERPRISE: Включаем режим WAL. Навсегда убирает database is locked
        self.conn.execute('PRAGMA journal_mode=WAL;')
        self.conn.execute('PRAGMA synchronous=NORMAL;')
        
        self.cursor = self.conn.cursor()
        self.init_db()

    def init_db(self):
        """Initialize all database tables."""
        # Таблица пользователей
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            referrer INTEGER,
            utm TEXT,
            discount INTEGER DEFAULT 0,
            balance INTEGER DEFAULT 0
        )''')
        
        # Таблица дропов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS drops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            print_file TEXT,
            sold INTEGER DEFAULT 0,
            limit_count INTEGER DEFAULT 50,
            is_active INTEGER DEFAULT 1,
            description TEXT,
            color TEXT DEFAULT 'white',
            is_secret INTEGER DEFAULT 0,
            password TEXT,
            secret_price INTEGER DEFAULT 0,
            secret_expires_at TEXT,
            max_per_user INTEGER DEFAULT 0,
            secret_channel_msg_id INTEGER DEFAULT 0
        )''')
        
        # Таблица заказов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            drop_id INTEGER,
            user_id INTEGER,
            username TEXT,
            size TEXT,
            paid INTEGER DEFAULT 0,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')
        
        # Миграция: добавляем paid если нет (для старых БД)
        try:
            self.cursor.execute("ALTER TABLE orders ADD COLUMN paid INTEGER DEFAULT 0")
        except Exception:
            pass
        
        # Индексы
        self.cursor.execute('CREATE INDEX IF NOT EXISTS idx_orders_user_id ON orders(user_id)')
        self.cursor.execute('CREATE INDEX IF NOT EXISTS idx_orders_drop_id ON orders(drop_id)')
        self.cursor.execute('CREATE INDEX IF NOT EXISTS idx_drops_active ON drops(is_active)')
        self.cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_referrer ON users(referrer)')
        
        # Таблица настроек
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )''')
        
        # Таблица аукционов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS auctions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            print_file TEXT,
            color TEXT,
            current_price INTEGER,
            start_price INTEGER DEFAULT 0,
            message_id INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            approved INTEGER DEFAULT 0,
            buyer_id INTEGER DEFAULT 0,
            bid_end_time REAL DEFAULT 0
        )''')
        
        # Таблица битв дизайнов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS battles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            print1 TEXT,
            print2 TEXT,
            votes1 INTEGER DEFAULT 0,
            votes2 INTEGER DEFAULT 0,
            message_id INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            approved INTEGER DEFAULT 1
        )''')
        
        # Таблица голосов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS battle_votes (
            user_id INTEGER,
            battle_id INTEGER,
            PRIMARY KEY (user_id, battle_id)
        )''')
        
        # Таблица использованных принтов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS used_prints (
            print_file TEXT PRIMARY KEY
        )''')
        
        # Таблица адресов доставки
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS shipping (
            order_id TEXT PRIMARY KEY,
            user_id INTEGER,
            info TEXT,
            delivery_method TEXT DEFAULT 'cdek',
            tracking_number TEXT,
            status TEXT DEFAULT 'processing'
        )''')
        
        # Таблица корзины
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS cart (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            drop_id INTEGER,
            size TEXT,
            qty INTEGER DEFAULT 1,
            added_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')
        
        # Таблица успешных дизайнов (для AI feedback)
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS design_ratings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            print_file TEXT UNIQUE,
            prompt TEXT,
            ai_style TEXT,
            brand_line TEXT DEFAULT 'ARCHIVE',
            quality_score INTEGER DEFAULT 0,
            sales_count INTEGER DEFAULT 0,
            rating INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        # Таблица ожидающих заказов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS pending_orders (
            order_id TEXT PRIMARY KEY,
            user_id INTEGER,
            status TEXT,
            data TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            expires_at DATETIME
        )''')
        
        # Таблица памяти пользователей
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS user_memory (
            user_id INTEGER PRIMARY KEY,
            conversation_history TEXT,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        # A/B тестирование постеров
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS ab_tests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            drop_id INTEGER,
            variant_a TEXT,
            variant_b TEXT,
            clicks_a INTEGER DEFAULT 0,
            clicks_b INTEGER DEFAULT 0,
            message_id_a INTEGER DEFAULT 0,
            message_id_b INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        # Отслеживание стикер-паков
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS sticker_packs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            print_file TEXT,
            sticker_set_name TEXT UNIQUE,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        # Платежи через Stars
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS stars_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT,
            user_id INTEGER,
            amount_stars INTEGER,
            telegram_charge_id TEXT UNIQUE,
            provider_charge_id TEXT,
            status TEXT DEFAULT "pending",
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        # Буфер возвратов
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS refund_data (
            order_id TEXT PRIMARY KEY,
            user_id INTEGER,
            balance_used INTEGER DEFAULT 0,
            discount_used INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        # Промокоды
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS promo_codes (
            code TEXT PRIMARY KEY COLLATE NOCASE,
            discount_percent INTEGER DEFAULT 0,
            discount_amount INTEGER DEFAULT 0,
            max_uses INTEGER DEFAULT 1,
            used_count INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        # Фото-отзывы
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS photo_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            photo_file_id TEXT,
            status TEXT DEFAULT 'pending',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')

        self.conn.commit()
        
        # Дефолтные настройки
        self._init_default_setting("sbp_phone", "+70000000000")
        self._init_default_setting("sbp_bank", "Т-Банк")
        self._init_default_setting("sbp_name", "Иван И.")
        self._init_default_setting("default_limit", "50")
        self._init_default_setting("ai_style", "Random")

    def _init_default_setting(self, key, val):
        """Initialize default setting if not exists."""
        self.cursor.execute("SELECT value FROM settings WHERE key=?", (key,))
        if not self.cursor.fetchone():
            self.cursor.execute("INSERT INTO settings (key, value) VALUES (?, ?)", (key, val))
            self.conn.commit()

    # --- SETTINGS ---
    def get_setting(self, key: str) -> str:
        """Get setting value."""
        self.cursor.execute("SELECT value FROM settings WHERE key=?", (key,))
        res = self.cursor.fetchone()
        return res[0] if res else ""
    
    def set_setting(self, key: str, val: Any) -> None:
        """Set setting value."""
        self.cursor.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(val))
        )
        self.conn.commit()
    
    def get_default_limit(self) -> int:
        """Get default drop limit."""
        val = self.get_setting("default_limit")
        return int(val) if val else 50
    
    def set_default_limit(self, limit: int) -> None:
        """Set default drop limit."""
        self.set_setting("default_limit", limit)
    
    def get_ai_style(self) -> str:
        """Get AI generation style."""
        return self.get_setting("ai_style") or "Random"
    
    def set_ai_style(self, style: str) -> None:
        """Set AI generation style."""
        self.set_setting("ai_style", style)
    
    def get_price(self) -> int:
        """Get product price."""
        val = self.get_setting("product_price")
        return int(val) if val else 0

    def set_price(self, price: int) -> None:
        """Set product price."""
        self.set_setting("product_price", str(price))

    def get_ai_model(self) -> str:
        """Get AI model."""
        return self.get_setting("ai_model") or "flux.2-pro"
    
    def set_ai_model(self, model: str) -> None:
        """Set AI model."""
        self.set_setting("ai_model", model)

    def get_image_quality(self) -> str:
        """Get image quality."""
        return self.get_setting("image_quality") or "high"
    
    def set_image_quality(self, quality: str) -> None:
        """Set image quality."""
        self.set_setting("image_quality", quality)

    # --- USERS ---
    def add_user(self, user_id: int, username: str, referrer: Optional[int] = None, utm: Optional[str] = None) -> None:
        """Add new user."""
        self.cursor.execute("SELECT id FROM users WHERE id=?", (user_id,))
        if not self.cursor.fetchone():
            self.cursor.execute("INSERT INTO users (id, username, referrer, utm) VALUES (?, ?, ?, ?)", (user_id, username, referrer, utm))
            self.conn.commit()
    
    def get_all_users(self) -> List[int]:
        """Get all user IDs."""
        self.cursor.execute("SELECT id FROM users")
        return [r[0] for r in self.cursor.fetchall()]
    
    def get_vip_users(self, min_purchases: int = 3) -> List[int]:
        """Get VIP users (min N purchases)."""
        self.cursor.execute("SELECT user_id, COUNT(*) as c FROM orders WHERE paid=1 GROUP BY user_id HAVING c >= ?", (min_purchases,))
        return [r[0] for r in self.cursor.fetchall()]
    
    def get_total_stats(self) -> Tuple[int, int]:
        """Get total (users, paid_orders)."""
        self.cursor.execute("SELECT COUNT(*) FROM users")
        u = self.cursor.fetchone()[0]
        self.cursor.execute("SELECT COUNT(*) FROM orders WHERE paid=1")
        o = self.cursor.fetchone()[0]
        return u, o
    
    def get_checkout_stats(self, user_id: Optional[int] = None) -> Dict[str, Any]:
        """Get checkout stats for user or all."""
        if user_id:
            self.cursor.execute("""
                SELECT 
                    COUNT(*) as total_orders,
                    COUNT(DISTINCT drop_id) as unique_drops,
                    MAX(timestamp) as last_order_at
                FROM orders 
                WHERE user_id = ? AND paid=1
            """, (user_id,))
            row = self.cursor.fetchone()
            return {
                'total_orders': row[0] or 0,
                'unique_drops': row[1] or 0,
                'last_order_at': row[2] or None,
                'completed_orders': 0,
                'pending_orders': 0,
                'avg_order_value': 0,
            }
        else:
            self.cursor.execute("""
                SELECT 
                    COUNT(*) as total_orders,
                    COUNT(DISTINCT drop_id) as unique_drops,
                    MAX(timestamp) as last_order_at,
                    COUNT(DISTINCT user_id) as unique_buyers
                FROM orders
                WHERE paid=1
            """)
            row = self.cursor.fetchone()
            return {
                'total_orders': row[0] or 0,
                'unique_drops': row[1] or 0,
                'last_order_at': row[2] or None,
                'unique_buyers': row[3] or 0,
                'completed_orders': 0,
                'pending_orders': 0,
                'avg_order_value': 0,
            }
    
    def get_user_data(self, user_id: int) -> Tuple[int, Optional[int]]:
        """Get user (balance, referrer)."""
        self.cursor.execute("SELECT balance, referrer FROM users WHERE id=?", (user_id,))
        res = self.cursor.fetchone()
        return (res[0], res[1]) if res else (0, None)
    
    def add_balance(self, user_id: int, amount: int) -> None:
        """Add balance to user."""
        self.cursor.execute("UPDATE users SET balance = balance + ? WHERE id=?", (amount, user_id))
        self.conn.commit()

    def update_balance(self, user_id: int, amount: int) -> None:
        """Add balance (alias)."""
        self.add_balance(user_id, amount)

    def deduct_balance(self, user_id: int, amount: int) -> None:
        """Deduct balance from user."""
        self.cursor.execute("UPDATE users SET balance = balance - ? WHERE id=?", (amount, user_id))
        self.conn.commit()
    
    def set_discount(self, user_id: int, discount: int) -> None:
        """Set user discount %."""
        self.cursor.execute("UPDATE users SET discount=? WHERE id=?", (discount, user_id))
        self.conn.commit()
    
    def get_discount(self, user_id: int) -> int:
        """Get user discount %."""
        self.cursor.execute("SELECT discount FROM users WHERE id=?", (user_id,))
        res = self.cursor.fetchone()
        return res[0] if res else 0

    def get_utm_stats(self) -> List[Tuple]:
        """Get UTM source stats."""
        self.cursor.execute("SELECT utm, COUNT(*) FROM users WHERE utm IS NOT NULL GROUP BY utm")
        return self.cursor.fetchall()

    # --- DROPS & ORDERS ---
    def create_drop(self, print_file: str, desc: str = "", color: str = "white", 
                     is_secret: int = 0, password: Optional[str] = None,
                     secret_price: int = 0, secret_expires_at: Optional[str] = None, 
                     max_per_user: int = 0, secret_limit: int = 0) -> int:
        """Create new drop. Returns drop_id."""
        self.cursor.execute("UPDATE drops SET is_active=0 WHERE is_active=1 AND is_secret=?", (is_secret,))
        
        if is_secret:
            lim = secret_limit if secret_limit and secret_limit > 0 else 999999
        else:
            lim = self.get_default_limit()
        
        hashed_password = None
        if is_secret and password:
            hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        self.cursor.execute(
            "INSERT INTO drops (print_file, limit_count, description, color, is_secret, password, secret_price, secret_expires_at, max_per_user) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (print_file, lim, desc, color, is_secret, hashed_password, secret_price, secret_expires_at, max_per_user)
        )
        self.conn.commit()
        return self.cursor.lastrowid
    
    def get_active_drop(self) -> Optional[Tuple[int, str, int, int]]:
        """Get active public drop."""
        self.cursor.execute("SELECT id, print_file, sold, limit_count FROM drops WHERE is_active=1 AND is_secret=0")
        return self.cursor.fetchone()
    
    def get_drop(self, drop_id: int) -> Optional[Tuple[int, str, int, int, int]]:
        """Get drop by ID."""
        self.cursor.execute("SELECT id, print_file, sold, limit_count, is_active FROM drops WHERE id=?", (drop_id,))
        return self.cursor.fetchone()
    
    def get_drop_full(self, drop_id: int) -> Optional[Tuple]:
        """Get full drop info."""
        self.cursor.execute("SELECT id, print_file, sold, limit_count, is_active, description, color, is_secret, secret_price, secret_expires_at, max_per_user FROM drops WHERE id=?", (drop_id,))
        return self.cursor.fetchone()
    
    def kill_active_drop(self) -> None:
        """Deactivate active drop."""
        self.cursor.execute("UPDATE drops SET is_active=0 WHERE is_active=1")
        self.conn.commit()
    
    def get_archived_drops(self, limit: int = 10) -> List[Tuple]:
        """Get archived drops."""
        self.cursor.execute("SELECT id, print_file, is_active, sold, limit_count FROM drops ORDER BY id DESC LIMIT ?", (limit,))
        return self.cursor.fetchall()
    
    def check_secret_drop(self, password: str) -> Optional[Tuple[int, str]]:
        """Check secret drop password. Returns (drop_id, print_file) or None."""
        self.cursor.execute("SELECT id, print_file, password FROM drops WHERE is_secret=1 AND is_active=1")
        drops = self.cursor.fetchall()
        
        for drop_id, print_file, hashed_password in drops:
            if hashed_password and bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8')):
                return (drop_id, print_file)
        
        return None

    def count_user_orders_for_drop(self, user_id: int, drop_id: int) -> int:
        """Count paid orders for user on drop."""
        self.cursor.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND drop_id=? AND paid=1", (user_id, drop_id))
        return self.cursor.fetchone()[0]

    def get_drop_secret_price(self, drop_id: int) -> int:
        """Get secret drop custom price (0 = use standard)."""
        self.cursor.execute("SELECT secret_price FROM drops WHERE id=?", (drop_id,))
        row = self.cursor.fetchone()
        return row[0] if row and row[0] else 0

    def close_expired_secret_drops(self) -> List[Tuple[int, int]]:
        """Close expired secret drops. Returns list (id, msg_id)."""
        self.cursor.execute(
            "SELECT id, secret_channel_msg_id FROM drops WHERE is_secret=1 AND is_active=1 AND secret_expires_at IS NOT NULL AND secret_expires_at <= datetime('now')"
        )
        expired = [(r[0], r[1]) for r in self.cursor.fetchall()]
        if expired:
            ids = [e[0] for e in expired]
            self.cursor.execute(
                f"UPDATE drops SET is_active=0 WHERE id IN ({','.join('?' * len(ids))})",
                ids
            )
            self.conn.commit()
        return expired

    def save_secret_channel_msg(self, drop_id: int, msg_id: int) -> None:
        """Save countdown message ID in channel."""
        self.cursor.execute("UPDATE drops SET secret_channel_msg_id=? WHERE id=?", (msg_id, drop_id))
        self.conn.commit()

    def get_active_secret_drops_with_countdown(self) -> List[Tuple[int, str, int]]:
        """Get active secret drops with live countdown."""
        self.cursor.execute(
            "SELECT id, secret_expires_at, secret_channel_msg_id FROM drops "
            "WHERE is_secret=1 AND is_active=1 AND secret_channel_msg_id > 0 AND secret_expires_at IS NOT NULL"
        )
        return self.cursor.fetchall()

    def process_order(self, drop_id: int, user_id: int, username: str, size: str) -> Optional[Tuple[str, int, int, bool]]:
        """Reserve item (order). Returns (print_file, new_sold, limit, hit_limit) or None/closed_forever."""
        try:
            self.cursor.execute("BEGIN IMMEDIATE")
            
            self.cursor.execute("SELECT print_file, sold, limit_count, is_active, is_secret FROM drops WHERE id=?", (drop_id,))
            drop = self.cursor.fetchone()
            if not drop:
                self.conn.rollback()
                return None
            
            pf, sld, lim, is_act, is_secret = drop
            if is_act == 0:
                self.conn.rollback()
                return "closed_forever"

            if not is_secret and sld >= lim:
                self.conn.rollback()
                return None
            
            self.cursor.execute("INSERT INTO orders (drop_id, user_id, username, size) VALUES (?, ?, ?, ?)", (drop_id, user_id, username, size))
            new_sld = sld + 1
            
            self.cursor.execute("UPDATE drops SET sold=? WHERE id=?", (new_sld, drop_id))
            
            self.conn.commit()
            return pf, new_sld, lim, False
        except Exception as e:
            self.conn.rollback()
            logger.error(f"Error processing order: {e}")
            return None

    def confirm_sale(self, drop_id: int, user_id: int) -> Tuple[bool, int, int]:
        """Mark order as paid. Close drop if hit limit. Returns (hit_limit, paid_count, limit)."""
        try:
            self.cursor.execute("BEGIN IMMEDIATE")
            self.cursor.execute("SELECT limit_count, is_active, is_secret, print_file FROM drops WHERE id=?", (drop_id,))
            row = self.cursor.fetchone()
            if not row:
                self.conn.rollback()
                return False, 0, 0
            lim, is_act, is_secret, print_file = row

            self.cursor.execute(
                "UPDATE orders SET paid=1 WHERE id=("
                "  SELECT id FROM orders WHERE drop_id=? AND user_id=? AND paid=0"
                "  ORDER BY timestamp DESC LIMIT 1"
                ")",
                (drop_id, user_id)
            )

            self.cursor.execute(
                "SELECT COUNT(*) FROM orders WHERE drop_id=? AND paid=1",
                (drop_id,)
            )
            paid_count = self.cursor.fetchone()[0]

            if print_file:
                self.cursor.execute("UPDATE design_ratings SET sales_count = sales_count + 1 WHERE print_file=?", (print_file,))

            hit_limit = False
            if not is_secret and is_act == 1 and paid_count >= lim:
                self.cursor.execute("UPDATE drops SET is_active=0 WHERE id=?", (drop_id,))
                hit_limit = True

            self.conn.commit()
            return hit_limit, paid_count, lim
        except Exception as e:
            self.conn.rollback()
            logger.error(f"Error in confirm_sale: {e}")
            return False, 0, 0

    def return_to_stock(self, drop_id: int, user_id: Optional[int] = None) -> bool:
        """Return one reservation to stock."""
        try:
            self.cursor.execute("BEGIN IMMEDIATE")
            self.cursor.execute("SELECT sold, limit_count, is_active FROM drops WHERE id=?", (drop_id,))
            row = self.cursor.fetchone()
            if not row:
                self.conn.rollback()
                return False

            sold, limit_count, is_active = row
            if sold <= 0:
                self.conn.rollback()
                return False

            new_sold = sold - 1
            self.cursor.execute(
                "UPDATE drops SET sold=? WHERE id=?",
                (new_sold, drop_id),
            )

            if user_id is not None:
                self.cursor.execute(
                    "DELETE FROM orders WHERE id=("
                    "  SELECT id FROM orders WHERE drop_id=? AND user_id=? AND paid=0"
                    "  ORDER BY timestamp DESC LIMIT 1"
                    ")",
                    (drop_id, user_id)
                )

            self.conn.commit()
            return True
        except Exception as e:
            self.conn.rollback()
            logger.error(f"Error returning stock: {e}")
            return False

    def get_user_orders_list(self, user_id: int) -> List[Tuple]:
        """Get paid orders only."""
        self.cursor.execute("SELECT drop_id, size, timestamp FROM orders WHERE user_id=? AND paid=1", (user_id,))
        return self.cursor.fetchall()
    
    def get_orders(self) -> List[Tuple]:
        """Get all paid orders."""
        self.cursor.execute("SELECT id, drop_id, user_id, username, size FROM orders WHERE paid=1")
        return self.cursor.fetchall()
    
    def get_recent_orders(self, limit: int = 5) -> List[Tuple]:
        """Get recent orders."""
        self.cursor.execute("SELECT id, drop_id, user_id, username, size, timestamp FROM orders WHERE paid=1 ORDER BY id DESC LIMIT ?", (limit,))
        return self.cursor.fetchall()
    
    def get_active_carts_count(self) -> int:
        """Get count of active carts."""
        self.cursor.execute("SELECT COUNT(DISTINCT user_id) FROM cart")
        return self.cursor.fetchone()[0] or 0
    
    def get_revenue(self) -> int:
        """Get total paid orders count."""
        self.cursor.execute("SELECT COUNT(*) FROM orders WHERE paid=1")
        return self.cursor.fetchone()[0] or 0
    
    def save_shipping_info(self, order_id: str, user_id: int, text: str, delivery_method: str = "cdek") -> None:
        """Save shipping info."""
        self.cursor.execute("INSERT OR REPLACE INTO shipping (order_id, user_id, info, delivery_method) VALUES (?, ?, ?, ?)", (order_id, user_id, text, delivery_method))
        self.conn.commit()

    def set_tracking_number(self, order_id: str, tracking_number: str) -> bool:
        """Set tracking number."""
        self.cursor.execute("UPDATE shipping SET tracking_number=?, status='shipped' WHERE order_id=?", (tracking_number, order_id))
        self.conn.commit()
        return self.cursor.rowcount > 0

    def update_shipping_status(self, order_id: str, status: str) -> None:
        """Update shipping status."""
        self.cursor.execute("UPDATE shipping SET status=? WHERE order_id=?", (status, order_id))
        self.conn.commit()

    def get_user_shipments(self, user_id: int) -> List[Tuple]:
        """Get user shipping orders."""
        self.cursor.execute(
            "SELECT order_id, info, delivery_method, tracking_number, status FROM shipping WHERE user_id=? ORDER BY rowid DESC",
            (user_id,)
        )
        return self.cursor.fetchall()

    def has_pending_checkout(self, user_id: int, drop_id: int) -> bool:
        """Check for pending checkout."""
        self.cursor.execute(
            "SELECT order_id FROM pending_orders WHERE user_id=? AND order_id LIKE ? AND status='pending'",
            (user_id, f"{drop_id}_%")
        )
        return self.cursor.fetchone() is not None

    # --- USED PRINTS ---
    def get_used_prints(self) -> List[str]:
        """Get used prints list."""
        self.cursor.execute("SELECT print_file FROM used_prints")
        return [r[0] for r in self.cursor.fetchall()]
    
    def add_used_print(self, print_file: str) -> None:
        """Add used print."""
        self.cursor.execute("INSERT OR IGNORE INTO used_prints (print_file) VALUES (?)", (print_file,))
        self.conn.commit()

    # --- AUCTIONS ---
    def create_auction(self, print_file: str, color: str, start_price: int) -> int:
        """Create auction. Returns auction_id."""
        self.cursor.execute("UPDATE auctions SET is_active=0 WHERE is_active=1")
        self.cursor.execute(
            "INSERT INTO auctions (print_file, color, current_price, start_price, approved) VALUES (?, ?, ?, ?, 0)",
            (print_file, color, start_price, start_price)
        )
        self.conn.commit()
        return self.cursor.lastrowid
    
    def set_auction_message_id(self, aid: int, mid: int) -> None:
        """Set auction message ID."""
        self.cursor.execute("UPDATE auctions SET message_id=? WHERE id=?", (mid, aid))
        self.conn.commit()
    
    def get_active_auction(self) -> Optional[Tuple]:
        """Get active auction."""
        self.cursor.execute("SELECT id, print_file, color, current_price, message_id FROM auctions WHERE is_active=1")
        return self.cursor.fetchone()
    
    def get_pending_auction(self) -> Optional[Tuple]:
        """Get pending auction."""
        self.cursor.execute("SELECT id, print_file, color, current_price, message_id FROM auctions WHERE is_active=1 AND approved=0")
        return self.cursor.fetchone()
    
    def approve_auction(self, aid: int) -> None:
        """Approve auction."""
        self.cursor.execute("UPDATE auctions SET approved=1 WHERE id=?", (aid,))
        self.conn.commit()
    
    def update_auction_price(self, aid: int, new_price: int) -> None:
        """Update auction price."""
        self.cursor.execute("UPDATE auctions SET current_price=? WHERE id=?", (new_price, aid))
        self.conn.commit()
    
    def set_auction_buyer(self, aid: int, buyer_id: int, bid_end_time: float) -> None:
        """Set auction buyer."""
        self.cursor.execute("UPDATE auctions SET buyer_id=?, bid_end_time=? WHERE id=?", (buyer_id, bid_end_time, aid))
        self.conn.commit()
    
    def get_auction_full(self, aid: int) -> Optional[Tuple]:
        """Get full auction info."""
        self.cursor.execute("SELECT id, print_file, color, current_price, message_id, start_price, buyer_id, bid_end_time FROM auctions WHERE id=?", (aid,))
        return self.cursor.fetchone()
    
    def place_auction_bid(self, aid: int, buyer_id: int, new_price: int) -> bool:
        """Place auction bid. Returns True if success."""
        try:
            self.cursor.execute("BEGIN IMMEDIATE")
            self.cursor.execute(
                "UPDATE auctions SET buyer_id=?, current_price=? WHERE id=? AND is_active=1",
                (buyer_id, new_price, aid),
            )
            if self.cursor.rowcount == 0:
                self.conn.rollback()
                return False
            self.conn.commit()
            return True
        except Exception:
            self.conn.rollback()
            raise

    def close_auction(self, aid: int) -> None:
        """Close auction."""
        self.cursor.execute("UPDATE auctions SET is_active=0 WHERE id=?", (aid,))
        self.conn.commit()

    # --- BATTLES ---
    def create_battle(self, p1: str, p2: str) -> int:
        """Create design battle. Returns battle_id."""
        self.cursor.execute("UPDATE battles SET is_active=0 WHERE is_active=1")
        self.cursor.execute("INSERT INTO battles (print1, print2, approved) VALUES (?, ?, 0)", (p1, p2))
        self.conn.commit()
        return self.cursor.lastrowid

    def set_battle_message_id(self, bid: int, mid: int) -> None:
        """Set battle message ID."""
        self.cursor.execute("UPDATE battles SET message_id=? WHERE id=?", (mid, bid))
        self.conn.commit()

    def get_active_battle(self) -> Optional[Tuple]:
        """Get active battle."""
        self.cursor.execute("SELECT id, print1, print2, votes1, votes2, message_id FROM battles WHERE is_active=1")
        return self.cursor.fetchone()

    def get_pending_battle(self) -> Optional[Tuple]:
        """Get pending battle."""
        self.cursor.execute("SELECT id, print1, print2, votes1, votes2, message_id FROM battles WHERE is_active=1 AND approved=0")
        return self.cursor.fetchone()

    def approve_battle(self, bid: int) -> None:
        """Approve battle."""
        self.cursor.execute("UPDATE battles SET approved=1 WHERE id=?", (bid,))
        self.conn.commit()

    def add_battle_vote(self, user_id: int, bid: int, vote: int) -> bool:
        """Add battle vote (1 or 2). Returns True if success."""
        try:
            self.cursor.execute("INSERT INTO battle_votes (user_id, battle_id) VALUES (?, ?)", (user_id, bid))
            if vote == 1:
                self.cursor.execute("UPDATE battles SET votes1 = votes1 + 1 WHERE id=?", (bid,))
            else:
                self.cursor.execute("UPDATE battles SET votes2 = votes2 + 1 WHERE id=?", (bid,))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def close_battle(self, bid: int) -> None:
        """Close battle."""
        self.cursor.execute("UPDATE battles SET is_active=0 WHERE id=?", (bid,))
        self.conn.commit()

    # --- CART ---
    def add_to_cart(self, user_id: int, drop_id: int, size: str) -> None:
        """Add to cart."""
        self.cursor.execute("SELECT id FROM cart WHERE user_id=? AND drop_id=? AND size=?", (user_id, drop_id, size))
        if self.cursor.fetchone():
            self.cursor.execute("UPDATE cart SET qty = qty + 1 WHERE user_id=? AND drop_id=? AND size=?", (user_id, drop_id, size))
        else:
            self.cursor.execute("INSERT INTO cart (user_id, drop_id, size, qty) VALUES (?, ?, ?, 1)", (user_id, drop_id, size))
        self.conn.commit()

    def get_cart(self, user_id: int) -> List[Tuple]:
        """Get user cart."""
        self.cursor.execute("SELECT id, drop_id, size, qty FROM cart WHERE user_id=?", (user_id,))
        return self.cursor.fetchall()

    def clear_cart(self, user_id: int) -> None:
        """Clear cart."""
        self.cursor.execute("DELETE FROM cart WHERE user_id=?", (user_id,))
        self.conn.commit()

    def remove_from_cart(self, cart_id: int) -> None:
        """Remove from cart."""
        self.cursor.execute("DELETE FROM cart WHERE id=?", (cart_id,))
        self.conn.commit()

    # --- DESIGN RATINGS ---
    def save_generation(self, print_file: str, prompt: str, ai_style: str, 
                        brand_line: str = "ARCHIVE", quality_score: int = 0) -> None:
        """Save generated design metadata."""
        try:
            self.cursor.execute(
                "INSERT OR REPLACE INTO design_ratings (print_file, prompt, ai_style, brand_line, quality_score) VALUES (?, ?, ?, ?, ?)",
                (print_file, prompt[:500] if prompt else "", ai_style, brand_line, int(quality_score or 0))
            )
            self.conn.commit()
        except Exception as e:
            logger.error(f"Error saving design generation: {e}")

    def increment_design_sales(self, print_file: str) -> None:
        """Increment design sales count."""
        self.cursor.execute("UPDATE design_ratings SET sales_count = sales_count + 1 WHERE print_file=?", (print_file,))
        self.conn.commit()

    def get_top_designs(self, limit: int = 5, ai_style: Optional[str] = None, 
                        brand_line: Optional[str] = None) -> List[str]:
        """Get top successful designs."""
        if ai_style and brand_line:
            self.cursor.execute(
                "SELECT prompt FROM design_ratings WHERE ai_style=? AND brand_line=? ORDER BY sales_count DESC, quality_score DESC LIMIT ?",
                (ai_style, brand_line, limit)
            )
        elif ai_style:
            self.cursor.execute(
                "SELECT prompt FROM design_ratings WHERE ai_style=? ORDER BY sales_count DESC, quality_score DESC LIMIT ?",
                (ai_style, limit)
            )
        elif brand_line:
            self.cursor.execute(
                "SELECT prompt FROM design_ratings WHERE brand_line=? ORDER BY sales_count DESC, quality_score DESC LIMIT ?",
                (brand_line, limit)
            )
        else:
            self.cursor.execute("SELECT prompt FROM design_ratings ORDER BY sales_count DESC, quality_score DESC LIMIT ?", (limit,))
        return [r[0] for r in self.cursor.fetchall()]

    def get_design_stats(self) -> List[Tuple]:
        """Get design stats by ai_style."""
        self.cursor.execute("""
            SELECT ai_style, COUNT(*), AVG(sales_count)
            FROM design_ratings
            GROUP BY ai_style
        """)
        return self.cursor.fetchall()

    def get_brand_mode_journal(self, limit: int = 10) -> List[Tuple]:
        """Get effectiveness journal: brand_line x ai_style."""
        self.cursor.execute(
            """
            SELECT brand_line, ai_style, COUNT(*) as gens, SUM(sales_count) as sales,
                   ROUND(AVG(quality_score), 1) as q_avg
            FROM design_ratings
            GROUP BY brand_line, ai_style
            ORDER BY sales DESC, q_avg DESC, gens DESC
            LIMIT ?
            """,
            (limit,)
        )
        return self.cursor.fetchall()

    def get_top_brand_mode(self) -> Optional[Tuple]:
        """Get top performing brand_line + ai_style combination."""
        self.cursor.execute(
            """
            SELECT brand_line, ai_style, SUM(sales_count) as total_sales
            FROM design_ratings
            GROUP BY brand_line, ai_style
            ORDER BY total_sales DESC
            LIMIT 1
            """
        )
        return self.cursor.fetchone()

    def get_top_brand_lines(self, limit: int = 5) -> List[Tuple]:
        """Get top brand lines by sales."""
        self.cursor.execute(
            """
            SELECT brand_line, SUM(sales_count) as total_sales
            FROM design_ratings
            WHERE brand_line IS NOT NULL AND brand_line != ''
            GROUP BY brand_line
            ORDER BY total_sales DESC
            LIMIT ?
            """,
            (limit,)
        )
        return self.cursor.fetchall()

    def get_design_meta(self, print_file: str) -> Optional[Tuple]:
        """Get design metadata."""
        self.cursor.execute(
            "SELECT ai_style, brand_line, quality_score, sales_count FROM design_ratings WHERE print_file=?",
            (print_file,)
        )
        return self.cursor.fetchone()
    
    # --- PENDING ORDERS ---
    def save_pending_order(self, order_id: str, user_id: int, status: str, 
                            data: str, expires_at: Optional[str] = None) -> None:
        """Save pending order."""
        try:
            self.cursor.execute(
                "INSERT OR REPLACE INTO pending_orders (order_id, user_id, status, data, expires_at) VALUES (?, ?, ?, ?, ?)",
                (order_id, user_id, status, data, expires_at)
            )
            self.conn.commit()
        except Exception as e:
            logger.error(f"Error saving pending order: {e}")
    
    def get_pending_order(self, order_id: str) -> Optional[Tuple]:
        """Get pending order."""
        self.cursor.execute("SELECT order_id, user_id, status, data, expires_at FROM pending_orders WHERE order_id=?", (order_id,))
        return self.cursor.fetchone()
    
    def delete_pending_order(self, order_id: str) -> None:
        """Delete pending order."""
        self.cursor.execute("DELETE FROM pending_orders WHERE order_id=?", (order_id,))
        self.conn.commit()

    # --- USER MEMORY ---
    def save_user_memory(self, user_id: int, conversation_history: str) -> None:
        """Save user conversation history."""
        self.cursor.execute(
            "INSERT OR REPLACE INTO user_memory (user_id, conversation_history, last_updated) VALUES (?, ?, datetime('now'))",
            (user_id, conversation_history)
        )
        self.conn.commit()

    def get_user_memory(self, user_id: int) -> Optional[str]:
        """Get user conversation history."""
        self.cursor.execute("SELECT conversation_history FROM user_memory WHERE user_id=?", (user_id,))
        res = self.cursor.fetchone()
        return res[0] if res else None

    # --- PROMO CODES ---
    def create_promo_code(self, code: str, discount_percent: int = 0, discount_amount: int = 0, 
                          max_uses: int = 1) -> None:
        """Create promo code."""
        self.cursor.execute(
            "INSERT INTO promo_codes (code, discount_percent, discount_amount, max_uses) VALUES (?, ?, ?, ?)",
            (code.upper(), discount_percent, discount_amount, max_uses)
        )
        self.conn.commit()

    def use_promo_code(self, code: str) -> Optional[Tuple]:
        """Use promo code. Returns (discount_percent, discount_amount) or None."""
        self.cursor.execute(
            "SELECT discount_percent, discount_amount, max_uses, used_count FROM promo_codes WHERE code=? AND is_active=1",
            (code.upper(),)
        )
        row = self.cursor.fetchone()
        if not row:
            return None
        
        disc_pct, disc_amt, max_uses, used_count = row
        if used_count >= max_uses:
            return None
        
        self.cursor.execute(
            "UPDATE promo_codes SET used_count = used_count + 1 WHERE code=?",
            (code.upper(),)
        )
        self.conn.commit()
        return (disc_pct, disc_amt)

    # --- PHOTO REVIEWS ---
    def add_photo_review(self, user_id: int, photo_file_id: str) -> None:
        """Add photo review."""
        self.cursor.execute(
            "INSERT INTO photo_reviews (user_id, photo_file_id) VALUES (?, ?)",
            (user_id, photo_file_id)
        )
        self.conn.commit()

    def get_photo_reviews(self, status: str = "pending") -> List[Tuple]:
        """Get photo reviews by status."""
        self.cursor.execute(
            "SELECT id, user_id, photo_file_id, created_at FROM photo_reviews WHERE status=? ORDER BY created_at DESC",
            (status,)
        )
        return self.cursor.fetchall()

    def approve_photo_review(self, review_id: int) -> None:
        """Approve photo review."""
        self.cursor.execute("UPDATE photo_reviews SET status='approved' WHERE id=?", (review_id,))
        self.conn.commit()

    # --- RECOVER STALE ORDERS ---
    def recover_stale_orders(self) -> int:
        """Recover stale unpaid orders (older than 30 minutes). Returns count of recovered."""
        try:
            # Find orders older than 30 minutes that are unpaid
            self.cursor.execute("""
                SELECT id, drop_id, user_id FROM orders 
                WHERE paid=0 AND timestamp < datetime('now', '-30 minutes')
            """)
            stale = self.cursor.fetchall()
            
            count = 0
            for order_id, drop_id, user_id in stale:
                # Return to stock
                self.cursor.execute("SELECT sold FROM drops WHERE id=?", (drop_id,))
                row = self.cursor.fetchone()
                if row and row[0] > 0:
                    self.cursor.execute("UPDATE drops SET sold = sold - 1 WHERE id=?", (drop_id,))
                    # Delete the stale order
                    self.cursor.execute("DELETE FROM orders WHERE id=?", (order_id,))
                    count += 1
            
            if count > 0:
                self.conn.commit()
            return count
        except Exception as e:
            logger.error(f"Error recovering stale orders: {e}")
            return 0