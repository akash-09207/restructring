import json
from flask import Flask, render_template, redirect, flash, abort, url_for, request
from flask_bootstrap import Bootstrap5
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import Integer, String, Text, ForeignKey
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from flask_sqlalchemy import SQLAlchemy
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
from dotenv import load_dotenv
from time import time

load_dotenv(".env")

# Our Developer Emails
DEVELOPER_EMAILS = [
    email.strip().lower() 
    for email in os.environ.get("DEVELOPER_EMAILS", "").split(",") if email.strip()
]

from form import SignUpForm, LoginForm, UploadLabelForm, DevLoginForm
from ai_services import run_compliance_check

# ------ Defining Database ------ #
class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

# ------ User DataBase -------- #
class User(Base, UserMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String, unique=True)
    password: Mapped[str] = mapped_column(String)
    phone: Mapped[str] = mapped_column(String, unique=True)
    role: Mapped[str] = mapped_column(String) # 'supplier', 'officer', 'developer'

# -------- Scan & Compliance DataBase ------- #
class LabelScan(Base):
    __tablename__ = "label_scans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    
    supplier_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    officer_id: Mapped[int] = mapped_column(ForeignKey("users.id")) 
    
    product_name: Mapped[str] = mapped_column(String)
    brand: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)  # supplier/officer-declared category
    ai_category: Mapped[str] = mapped_column(String, nullable=True)  # CLIP-predicted category
    
    # --- Updated Image Columns --- #
    image_filename: Mapped[str] = mapped_column(String) # The Label
    product_image_filename: Mapped[str] = mapped_column(String) # The Overall Product
    result_image: Mapped[str] = mapped_column(String, nullable=True) # AI Output
    
    status: Mapped[str] = mapped_column(String, default="Pending Analysis")
    compliance_report: Mapped[str] = mapped_column(Text, nullable=True)
    
    supplier: Mapped["User"] = relationship(foreign_keys=[supplier_id])
    officer: Mapped["User"] = relationship(foreign_keys=[officer_id])

# ------ App Configuration ------ #
app = Flask(__name__)
Bootstrap5(app)
app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "fallback_secret_key")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///metrology.db"
db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# ----- Folders for Uploads ------- #
UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'scanned_labels')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

with app.app_context():
    db.create_all()

# ------ Role-Based Access Decorator ------ #
def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            if current_user.role not in roles:
                abort(403) # Forbidden access
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# ----- Authentication Routes ------- #
@app.route("/", methods=["GET"])
def home():
    if current_user.is_authenticated:
        if current_user.role == "supplier":
            return redirect(url_for("supplier_dashboard"))
        elif current_user.role == "officer":
            return redirect(url_for("officer_dashboard"))
        elif current_user.role == "developer":
            return redirect(url_for("developer_dashboard"))
    return render_template("index.html")

@app.route("/sign_up", methods=["GET", "POST"])
def sign_up():
    form = SignUpForm()
    if form.validate_on_submit():
        user_email = form.email.data.strip().lower()

        existing_user = db.session.execute(
            db.select(User).where((User.email == user_email) | (User.phone == form.phone.data))
        ).scalar()
        
        if existing_user:
            flash("Email or Phone No. already registered. Please log in.")
            return redirect(url_for("login"))
            
        hashed_password = generate_password_hash(form.password.data, method="pbkdf2:sha256", salt_length=8)
        
        # Override role: If email matches developer email, set role as 'developer'
        assigned_role = "developer" if user_email in DEVELOPER_EMAILS else form.role.data

        new_user = User(
            name=form.name.data,
            email=user_email,
            password=hashed_password,
            phone=form.phone.data,
            role=assigned_role
        )
        db.session.add(new_user)
        db.session.commit()
        login_user(new_user)
        return redirect(url_for("home"))
        
    return render_template("sign_up.html", form=form)

