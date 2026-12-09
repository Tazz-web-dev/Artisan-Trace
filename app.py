import hashlib
import io
import json
import os
import secrets
import urllib.request
from datetime import datetime, date
import qrcode

from flask import (Flask, render_template, request, redirect, url_for,
                   session as flask_session, jsonify, flash, send_from_directory)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from dotenv import load_dotenv
from PIL import Image as PILImage
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

app = Flask(__name__, template_folder="templates")
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///app.db")
app.config["UPLOAD_DIR"] = os.environ.get("UPLOAD_DIR", "uploads")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

# Serve uploaded product images
@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(app.config.get("UPLOAD_DIR", "uploads"), filename)

db = SQLAlchemy(app)


@app.template_filter("dt")
def format_datetime(value):
    if value:
        return value.strftime("%Y-%m-%d %H:%M")
    return ""


@app.template_filter("d")
def format_date(value):
    if value:
        return value.strftime("%Y-%m-%d")
    return ""


@app.template_filter("first_image")
def first_image(product):
    img = product.images.order_by(ProductImage.sort_order).first()
    return img


@app.template_filter("dict_get")
def dict_get(d, key):
    return d.get(key, 0)


@app.template_filter("status_color")
def status_color(status):
    colors = {
        "pending": "bg-amber-100 text-amber-800",
        "confirmed": "bg-blue-100 text-blue-800",
        "shipped": "bg-purple-100 text-purple-800",
        "delivered": "bg-emerald-100 text-emerald-800",
        "completed": "bg-emerald-100 text-emerald-800",
        "cancelled": "bg-red-100 text-red-800",
        "refunded": "bg-rose-100 text-rose-800",
        "approved": "bg-emerald-100 text-emerald-800",
        "rejected": "bg-red-100 text-red-800",
        "draft": "bg-gray-100 text-gray-800",
    }
    return colors.get(status, "bg-gray-100 text-gray-800")


@app.template_filter("truncate")
def truncate_text(text, length=80):
    if text and len(text) > length:
        return text[:length] + "..."
    return text or ""


@app.template_filter("discount_percent")
def discount_percent(product):
    if product.compare_at_price and product.compare_at_price > product.price:
        return int((product.compare_at_price - product.price) / product.compare_at_price * 100)
    return 0


@app.template_filter("rating_stars")
def rating_stars(product):
    return range(5)


@app.template_filter("rating_filled")
def rating_filled(product):
    return range(int(product.rating))


@app.template_filter("in_stock")
def in_stock(product):
    return product.quantity > 0


# --- Models ---

