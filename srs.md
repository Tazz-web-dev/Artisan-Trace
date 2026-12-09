# Software Requirements Specification
## Traceability Application for Trading of Handmade Products

Version 1.0

---

## 1. Introduction

### 1.1 Purpose
This document defines the functional and non-functional requirements for a web-based traceability and trading platform for handmade products. The system enables artisans to register products, buyers to verify authenticity through traceable product codes, and both parties to transact in a built-in marketplace.

### 1.2 Scope
The system covers three core domains:
- **Product Filing & Traceability** — Artisans file products with detailed information and images; each product receives a unique, scannable code for public verification.
- **Blockchain Anchoring** — A hash of each product record is stored on a blockchain to provide tamper-evident provenance.
- **Marketplace Trading** — Artisans list products for sale; consumers browse, cart, purchase, and track orders.

### 1.3 Definitions

| Term | Definition |
|------|------------|
| Artisan | A registered user who files and sells handmade products |
| Consumer | A registered user who searches for and purchases products |
| Admin | A user who manages the platform (users, products, orders, disputes) |
| Product Code | A unique, human-readable alphanumeric identifier assigned to each filed product, also encoded as a scannable QR code |
| Filing | The process of registering a product's information and images into the system |
| QR Code | A scannable image encoding the product code for quick lookup |
| Hash Anchor | A cryptographic digest of a product record stored on a blockchain to verify data integrity |

---

## 2. Overall Description

### 2.1 User Roles and Characteristics

| Role | Description | Key Actions |
|------|-------------|-------------|
| Artisan | Registers an account, files products, manages listings, fulfills orders | File product, manage inventory, view orders, update profile |
| Consumer | Browses the marketplace, searches by product code, purchases products | Search/scan code, browse catalog, add to cart, checkout, track orders |
| Admin | Oversees the platform, approves/removes listings, manages users, views audit logs | Approve/reject filings, manage users, view logs, resolve disputes |

### 2.2 Assumptions and Dependencies
- Users access the system via a modern web browser (desktop and mobile).
- The server must support image upload and storage (local filesystem or cloud).
- A blockchain network (public testnet or private chain) is available for hash anchoring.
- Email service is available for account verification and notifications.

---

## 3. Functional Requirements

### 3.1 Authentication and User Management

| ID | Requirement |
|----|-------------|
| AUTH-01 | Users shall register with email and password, with email verification |
| AUTH-02 | Users shall log in with email and password; sessions persist via JWT or server-side session |
| AUTH-03 | Three roles exist: `artisan`, `consumer`, `admin`. Role is selected at registration |
| AUTH-04 | Users can reset their password via email |
| AUTH-05 | Users can edit their profile (name, bio, avatar, contact info) |
| AUTH-06 | Admin can list, suspend, or delete user accounts |

### 3.2 Product Filing (Artisan)

| ID | Requirement |
|----|-------------|
| FIL-01 | Artisan shall fill in product information and upload up to 3 product images |
| FIL-02 | Required product fields: name, description, materials, origin (region/country), artisan name, category, price, dimensions (LxWxH), weight, production date, certifications (optional) |
| FIL-03 | Upon submission, the system generates a unique, human-readable product code (e.g., `HND-CAT-0001`) |
| FIL-04 | A QR code encoding the product code is generated and made available for download/print |
| FIL-05 | All filed data is stored in a database; uploaded images are stored on the server, and their access URLs are saved in the database |
| FIL-06 | A cryptographic hash of the filed record (concatenated fields + image URLs) is computed and anchored to a blockchain; the blockchain transaction ID is stored alongside the product record |
| FIL-07 | The artisan can view, edit, or de-list their own filed products |
| FIL-08 | Admin may approve or reject a product filing before it becomes publicly visible (configurable moderation) |

### 3.3 Product Query and Traceability (Consumer / Public)

| ID | Requirement |
|----|-------------|
| QRY-01 | Any visitor can query a product by its unique product code (typed or scanned QR) |
| QRY-02 | The query result displays all filed product information except internal/audit fields |
| QRY-03 | The blockchain anchor transaction ID and a verification status (hash matches / hash mismatch / not found) are displayed |
| QRY-04 | Every product code query is logged in the database with: timestamp, product code, IP address or user ID (if authenticated), and result status |
| QRY-05 | Admin can view and export query logs |