@app.route("/login", methods=["GET", "POST"])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = db.session.execute(db.select(User).where(User.email == form.email.data)).scalar()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            return redirect(url_for("home"))
        else:
            flash("Invalid email or password.")
            
    return render_template("login.html", form=form)

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("home"))

# ----- Supplier Routes ------- #
@app.route("/supplier/dashboard", methods=["GET"])
@role_required("supplier")
def supplier_dashboard():
    search_query = request.args.get("search", "")
    
    stmt = db.select(LabelScan).where(LabelScan.supplier_id == current_user.id)
    
    if search_query:
        stmt = stmt.where(LabelScan.product_name.ilike(f"%{search_query}%"))
        
    my_scans = db.session.execute(stmt).scalars().all()
    return render_template("supplier_dashboard.html", scans=my_scans, search_query=search_query)


# ----- Officer Routes ------- #
@app.route("/officer/dashboard")
@role_required("officer")
def officer_dashboard():
    search_query = request.args.get("search", "")
    stmt = db.select(LabelScan).where(LabelScan.officer_id == current_user.id)
    
    if search_query:
        stmt = stmt.where(LabelScan.product_name.ilike(f"%{search_query}%"))
        
    my_scans = db.session.execute(stmt).scalars().all()
    return render_template("officer_dashboard.html", scans=my_scans, search_query=search_query)

@app.route("/officer/upload", methods=["GET", "POST"])
@role_required("officer")
def officer_upload():
    form = UploadLabelForm()
    
    suppliers = db.session.execute(db.select(User).where(User.role == "supplier")).scalars().all()
    form.supplier_id.choices = [(s.id, f"{s.name} ({s.email})") for s in suppliers]
    
    if form.validate_on_submit():
        # Process Label Image
        label_file = form.label_image.data
        label_filename = secure_filename(label_file.filename)
        unique_label_name = f"label_{form.supplier_id.data}_{int(time())}_{label_filename}"
        label_file.save(os.path.join(UPLOAD_FOLDER, unique_label_name))

        # Process Product Image
        prod_file = form.product_image.data
        prod_filename = secure_filename(prod_file.filename)
        unique_prod_name = f"product_{form.supplier_id.data}_{int(time())}_{prod_filename}"
        prod_file.save(os.path.join(UPLOAD_FOLDER, unique_prod_name))

        # added both to database
        new_scan = LabelScan(
            supplier_id=form.supplier_id.data, 
            officer_id=current_user.id,
            product_name=form.product_name.data,
            brand=form.brand.data,
            category=form.category.data,
            image_filename=unique_label_name,
            product_image_filename=unique_prod_name 
        )
        db.session.add(new_scan)
        db.session.commit()

        # ----- Run AI pipeline: classify product photo, extract label   -----
        # ----- declarations, and match them against that category's     -----
        # ----- Legal Metrology standards.                                -----
        label_path = os.path.join(UPLOAD_FOLDER, unique_label_name)
        product_path = os.path.join(UPLOAD_FOLDER, unique_prod_name)

        report = run_compliance_check(product_path, label_path)
        new_scan.compliance_report = json.dumps(report)

        if report.get("classification", {}).get("ok"):
            new_scan.ai_category = report["classification"]["predicted_category"]

        match = report.get("match")
        if match:
            new_scan.status = match["overall_status"]  # "Compliant" / "Non-Compliant"
        else:
            new_scan.status = "Analysis Failed"

        db.session.commit()

        if new_scan.status == "Analysis Failed":
            flash("Images uploaded, but AI analysis could not complete. Check API keys/dependencies and re-run from the report page.")
        else:
            flash(f"Analysis complete — result: {new_scan.status}.")
        return redirect(url_for("view_scan", id=new_scan.id))
        
    return render_template("upload_label.html", form=form)


