-- Схема PostgreSQL для прототипа аналитического модуля АРМ маркетолога.
-- Файл сгенерирован на основе SQLAlchemy ORM-моделей.
-- Перед применением создайте базу данных (например, marketing_db).

CREATE TABLE channels (
	id SERIAL NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	channel_type VARCHAR(60) DEFAULT 'Онлайн' NOT NULL, 
	description TEXT DEFAULT '' NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_channels_name UNIQUE (name)
);

CREATE TABLE clients (
	id SERIAL NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	company VARCHAR(160) DEFAULT '' NOT NULL, 
	email VARCHAR(160) DEFAULT '' NOT NULL, 
	phone VARCHAR(40) DEFAULT '' NOT NULL, 
	source VARCHAR(80) DEFAULT 'Не указан' NOT NULL, 
	status VARCHAR(40) DEFAULT 'Новый' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_clients_created_at ON clients (created_at);
CREATE INDEX ix_clients_name ON clients (name);
CREATE INDEX ix_clients_status ON clients (status);

CREATE TABLE customer_segments (
	id SERIAL NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	description TEXT DEFAULT '' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_customer_segments_name UNIQUE (name)
);

CREATE TABLE products (
	id SERIAL NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	category VARCHAR(100) DEFAULT '' NOT NULL, 
	price NUMERIC(12, 2) DEFAULT '0' NOT NULL, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_products_price_nonnegative CHECK (price >= 0)
);

CREATE INDEX ix_products_category ON products (category);

CREATE TABLE roles (
	id SERIAL NOT NULL, 
	name VARCHAR(40) NOT NULL, 
	description VARCHAR(255) DEFAULT '' NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_roles_name UNIQUE (name)
);

CREATE TABLE campaigns (
	id SERIAL NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	channel_id INTEGER, 
	start_date DATE, 
	end_date DATE, 
	budget NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
	status VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_campaigns_budget_nonnegative CHECK (budget >= 0), 
	CONSTRAINT ck_campaigns_dates_order CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE SET NULL
);

CREATE INDEX ix_campaigns_channel_id ON campaigns (channel_id);
CREATE INDEX ix_campaigns_status ON campaigns (status);

CREATE TABLE client_segments (
	id SERIAL NOT NULL, 
	client_id INTEGER NOT NULL, 
	segment_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_client_segments_pair UNIQUE (client_id, segment_id), 
	FOREIGN KEY(client_id) REFERENCES clients (id) ON DELETE CASCADE, 
	FOREIGN KEY(segment_id) REFERENCES customer_segments (id) ON DELETE CASCADE
);

CREATE INDEX ix_client_segments_segment_id ON client_segments (segment_id);

CREATE TABLE users (
	id SERIAL NOT NULL, 
	username VARCHAR(60) NOT NULL, 
	full_name VARCHAR(160) NOT NULL, 
	email VARCHAR(160) DEFAULT '' NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	role_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_users_username UNIQUE (username), 
	FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT
);

CREATE INDEX ix_users_is_active ON users (is_active);
CREATE INDEX ix_users_role_id ON users (role_id);

CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	action VARCHAR(100) NOT NULL, 
	entity VARCHAR(100) DEFAULT '' NOT NULL, 
	entity_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_audit_logs_entity ON audit_logs (entity, entity_id);
CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);

CREATE TABLE campaign_metrics (
	id SERIAL NOT NULL, 
	campaign_id INTEGER NOT NULL, 
	metric_date DATE NOT NULL, 
	impressions INTEGER DEFAULT '0' NOT NULL, 
	clicks INTEGER DEFAULT '0' NOT NULL, 
	spend NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
	conversions INTEGER DEFAULT '0' NOT NULL, 
	revenue NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_campaign_metrics_campaign_date UNIQUE (campaign_id, metric_date), 
	CONSTRAINT ck_metrics_impressions_nonnegative CHECK (impressions >= 0), 
	CONSTRAINT ck_metrics_clicks_nonnegative CHECK (clicks >= 0), 
	CONSTRAINT ck_metrics_clicks_not_above_impressions CHECK (clicks <= impressions), 
	CONSTRAINT ck_metrics_conversions_nonnegative CHECK (conversions >= 0), 
	CONSTRAINT ck_metrics_spend_nonnegative CHECK (spend >= 0), 
	CONSTRAINT ck_metrics_revenue_nonnegative CHECK (revenue >= 0), 
	FOREIGN KEY(campaign_id) REFERENCES campaigns (id) ON DELETE CASCADE
);

CREATE INDEX ix_campaign_metrics_date ON campaign_metrics (metric_date);

CREATE TABLE interactions (
	id SERIAL NOT NULL, 
	client_id INTEGER NOT NULL, 
	channel_id INTEGER, 
	campaign_id INTEGER, 
	interaction_type VARCHAR(80) DEFAULT 'Контакт' NOT NULL, 
	occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	details TEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id) ON DELETE CASCADE, 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE SET NULL, 
	FOREIGN KEY(campaign_id) REFERENCES campaigns (id) ON DELETE SET NULL
);

CREATE INDEX ix_interactions_campaign_id ON interactions (campaign_id);
CREATE INDEX ix_interactions_client_occurred_at ON interactions (client_id, occurred_at);

CREATE TABLE leads (
	id SERIAL NOT NULL, 
	client_id INTEGER, 
	campaign_id INTEGER, 
	status VARCHAR(50) DEFAULT 'Новый' NOT NULL, 
	source VARCHAR(80) DEFAULT 'Не указан' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(client_id) REFERENCES clients (id) ON DELETE SET NULL, 
	FOREIGN KEY(campaign_id) REFERENCES campaigns (id) ON DELETE SET NULL
);

CREATE INDEX ix_leads_campaign_id ON leads (campaign_id);
CREATE INDEX ix_leads_status_created_at ON leads (status, created_at);

CREATE TABLE marketing_reports (
	id SERIAL NOT NULL, 
	title VARCHAR(180) NOT NULL, 
	report_type VARCHAR(80) DEFAULT 'Общий' NOT NULL, 
	file_path VARCHAR(500) DEFAULT '' NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_marketing_reports_created_at ON marketing_reports (created_at);
CREATE INDEX ix_marketing_reports_created_by ON marketing_reports (created_by);

CREATE TABLE sales (
	id SERIAL NOT NULL, 
	client_id INTEGER, 
	campaign_id INTEGER, 
	sale_date DATE DEFAULT CURRENT_DATE NOT NULL, 
	amount NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
	status VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_sales_amount_nonnegative CHECK (amount >= 0), 
	FOREIGN KEY(client_id) REFERENCES clients (id) ON DELETE SET NULL, 
	FOREIGN KEY(campaign_id) REFERENCES campaigns (id) ON DELETE SET NULL
);

CREATE INDEX ix_sales_campaign_id ON sales (campaign_id);
CREATE INDEX ix_sales_sale_date ON sales (sale_date);

CREATE TABLE sale_items (
	id SERIAL NOT NULL, 
	sale_id INTEGER NOT NULL, 
	product_id INTEGER NOT NULL, 
	quantity INTEGER DEFAULT '1' NOT NULL, 
	unit_price NUMERIC(12, 2) DEFAULT '0' NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_sale_items_quantity_positive CHECK (quantity > 0), 
	CONSTRAINT ck_sale_items_price_nonnegative CHECK (unit_price >= 0), 
	FOREIGN KEY(sale_id) REFERENCES sales (id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE RESTRICT
);

CREATE INDEX ix_sale_items_product_id ON sale_items (product_id);