### 3.4 Marketplace Trading

| ID | Requirement |
|----|-------------|
| TRD-01 | Artisans can list filed products for sale with a set price and available quantity |
| TRD-02 | Consumers can browse products by category, search by keyword, or filter by artisan/region/price range |
| TRD-03 | Consumers can add products to a shopping cart |
| TRD-04 | Consumers can proceed to checkout, enter a shipping address, and place an order |
| TRD-05 | Order statuses flow: `pending` → `confirmed` → `shipped` → `delivered` → `completed` |
| TRD-06 | Artisans can view and update order status (confirm, mark shipped, mark delivered) |
| TRD-07 | Admin can view all orders and intervene (cancel, refund, dispute resolution) |
| TRD-08 | Payment processing is handled by a third-party gateway (e.g., Stripe, PayPal); the system stores transaction IDs |

### 3.5 Audit and Logging

| ID | Requirement |
|----|-------------|
| LOG-01 | All product code queries are logged as specified in QRY-04 |
| LOG-02 | All product filings (create, update, de-list) are logged with user ID and timestamp |
| LOG-03 | All order status changes are logged with the acting user ID and timestamp |
| LOG-04 | Admin can view, filter, and export audit logs |

### 3.6 Blockchain Anchoring

| ID | Requirement |
|----|-------------|
| BCH-01 | On product filing and on any subsequent edit, a SHA-256 hash of the product record (canonical JSON) is computed |
| BCH-02 | The hash is submitted to a blockchain network as a transaction; the returned transaction ID is stored |
| BCH-03 | On query, the system re-computes the hash from the current database record and compares it against the on-chain value to produce a verification status |

---

## 4. Non-Functional Requirements

| ID | Requirement |
|----|-------------|
| NFR-01 | The system shall be a web application accessible via modern browsers (Chrome, Firefox, Safari, Edge) |
| NFR-02 | Page load times shall not exceed 3 seconds under normal load |
| NFR-03 | The system shall support at least 100 concurrent users at launch |
| NFR-04 | Passwords shall be hashed with bcrypt (minimum 10 rounds) |
| NFR-05 | All API endpoints (except public product query and login/register) shall require authentication |
| NFR-06 | Uploaded images shall be validated for type (JPEG, PNG) and size (max 5 MB per image) |
| NFR-07 | The system shall log all access attempts to admin endpoints |
| NFR-08 | The application shall be responsive and usable on mobile screens (320px+ width) |
| NFR-09 | Database backups shall be automated daily |

---

## 5. Data Model (Conceptual Entities)

- **User** — id, email, password_hash, role (artisan/consumer/admin), name, bio, avatar_url, contact_info, created_at, updated_at
- **Product** — id, product_code, artisan_id, name, description, materials, origin, category, certifications, dimensions (length, width, height), weight, production_date, price, quantity_available, status (draft/pending/approved/rejected/delisted), blockchain_tx_id, created_at, updated_at
- **ProductImage** — id, product_id, url, sort_order
- **ProductCodeScan** — id, product_id, queried_by (nullable), ip_address, result_status, created_at
- **Order** — id, consumer_id, product_id, quantity, total_price, status, shipping_address, payment_gateway, payment_tx_id, created_at, updated_at
- **AuditLog** — id, user_id, action, entity_type, entity_id, details (JSON), created_at

---

## 6. System Constraints and Future Considerations

- **Blockchain**: MVP uses a public testnet (e.g., Ethereum Sepolia) for hash anchoring; mainnet deployment planned for production.
- **Image Storage**: MVP stores images on local server filesystem; cloud storage (S3, Cloudinary) is the planned production target.
- **Payment**: MVP integrates with a single payment gateway (Stripe); additional gateways may be added later.
- **Notifications**: MVP does not include real-time notifications; email confirmations for registration, order placement, and status updates are sufficient for launch.

---

## 7. Revision History

| Version | Date | Description |
|---------|------|-------------|
| 1.0 | 2026-06-12 | Initial SRS based on requirements document and stakeholder clarification |