@app.route("/officer/scan/<int:id>")
@role_required("officer")
def view_scan(id):
    scan = db.session.get(LabelScan, id)
    if not scan or scan.officer_id != current_user.id:
        abort(404)

    report = json.loads(scan.compliance_report) if scan.compliance_report else None
    return render_template("view_scan.html", scan=scan, report=report)


@app.route("/officer/scan/<int:id>/rerun", methods=["POST"])
@role_required("officer")
def rerun_scan(id):
    scan = db.session.get(LabelScan, id)
    if not scan or scan.officer_id != current_user.id:
        abort(404)

    label_path = os.path.join(UPLOAD_FOLDER, scan.image_filename)
    product_path = os.path.join(UPLOAD_FOLDER, scan.product_image_filename)

    report = run_compliance_check(product_path, label_path)
    scan.compliance_report = json.dumps(report)

    if report.get("classification", {}).get("ok"):
        scan.ai_category = report["classification"]["predicted_category"]

    match = report.get("match")
    scan.status = match["overall_status"] if match else "Analysis Failed"

    db.session.commit()
    flash(f"Re-analysis complete — result: {scan.status}.")
    return redirect(url_for("view_scan", id=scan.id))

# ----- Developer / Admin Routes ------- #
@app.route("/developer/dashboard")
@role_required("developer")
def developer_dashboard():
    users = db.session.execute(db.select(User)).scalars().all()
    total_scans = db.session.query(LabelScan).count()
    return render_template("developer_dashboard.html", users=users, total_scans=total_scans)

@app.route("/delete_account", methods=["GET", "POST"])
@login_required
def delete_account():
    if request.method == "POST":
        user_to_delete = db.session.get(User, current_user.id)
        
        if user_to_delete.role == "supplier":
            scans_to_delete = db.session.execute(
                db.select(LabelScan).where(LabelScan.supplier_id == user_to_delete.id)
            ).scalars().all()
        elif user_to_delete.role == "officer":
            scans_to_delete = db.session.execute(
                db.select(LabelScan).where(LabelScan.officer_id == user_to_delete.id)
            ).scalars().all()
        else:
            scans_to_delete = []

        # Delete all associated image files for each scan
        for scan in scans_to_delete:
            for filename in [scan.image_filename, scan.product_image_filename, scan.result_image]:
                if filename:
                    filepath = os.path.join(UPLOAD_FOLDER, filename)
                    if os.path.exists(filepath):
                        os.remove(filepath)
            db.session.delete(scan)
                
        db.session.delete(user_to_delete)
        db.session.commit()
        
        logout_user()
        flash("Your account and all associated data have been permanently deleted.")
        return redirect(url_for("home"))
        
    return render_template("delete_account.html")

@app.route("/sih_hidden_gateway", methods=["GET", "POST"])
def hidden_dev_gateway():
    form = DevLoginForm()
    if form.validate_on_submit():
        if form.secret_pin.data != os.environ.get("DEV_PIN"):
            flash("Unauthorized access attempt flagged.")
            return redirect(url_for("home"))
            
        user_email = form.email.data.strip().lower()
        
        user = db.session.execute(db.select(User).where(User.email == user_email)).scalar()
        
        if user:
            if user.role == "developer" and check_password_hash(user.password, form.password.data):
                login_user(user)
                return redirect(url_for("developer_dashboard"))
            else:
                flash("Invalid developer credentials.")
        
        elif user_email in DEVELOPER_EMAILS:
            hashed_pw = generate_password_hash(form.password.data, method="pbkdf2:sha256", salt_length=8)
            new_dev = User(
                name="System Admin",
                email=user_email,
                password=hashed_pw,
                phone="0000000000", 
                role="developer"
            )
            db.session.add(new_dev)
            db.session.commit()
            login_user(new_dev)
            flash("Developer account created and logged in.")
            return redirect(url_for("developer_dashboard"))
        else:
            flash("Email not authorized for developer access.")
            
    return render_template("dev_gateway.html", form=form)

if __name__ == "__main__":
    app.run(debug=True)