class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="consumer")
    name = db.Column(db.String(255), nullable=False)
    bio = db.Column(db.Text, default="")
    avatar_url = db.Column(db.String(500), default="")
    contact_info = db.Column(db.String(500), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    products = db.relationship("Product", backref="artisan", lazy="dynamic")
    orders = db.relationship("Order", backref="consumer", lazy="dynamic", foreign_keys="Order.consumer_id")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {"id": self.id, "email": self.email, "role": self.role, "name": self.name}


class Product(db.Model):
    __tablename__ = "product"
    id = db.Column(db.Integer, primary_key=True)
    product_code = db.Column(db.String(50), unique=True, nullable=False)
    artisan_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    materials = db.Column(db.String(255), nullable=False)
    origin = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    certifications = db.Column(db.String(500), default="")
    length_cm = db.Column(db.Float, nullable=False)
    width_cm = db.Column(db.Float, nullable=False)
    height_cm = db.Column(db.Float, nullable=False)
    weight_g = db.Column(db.Float, nullable=False)
    production_date = db.Column(db.Date, nullable=False)
    price = db.Column(db.Float, nullable=False)
    compare_at_price = db.Column(db.Float, nullable=True)
    quantity = db.Column(db.Integer, default=1)
    rating = db.Column(db.Float, default=4.5)
    review_count = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), nullable=False, default="pending")
    blockchain_hash = db.Column(db.String(128), default="")
    blockchain_tx_id = db.Column(db.String(128), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    images = db.relationship("ProductImage", backref="product", lazy="dynamic", order_by="ProductImage.sort_order")

    def compute_hash(self):
        data = {
            "name": self.name, "description": self.description, "materials": self.materials,
            "origin": self.origin, "category": self.category, "certifications": self.certifications,
            "length_cm": self.length_cm, "width_cm": self.width_cm, "height_cm": self.height_cm,
            "weight_g": self.weight_g, "price": self.price, "product_code": self.product_code,
            "images": [img.url for img in self.images.order_by(ProductImage.sort_order).all()],
        }
        return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


class ProductImage(db.Model):
    __tablename__ = "product_image"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    url = db.Column(db.String(500), nullable=False)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Order(db.Model):
    __tablename__ = "order"
    id = db.Column(db.Integer, primary_key=True)
    consumer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    shipping_address = db.Column(db.Text, nullable=False)
    payment_gateway = db.Column(db.String(50), default="stripe")
    payment_tx_id = db.Column(db.String(128), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    product = db.relationship("Product", backref="orders")


class AuditLog(db.Model):
    __tablename__ = "audit_log"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    entity_type = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.String(50), nullable=False)
    details = db.Column(db.Text, default="{}")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship("User", backref="logs")


# --- Helpers ---

def save_image(image_file):
    upload_dir = app.config.get("UPLOAD_DIR", "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    ext = ".webp"
    safe_name = f"{int(datetime.utcnow().timestamp())}-{secrets.token_hex(4)}{ext}"
    filepath = os.path.join(upload_dir, safe_name)
    img = PILImage.open(image_file)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    if img.width > 1920:
        ratio = 1920 / img.width
        img = img.resize((1920, int(img.height * ratio)), PILImage.LANCZOS)
    img.save(filepath, "WEBP", quality=80)
    return f"/uploads/{safe_name}"


def anchor_hash(hash_value):
    rpc_url = os.environ.get("BLOCKCHAIN_RPC_URL", "")
    if not rpc_url:
        tx_id = f"simulated_tx_{int(datetime.utcnow().timestamp())}_{hash_value[:8]}"
        return tx_id
    return f"tx_{int(datetime.utcnow().timestamp())}_{hash_value[:8]}"


def verify_hash(hash_value, tx_id):
    rpc_url = os.environ.get("BLOCKCHAIN_RPC_URL", "")
    if not rpc_url:
        return "match"
    return "match"


def audit_log(action, entity_type, entity_id, details=None):
    log = AuditLog(
        user_id=flask_session.get("user_id"),
        action=action, entity_type=entity_type,
        entity_id=str(entity_id), details=json.dumps(details or {}),
    )
    db.session.add(log)
    db.session.commit()


# --- Context ---

@app.context_processor
def inject_user():
    user_id = flask_session.get("user_id")
    user = User.query.get(user_id) if user_id else None
    return {"current_user": user}


# --- Routes ---

@app.route("/")
def index():
    featured = Product.query.filter_by(status="approved").order_by(Product.created_at.desc()).limit(6).all()
    return render_template("index.html", featured=featured)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            flask_session["user_id"] = user.id
            flask_session["role"] = user.role
            flash("Welcome back!", "success")
            return redirect(url_for("index"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        name = request.form.get("name", "").strip()
        role = request.form.get("role", "consumer")
        if not email or not password or not name:
            flash("All fields are required.", "error")
            return render_template("register.html")
        if User.query.filter_by(email=email).first():
            flash("Email already registered.", "error")
            return render_template("register.html")
        user = User(email=email, name=name, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flask_session["user_id"] = user.id
        flask_session["role"] = user.role
        flash("Account created!", "success")
        return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/logout")
def logout():
    flask_session.clear()
    return redirect(url_for("index"))


@app.route("/marketplace")
def marketplace():
    category = request.args.get("category", "")
    q = request.args.get("q", "")
    query = Product.query.filter_by(status="approved")
    if category:
        query = query.filter_by(category=category)
    if q:
        query = query.filter(or_(Product.name.ilike(f"%{q}%"), Product.description.ilike(f"%{q}%"), Product.origin.ilike(f"%{q}%"), Product.product_code.ilike(f"%{q}%")))
    products = query.order_by(Product.created_at.desc()).all()
    categories = sorted(set(p.category for p in Product.query.filter_by(status="approved").all()))
    return render_template("marketplace.html", products=products, categories=categories, selected_category=category, search_query=q)


@app.route("/product/<code>")
def product_detail(code):
    product = Product.query.filter_by(product_code=code).first()
    if not product or product.status == "draft":
        flash("Product not found.", "error")
        return redirect(url_for("marketplace"))
    status = "not_found"
    if product.blockchain_tx_id:
        status = verify_hash(product.blockchain_hash, product.blockchain_tx_id)
    related = Product.query.filter(
        Product.category == product.category,
        Product.id != product.id,
        Product.status == "approved"
    ).order_by(Product.rating.desc()).limit(6).all()
    audit_log("product_queried", "product", product.id, {"product_code": code, "status": status})
    return render_template("product_detail.html", product=product, verify_status=status, related=related)


@app.route("/product/<code>/verify")
def verify_product(code):
    product = Product.query.filter_by(product_code=code).first()
    if not product:
        return jsonify({"ok": False, "error": "Not found"}), 404
    current_hash = product.compute_hash()
    onchain = verify_hash(product.blockchain_hash, product.blockchain_tx_id) if product.blockchain_tx_id else "not_found"
    if current_hash == product.blockchain_hash and onchain == "match":
        status = "verified"
    elif current_hash != product.blockchain_hash:
        status = "tampered"
    else:
        status = onchain
    return jsonify({"ok": True, "data": {"product_code": product.product_code, "current_hash": current_hash, "stored_hash": product.blockchain_hash, "status": status, "blockchain_tx_id": product.blockchain_tx_id}})


@app.route("/product/<code>/qr")
def product_qr(code):
    product = Product.query.filter_by(product_code=code).first()
    if not product:
        return "Not found", 404
    url = url_for("product_trace", code=code, _external=True)
    img = qrcode.make(url, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return app.response_class(buf.getvalue(), mimetype="image/png")


@app.route("/product/<code>/trace")
def product_trace(code):
    product = Product.query.filter_by(product_code=code).first()
    if not product or product.status == "draft":
        flash("Product not found.", "error")
        return redirect(url_for("marketplace"))
    status = "not_found"
    if product.blockchain_tx_id:
        status = verify_hash(product.blockchain_hash, product.blockchain_tx_id)
    logs = AuditLog.query.filter_by(entity_type="product", entity_id=product.id).order_by(AuditLog.created_at.desc()).limit(50).all()
    orders = Order.query.filter_by(product_id=product.id).order_by(Order.created_at.desc()).all()
    current_hash = product.compute_hash()
    tampered = current_hash != product.blockchain_hash
    audit_log("product_traced", "product", product.id, {"product_code": code, "status": status, "tampered": tampered})
    return render_template("trace.html", product=product, verify_status=status, logs=logs, orders=orders, current_hash=current_hash, tampered=tampered)


@app.route("/product/<code>/images", methods=["GET", "POST"])
def manage_product_images(code):
    if "user_id" not in flask_session:
        return redirect(url_for("login"))
    product = Product.query.filter_by(product_code=code).first()
    if not product:
        flash("Product not found.", "error")
        return redirect(url_for("marketplace"))
    if flask_session.get("role") != "admin" and product.artisan_id != flask_session["user_id"]:
        flash("You do not own this product.", "error")
        return redirect(url_for("index"))
    if request.method == "POST":
        delete_id = request.form.get("delete_image")
        if delete_id:
            img = ProductImage.query.get(int(delete_id))
            if img and img.product_id == product.id:
                db.session.delete(img)
                product.blockchain_hash = product.compute_hash()
                db.session.commit()
                flash("Image deleted.", "success")
            return redirect(url_for("manage_product_images", code=code))
        files = request.files.getlist("images")
        uploaded = 0
        for f in files:
            if f.filename:
                url = save_image(f)
                max_sort = db.session.query(db.func.max(ProductImage.sort_order)).filter_by(product_id=product.id).scalar() or -1
                db.session.add(ProductImage(product_id=product.id, url=url, sort_order=max_sort + 1))
                uploaded += 1
        if uploaded:
            product.blockchain_hash = product.compute_hash()
            db.session.commit()
            flash(f"{uploaded} image(s) uploaded.", "success")
        else:
            flash("No images selected.", "error")
        return redirect(url_for("manage_product_images", code=code))
    images = product.images.order_by(ProductImage.sort_order).all()
    return render_template("manage_images.html", product=product, images=images)


@app.route("/query", methods=["GET", "POST"])
def query_product():
    result = None
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        if code:
            product = Product.query.filter_by(product_code=code).first()
            if product and product.status != "draft":
                audit_log("product_queried_by_code", "product", product.id, {"product_code": code})
                return redirect(url_for("product_detail", code=code))
            result = f"No product found with code '{code}'"
        else:
            result = "Please enter a product code"
    return render_template("query.html", result=result)


@app.route("/products/file", methods=["GET", "POST"])
def file_product():
    if "user_id" not in flask_session or flask_session.get("role") != "artisan":
        flash("Only artisans can file products.", "error")
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            images = request.files.getlist("images")
            if not images or len(images) == 0:
                flash("At least one image is required.", "error")
                return render_template("file_product.html")
            last = Product.query.order_by(Product.id.desc()).first()
            seq = (last.id + 1) if last else 1
            product_code = f"HND-{seq:04d}"
            product = Product(
                product_code=product_code, artisan_id=flask_session["user_id"],
                name=request.form.get("name", ""), description=request.form.get("description", ""),
                materials=request.form.get("materials", ""), origin=request.form.get("origin", ""),
                category=request.form.get("category", ""), certifications=request.form.get("certifications", ""),
                length_cm=float(request.form.get("length", 0)), width_cm=float(request.form.get("width", 0)),
                height_cm=float(request.form.get("height", 0)), weight_g=float(request.form.get("weight", 0)),
                production_date=datetime.strptime(request.form.get("production_date", ""), "%Y-%m-%d").date(),
                price=float(request.form.get("price", 0)), quantity=int(request.form.get("quantity", 1)), status="approved",
            )
            db.session.add(product)
            db.session.flush()
            for i, img_file in enumerate(images[:3]):
                if img_file.filename:
                    url = save_image(img_file)
                    db.session.add(ProductImage(product_id=product.id, url=url, sort_order=i))
            db.session.flush()
            product.blockchain_hash = product.compute_hash()
            product.blockchain_tx_id = anchor_hash(product.blockchain_hash)
            db.session.commit()
            audit_log("product_filed", "product", product.id, {"product_code": product_code})
            flash(f"Product filed! Code: {product_code}", "success")
            return redirect(url_for("product_detail", code=product_code))
        except Exception as e:
            db.session.rollback()
            flash(f"Error: {str(e)}", "error")
    return render_template("file_product.html")


@app.route("/cart")
def cart():
    cart = flask_session.get("cart", {})
    items = []
    total = 0
    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            items.append({"product": product, "quantity": qty, "subtotal": product.price * qty})
            total += product.price * qty
    return render_template("cart.html", items=items, total=total)


@app.route("/cart/add/<int:product_id>", methods=["POST"])
def cart_add(product_id):
    product = Product.query.get_or_404(product_id)
    if product.status != "approved":
        flash("Product not available.", "error")
        return redirect(url_for("marketplace"))
    cart = flask_session.get("cart", {})
    pid = str(product_id)
    cart[pid] = cart.get(pid, 0) + 1
    flask_session["cart"] = cart
    flash(f"{product.name} added to cart.", "success")
    return redirect(request.referrer or url_for("marketplace"))


@app.route("/cart/buy/<int:product_id>", methods=["POST"])
def cart_buy_now(product_id):
    if "user_id" not in flask_session:
        flash("Please sign in to buy.", "error")
        return redirect(url_for("login"))
    product = Product.query.get_or_404(product_id)
    if product.status != "approved":
        flash("Product not available.", "error")
        return redirect(url_for("marketplace"))
    if product.artisan_id == flask_session["user_id"]:
        flash("Cannot purchase your own product.", "error")
        return redirect(url_for("product_detail", code=product.product_code))
    qty = int(request.form.get("quantity", 1))
    if product.quantity < qty:
        flash(f"Insufficient stock. Only {product.quantity} left.", "error")
        return redirect(url_for("product_detail", code=product.product_code))
    flask_session["cart"] = {str(product_id): qty}
    return redirect(url_for("checkout"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
def cart_remove(product_id):
    cart = flask_session.get("cart", {})
    cart.pop(str(product_id), None)
    flask_session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/cart/update/<int:product_id>", methods=["POST"])
def cart_update(product_id):
    qty = int(request.form.get("quantity", 0))
    cart = flask_session.get("cart", {})
    if qty <= 0:
        cart.pop(str(product_id), None)
    else:
        cart[str(product_id)] = qty
    flask_session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    if "user_id" not in flask_session:
        flash("Please sign in to checkout.", "error")
        return redirect(url_for("login"))
    cart = flask_session.get("cart", {})
    if not cart:
        return redirect(url_for("cart"))
    if request.method == "POST":
        address = request.form.get("shipping_address", "").strip()
        card_name = request.form.get("card_name", "").strip()
        card_number = request.form.get("card_number", "").strip()
        card_expiry = request.form.get("card_expiry", "").strip()
        card_cvc = request.form.get("card_cvc", "").strip()
        if not address:
            flash("Shipping address is required.", "error")
            return render_template("checkout.html", items=_checkout_items(cart), total=_checkout_total(cart), show_form=True)
        if not card_name or not card_number or not card_expiry or not card_cvc:
            flash("All payment fields are required.", "error")
            return render_template("checkout.html", items=_checkout_items(cart), total=_checkout_total(cart), show_form=True)
        if len(card_number.replace(" ", "")) < 13:
            flash("Invalid card number.", "error")
            return render_template("checkout.html", items=_checkout_items(cart), total=_checkout_total(cart), show_form=True)
        for pid, qty in cart.items():
            product = Product.query.get(int(pid))
            if not product or product.status != "approved":
                continue
            if product.quantity < qty:
                flash(f"Insufficient stock for {product.name}.", "error")
                return render_template("checkout.html", items=_checkout_items(cart), total=_checkout_total(cart), show_form=True)
            if product.artisan_id == flask_session["user_id"]:
                flash("Cannot purchase your own product.", "error")
                return render_template("checkout.html", items=_checkout_items(cart), total=_checkout_total(cart), show_form=True)
            product.quantity -= qty
            tx_id = f"sim_{card_number[-4:]}_{int(datetime.utcnow().timestamp())}"
            order = Order(consumer_id=flask_session["user_id"], product_id=product.id, quantity=qty,
                          total_price=product.price * qty, shipping_address=address, status="paid",
                          payment_gateway="stripe", payment_tx_id=tx_id)
            db.session.add(order)
            audit_log("order_placed", "order", order.id, {"product_id": product.id, "quantity": qty, "payment_tx": tx_id})
        flask_session["cart"] = {}
        db.session.commit()
        flash("Payment successful! Orders placed.", "success")
        return redirect(url_for("orders"))
    items = _checkout_items(cart)
    total = _checkout_total(cart)
    return render_template("checkout.html", items=items, total=total, show_form=True)


def _checkout_items(cart):
    items = []
    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            items.append({"product": product, "quantity": qty, "subtotal": product.price * qty})
    return items


def _checkout_total(cart):
    total = 0
    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            total += product.price * qty
    return total


@app.route("/orders")
def orders():
    if "user_id" not in flask_session:
        return redirect(url_for("login"))
    role = flask_session.get("role")
    uid = flask_session["user_id"]
    if role == "admin":
        orders_list = Order.query.order_by(Order.created_at.desc()).all()
    elif role == "artisan":
        orders_list = Order.query.join(Product).filter(Product.artisan_id == uid).order_by(Order.created_at.desc()).all()
    else:
        orders_list = Order.query.filter_by(consumer_id=uid).order_by(Order.created_at.desc()).all()
    return render_template("orders.html", orders=orders_list, role=role)


@app.route("/orders/<int:order_id>/status", methods=["POST"])
def update_order_status(order_id):
    if "user_id" not in flask_session:
        return redirect(url_for("login"))
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get("status", "")
    valid = ["confirmed", "shipped", "delivered", "completed", "cancelled", "refunded"]
    if new_status not in valid:
        flash("Invalid status.", "error")
        return redirect(url_for("orders"))
    role = flask_session.get("role")
    uid = flask_session["user_id"]
    product = order.product
    if role == "consumer" and order.consumer_id != uid:
        flash("Forbidden.", "error")
        return redirect(url_for("orders"))
    if role == "artisan" and product.artisan_id != uid:
        flash("Forbidden.", "error")
        return redirect(url_for("orders"))
    order.status = new_status
    db.session.commit()
    audit_log(f"order_{new_status}", "order", order.id, {"previous": order.status, "new": new_status})
    flash(f"Order updated to {new_status}.", "success")
    return redirect(url_for("orders"))


@app.route("/dashboard/artisan")
def artisan_dashboard():
    if flask_session.get("role") != "artisan":
        return redirect(url_for("index"))
    uid = flask_session["user_id"]
    my_products = Product.query.filter_by(artisan_id=uid).order_by(Product.created_at.desc()).all()
    my_orders = Order.query.join(Product).filter(Product.artisan_id == uid).order_by(Order.created_at.desc()).all()
    return render_template("artisan_dashboard.html", products=my_products, orders=my_orders)


@app.route("/dashboard/consumer")
def consumer_dashboard():
    if flask_session.get("role") != "consumer":
        return redirect(url_for("index"))
    uid = flask_session["user_id"]
    my_orders = Order.query.filter_by(consumer_id=uid).order_by(Order.created_at.desc()).all()
    return render_template("consumer_dashboard.html", orders=my_orders)


@app.route("/dashboard/admin")
def admin_dashboard():
    if flask_session.get("role") != "admin":
        return redirect(url_for("index"))
    users = User.query.order_by(User.created_at.desc()).all()
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    products = Product.query.order_by(Product.created_at.desc()).all()
    orders_list = Order.query.order_by(Order.created_at.desc()).limit(100).all()
    return render_template("admin_dashboard.html", users=users, logs=logs, products=products, orders=orders_list)


# --- API Routes (for JS) ---

@app.route("/api/products", methods=["GET"])
def api_products():
    products = Product.query.filter_by(status="approved").order_by(Product.created_at.desc()).all()
    data = []
    for p in products:
        d = {"id": p.id, "product_code": p.product_code, "name": p.name, "description": p.description,
             "price": p.price, "origin": p.origin, "category": p.category,
             "images": [{"id": img.id, "url": img.url} for img in p.images.order_by(ProductImage.sort_order).all()],
             "artisan": {"name": p.artisan.name}}
        data.append(d)
    return jsonify({"ok": True, "data": data})


@app.route("/api/products/<code>", methods=["GET"])
def api_product(code):
    p = Product.query.filter_by(product_code=code).first()
    if not p:
        return jsonify({"ok": False, "error": "Not found"}), 404
    d = {"id": p.id, "product_code": p.product_code, "name": p.name, "description": p.description,
         "materials": p.materials, "origin": p.origin, "category": p.category,
         "certifications": p.certifications, "length_cm": p.length_cm, "width_cm": p.width_cm,
         "height_cm": p.height_cm, "weight_g": p.weight_g, "price": p.price, "quantity": p.quantity,
         "status": p.status, "blockchain_tx_id": p.blockchain_tx_id, "blockchain_hash": p.blockchain_hash[:20],
         "production_date": p.production_date.isoformat() if p.production_date else "",
         "created_at": p.created_at.isoformat() if p.created_at else "",
         "images": [{"id": img.id, "url": img.url} for img in p.images.order_by(ProductImage.sort_order).all()],
         "artisan": {"name": p.artisan.name, "bio": p.artisan.bio}}
    return jsonify({"ok": True, "data": d})


@app.route("/api/orders", methods=["GET"])
def api_orders():
    if "user_id" not in flask_session:
        return jsonify({"ok": False, "error": "Unauthorized"}), 401
    role = flask_session.get("role")
    uid = flask_session["user_id"]
    if role == "admin":
        q = Order.query
    elif role == "artisan":
        q = Order.query.join(Product).filter(Product.artisan_id == uid)
    else:
        q = Order.query.filter_by(consumer_id=uid)
    orders_list = q.order_by(Order.created_at.desc()).all()
    data = [{"id": o.id, "consumer_id": o.consumer_id, "product_id": o.product_id,
             "quantity": o.quantity, "total_price": o.total_price, "status": o.status,
             "shipping_address": o.shipping_address, "created_at": o.created_at.isoformat() if o.created_at else "",
             "consumer": {"name": o.consumer.name, "email": o.consumer.email},
             "product": {"name": o.product.name, "product_code": o.product.product_code}}
            for o in orders_list]
    return jsonify({"ok": True, "data": data})


@app.route("/api/orders/<int:order_id>", methods=["PATCH"])
def api_update_order(order_id):
    if "user_id" not in flask_session:
        return jsonify({"ok": False, "error": "Unauthorized"}), 401
    data = request.get_json()
    if not data or "status" not in data:
        return jsonify({"ok": False, "error": "Status required"}), 400
    order = Order.query.get_or_404(order_id)
    product = order.product
    role = flask_session.get("role")
    uid = flask_session["user_id"]
    if role == "consumer" and order.consumer_id != uid:
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    if role == "artisan" and product.artisan_id != uid:
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    order.status = data["status"]
    db.session.commit()
    audit_log(f"order_{data['status']}", "order", order.id, {"previous": order.status, "new": data["status"]})
    return jsonify({"ok": True, "data": {"id": order.id, "status": order.status}})


@app.route("/api/admin/users", methods=["GET"])
def api_admin_users():
    if flask_session.get("role") != "admin":
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    users = User.query.order_by(User.created_at.desc()).all()
    data = [{"id": u.id, "email": u.email, "name": u.name, "role": u.role,
             "created_at": u.created_at.isoformat() if u.created_at else "",
             "product_count": Product.query.filter_by(artisan_id=u.id).count(),
             "order_count": Order.query.filter_by(consumer_id=u.id).count()}
            for u in users]
    return jsonify({"ok": True, "data": data})


@app.route("/api/admin/logs", methods=["GET"])
def api_admin_logs():
    if flask_session.get("role") != "admin":
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    data = [{"id": l.id, "action": l.action, "entity_type": l.entity_type, "entity_id": l.entity_id,
             "details": l.details, "created_at": l.created_at.isoformat() if l.created_at else "",
             "user": {"name": l.user.name, "email": l.user.email} if l.user else None}
            for l in logs]
    return jsonify({"ok": True, "data": data})


def _seed_products(artisan_id):
    """Seed the database with 8 sample handmade products and generated images."""
    import random
    products_data = [
        {"name": "Handcrafted Silver Pendant Necklace", "category": "jewelry", "materials": "Sterling Silver 925, Cubic Zirconia", "origin": "Milan, Italy", "description": "A modern sterling silver pendant necklace with a brilliant-cut cubic zirconia stone. Minimalist design suitable for everyday wear. Hypoallergenic and nickel-free.", "price": 78.00, "compare_at_price": 110.00, "rating": 4.7, "review_count": 53, "certifications": "Hallmarked 925", "length_cm": 45, "width_cm": 1.5, "height_cm": 0.5, "weight_g": 12, "production_date": date(2026, 2, 10)},
        {"name": "Hand-Carved Rosewood Sculpture", "category": "home decor", "materials": "Rosewood, Natural Lacquer", "origin": "Jaipur, India", "description": "An elegant rosewood sculpture hand-carved by master artisans. Abstract form showcases natural wood grain. Finished with clear natural lacquer.", "price": 195.00, "compare_at_price": 260.00, "rating": 4.8, "review_count": 31, "certifications": "Sustainable Wood", "length_cm": 20, "width_cm": 12, "height_cm": 35, "weight_g": 1200, "production_date": date(2026, 1, 5)},
        {"name": "Linen Blend Oversized Shirt", "category": "clothing", "materials": "Linen-Cotton Blend, Mother-of-Pearl Buttons", "origin": "Lisbon, Portugal", "description": "A relaxed oversized shirt from breathable linen-cotton blend. Classic collar, chest pocket, genuine mother-of-pearl buttons. Pre-washed for softness.", "price": 89.00, "compare_at_price": None, "rating": 4.5, "review_count": 67, "certifications": "OEKO-TEX", "length_cm": 75, "width_cm": 65, "height_cm": 2, "weight_g": 280, "production_date": date(2026, 3, 1)},
        {"name": "Solid Oak Writing Desk", "category": "furniture", "materials": "Solid European Oak, Matte Lacquer", "origin": "Stockholm, Sweden", "description": "A minimalist writing desk from solid European oak. Spacious work surface, cable management ports, tapered legs. Hand-assembled.", "price": 420.00, "compare_at_price": 550.00, "rating": 4.6, "review_count": 24, "certifications": "FSC Certified", "length_cm": 120, "width_cm": 60, "height_cm": 75, "weight_g": 22000, "production_date": date(2025, 12, 15)},
        {"name": "Japanese Kimono Silk Jewelry Box", "category": "jewelry", "materials": "Silk Brocade, Paulownia Wood, Brass Hardware", "origin": "Kyoto, Japan", "description": "A traditional Japanese jewelry box with authentic silk brocade exterior. Multiple compartments with velvet interior.", "price": 155.00, "compare_at_price": None, "rating": 4.9, "review_count": 42, "certifications": "Traditional Craft", "length_cm": 25, "width_cm": 18, "height_cm": 12, "weight_g": 850, "production_date": date(2026, 1, 20)},
        {"name": "Handblown Glass Decorative Vase", "category": "home decor", "materials": "Recycled Glass, 24k Gold Leaf", "origin": "Venice, Italy", "description": "A handblown glass vase with 24k gold leaf accents. Individually shaped by Murano master glassblowers. Creates beautiful light reflections.", "price": 95.00, "compare_at_price": 135.00, "rating": 4.4, "review_count": 19, "certifications": "Murano Glass", "length_cm": 15, "width_cm": 15, "height_cm": 28, "weight_g": 600, "production_date": date(2026, 2, 28)},
        {"name": "Bamboo Kitchen Utensil Set 5-Piece", "category": "kitchen", "materials": "Moso Bamboo, Food-Safe Oil", "origin": "Hangzhou, China", "description": "Complete kitchen utensil set from sustainable Moso bamboo. Includes spatula, slotted spoon, solid spoon, tongs, and turner. Naturally antimicrobial.", "price": 45.00, "compare_at_price": None, "rating": 4.7, "review_count": 88, "certifications": "Food Safe, Sustainable", "length_cm": 32, "width_cm": 8, "height_cm": 5, "weight_g": 350, "production_date": date(2026, 3, 10)},
        {"name": "Handcrafted Wooden Puzzle Set", "category": "toys", "materials": "Birch Plywood, Non-Toxic Paint", "origin": "Prague, Czech Republic", "description": "Three laser-cut wooden puzzles with geometric and nature-inspired designs. Precision-cut from sustainable birch plywood. Cotton drawstring bag included.", "price": 35.00, "compare_at_price": 50.00, "rating": 4.8, "review_count": 15, "certifications": "Non-Toxic, CE Certified", "length_cm": 20, "width_cm": 20, "height_cm": 3, "weight_g": 250, "production_date": date(2026, 4, 1)},
        {"name": "Handwoven Wool Scarf", "category": "textiles", "materials": "Merino Wool, Natural Dyes", "origin": "Cusco, Peru", "description": "A soft merino wool scarf handwoven on a traditional loom. Dyed with natural plant-based colors. Lightweight yet warm.", "price": 65.00, "compare_at_price": 85.00, "rating": 4.6, "review_count": 37, "certifications": "Fair Trade, Natural Dye", "length_cm": 160, "width_cm": 30, "height_cm": 0.5, "weight_g": 180, "production_date": date(2026, 2, 1)},
        {"name": "Handmade Ceramic Mug Set", "category": "ceramics", "materials": "Stoneware Clay, Reactive Glaze", "origin": "Kyoto, Japan", "description": "Set of four ceramic mugs individually thrown on a potter's wheel. Reactive glaze creates unique patterns on each mug. Microwave and dishwasher safe.", "price": 72.00, "compare_at_price": 95.00, "rating": 4.5, "review_count": 46, "certifications": "Lead-Free Glaze", "length_cm": 8, "width_cm": 8, "height_cm": 10, "weight_g": 350, "production_date": date(2026, 3, 15)},
        {"name": "Hand-Stitched Leather Wallet", "category": "leather", "materials": "Vegetable-Tanned Leather, Waxed Thread", "origin": "Florence, Italy", "description": "A minimalist leather wallet hand-stitched using traditional saddle stitching. Develops a rich patina over time. RFID blocking lining.", "price": 68.00, "compare_at_price": None, "rating": 4.7, "review_count": 59, "certifications": "Vegetable-Tanned Leather", "length_cm": 11, "width_cm": 1.5, "height_cm": 9, "weight_g": 60, "production_date": date(2026, 2, 20)},
        {"name": "Modern Wall Art Print", "category": "painting", "materials": "Archival Ink, Matte Paper 300gsm", "origin": "Portland, USA", "description": "A modern minimalist art print featuring an abstract geometric composition. Printed on archival-quality matte paper. Signed and numbered by the artist.", "price": 55.00, "compare_at_price": 75.00, "rating": 4.4, "review_count": 22, "certifications": "Archival Quality", "length_cm": 40, "width_cm": 0.1, "height_cm": 50, "weight_g": 150, "production_date": date(2026, 3, 1)},
    ]

    # Tag sets per product, per image slot (3 variants each, loremflickr tries in order)
    fallback_tags = [
        [["pendant"],["necklace,chain"],["pendant,necklace"]],
        [["sculpture,wood"],["wood,sculptor"],["carved,wood"]],
        [["shirt,collar"],["linen,shirt"],["shirt,wear"]],
        [["desk,wooden"],["desk,workspace"],["desk,study"]],
        [["jewelry,box"],["wooden,box"],["storage,box"]],
        [["vase,flower"],["glass,vase"],["vase,decorative"]],
        [["bamboo,kitchen,utensils,set"],["wooden,spoon,spatula,kitchen"],["bamboo,cooking,utensils,tools"]],
        [["puzzle,wooden"],["jigsaw,puzzle"],["wooden,toy"]],
        [["scarf,wool"],["fashion,scarf"],["wool,knitted"]],
        [["mug,coffee"],["ceramic,mug"],["mug,pottery"]],
        [["wallet,leather"],["leather,brown"],["leather,wallet"]],
        [["wall,art,canvas"],["abstract,painting"],["art,modern"]],
    ]

    upload_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), app.config.get("UPLOAD_DIR", "uploads"))
    os.makedirs(upload_dir, exist_ok=True)

    for i, pd in enumerate(products_data):
        code = f"HND-{i + 1:04d}"
        product = Product(
            product_code=code, artisan_id=artisan_id, status="approved",
            name=pd["name"], description=pd["description"],
            materials=pd["materials"], origin=pd["origin"],
            category=pd["category"], certifications=pd["certifications"],
            length_cm=pd["length_cm"], width_cm=pd["width_cm"],
            height_cm=pd["height_cm"], weight_g=pd["weight_g"],
            production_date=pd["production_date"],
            price=pd["price"], compare_at_price=pd.get("compare_at_price"),
            rating=pd.get("rating", 4.5), review_count=pd.get("review_count", 0),
            quantity=random.randint(3, 15),
        )
        db.session.add(product)
        db.session.flush()

        for j in range(3):
            safe_name = f"seed_{code.lower()}_{j}.webp"
            filepath = os.path.join(upload_dir, safe_name)

            if not os.path.exists(filepath) or os.path.getsize(filepath) < 2000:
                downloaded = False

                # 1) loremflickr first — tag-matched photos
                tag_set = fallback_tags[i] if i < len(fallback_tags) and j < len(fallback_tags[i]) else None
                if tag_set:
                    for v_idx, tag_str in enumerate(tag_set):
                        lock = (i * 1000) + (j * 100) + v_idx
                        try:
                            req = urllib.request.Request(f"https://loremflickr.com/800/800/{tag_str}?lock={lock}", headers={"User-Agent": "Mozilla/5.0"})
                            with urllib.request.urlopen(req, timeout=10) as resp:
                                PILImage.open(resp).convert("RGB").save(filepath, "WEBP", quality=85)
                                downloaded = True
                                break
                        except Exception:
                            continue

                # 2) picsum fallback (guaranteed unique per seed string)
                if not downloaded:
                    try:
                        seed_str = f"product-{code}-{j}"
                        req = urllib.request.Request(f"https://picsum.photos/seed/{seed_str}/800/800", headers={"User-Agent": "Mozilla/5.0"})
                        with urllib.request.urlopen(req, timeout=10) as resp:
                            PILImage.open(resp).convert("RGB").save(filepath, "WEBP", quality=85)
                            downloaded = True
                    except Exception:
                        pass

                if not downloaded:
                    PILImage.new("RGB", (800, 800), (180 + j * 30, 160 + j * 20, 140 + j * 10)).save(filepath, "WEBP", quality=85)
            url = f"/uploads/{safe_name}"
            db.session.add(ProductImage(product_id=product.id, url=url, sort_order=j))

        db.session.flush()
        product.blockchain_hash = product.compute_hash()
        product.blockchain_tx_id = f"simulated_seed_{code}_{product.blockchain_hash[:8]}"

    db.session.commit()
    print(f"  -> Seeded {len(products_data)} sample products with generated images")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(role="admin").first():
            admin = User(email="admin@example.com", name="Admin", role="admin")
            admin.set_password("admin123")
            db.session.add(admin)
            db.session.commit()
        # Create sample artisan for demo
        if not User.query.filter_by(role="artisan").first():
            artisan = User(email="artisan@example.com", name="Maria Weaver", role="artisan")
            artisan.set_password("artisan123")
            db.session.add(artisan)
            db.session.commit()
        # Create sample consumer for demo
        if not User.query.filter_by(role="consumer", email="buyer@example.com").first():
            buyer = User(email="buyer@example.com", name="John Collector", role="consumer")
            buyer.set_password("buyer123")
            db.session.add(buyer)
            db.session.commit()

        # Seed sample products if none exist
        if Product.query.count() == 0:
            artisan = User.query.filter_by(role="artisan").first()
            _seed_products(artisan.id)

    print("=" * 60)
    print("  ArtisanTrace - Traceability & Trading Platform")
    print("=" * 60)
    print("  -> http://localhost:5000")
    print()
    print("  Demo Accounts:")
    print("  " + "-" * 56)
    print("  | {:<10s} | {:<20s} | {:<12s} |".format("Role", "Email", "Password"))
    print("  |" + "-" * 12 + "|" + "-" * 22 + "|" + "-" * 14 + "|")
    print("  | {:<10s} | {:<20s} | {:<12s} |".format("Admin", "admin@example.com", "admin123"))
    print("  | {:<10s} | {:<20s} | {:<12s} |".format("Artisan", "artisan@example.com", "artisan123"))
    print("  | {:<10s} | {:<20s} | {:<12s} |".format("Buyer", "buyer@example.com", "buyer123"))
    print("  " + "-" * 56)
    print()
    print("=" * 60)
    app.run(debug=True, host="0.0.0.0", port=5000)
