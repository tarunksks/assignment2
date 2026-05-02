import re

from flask import Blueprint, current_app, jsonify, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from models import Admin, Opportunity, db

api_bp = Blueprint("api", __name__)

ALLOWED_CATEGORIES = {
    "Technology",
    "Business",
    "Design",
    "Marketing",
    "Data Science",
    "Other",
}
EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _payload():
    return request.get_json(silent=True) or request.form.to_dict() or {}


def _error(message, status=400):
    return jsonify({"status": "error", "message": message}), status


def _success(message, data=None, status=200):
    body = {"status": "success", "message": message}
    if data is not None:
        body["data"] = data
    return jsonify(body), status


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


@api_bp.route("/signup", methods=["POST"])
@api_bp.route("/api/signup", methods=["POST"])
def signup():
    data = _payload()
    full_name = (data.get("full_name") or data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or data.get("confirmPassword") or ""

    if not full_name or not email or not password or not confirm_password:
        return _error("All fields are required.")
    if not EMAIL_REGEX.match(email):
        return _error("Please enter a valid email address.")
    if len(password) < 8:
        return _error("Password must be at least 8 characters long.")
    if password != confirm_password:
        return _error("Password and confirm password do not match.")
    if Admin.query.filter_by(email=email).first():
        return _error("An account with this email already exists.", 409)

    admin = Admin(
        full_name=full_name,
        email=email,
        password_hash=generate_password_hash(password),
    )
    db.session.add(admin)
    db.session.commit()
    return _success("Account created successfully. Please log in.", status=201)


@api_bp.route("/login", methods=["POST"])
@api_bp.route("/api/login", methods=["POST"])
def login():
    data = _payload()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    remember_value = data.get("remember") or data.get("remember_me") or data.get("rememberMe")
    remember = str(remember_value).lower() in {"1", "true", "yes", "on"}

    if not email or not password:
        return _error("Email and password are required.")

    user = Admin.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return _error("Invalid email or password", 401)

    login_user(user, remember=remember)
    if remember:
        current_app.permanent_session_lifetime = current_app.config["PERMANENT_SESSION_LIFETIME"]
    return _success(
        "Login successful.",
        data={"admin": {"id": user.id, "full_name": user.full_name, "email": user.email}},
    )


@api_bp.route("/logout", methods=["POST"])
@api_bp.route("/api/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return _success("Logged out successfully.")


@api_bp.route("/forgot-password", methods=["POST"])
@api_bp.route("/api/forgot-password", methods=["POST"])
def forgot_password():
    data = _payload()
    email = (data.get("email") or "").strip().lower()
    generic_message = "If that email exists, a reset link has been generated."

    if not email:
        return _success(generic_message)

    user = Admin.query.filter_by(email=email).first()
    if user:
        token = _serializer().dumps(email, salt="reset-password")
        link = url_for("api.reset_password", token=token, _external=True)
        current_app.logger.warning("Password reset link for %s: %s", email, link)

    return _success(generic_message)


@api_bp.route("/reset-password/<token>", methods=["POST"])
@api_bp.route("/api/reset-password/<token>", methods=["POST"])
def reset_password(token):
    data = _payload()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or data.get("confirmPassword") or ""

    if len(password) < 8:
        return _error("Password must be at least 8 characters long.")
    if password != confirm_password:
        return _error("Password and confirm password do not match.")

    try:
        email = _serializer().loads(
            token,
            salt="reset-password",
            max_age=current_app.config["RESET_PASSWORD_MAX_AGE_SECONDS"],
        )
    except SignatureExpired:
        return _error("This reset link has expired.", 400)
    except BadSignature:
        return _error("This reset link is invalid.", 400)

    user = Admin.query.filter_by(email=email).first()
    if not user:
        return _error("Unable to reset password for this account.", 404)

    user.password_hash = generate_password_hash(password)
    db.session.commit()
    return _success("Password reset successful. You can now log in.")


def _validate_opportunity_data(data):
    required_fields = {
        "name": (data.get("name") or data.get("opportunity_name") or "").strip(),
        "duration": (data.get("duration") or "").strip(),
        "start_date": (data.get("start_date") or data.get("startDate") or "").strip(),
        "description": (data.get("description") or "").strip(),
        "skills": (data.get("skills") or data.get("skills_to_gain") or "").strip(),
        "category": (data.get("category") or "").strip(),
        "future_opportunities": (
            data.get("future_opportunities") or data.get("futureOpportunities") or ""
        ).strip(),
    }
    for key, value in required_fields.items():
        if not value:
            return None, f"{key} is required."
    if required_fields["category"] not in ALLOWED_CATEGORIES:
        return None, "Invalid category."

    max_applicants_raw = (data.get("max_applicants") or data.get("maxApplicants") or "").strip()
    max_applicants = None
    if max_applicants_raw:
        try:
            max_applicants = int(max_applicants_raw)
            if max_applicants < 1:
                return None, "max_applicants must be greater than zero."
        except ValueError:
            return None, "max_applicants must be a valid integer."

    normalized = {**required_fields, "max_applicants": max_applicants}
    return normalized, None


@api_bp.route("/opportunities", methods=["GET"])
@api_bp.route("/api/opportunities", methods=["GET"])
@login_required
def list_opportunities():
    opportunities = (
        Opportunity.query.filter_by(admin_id=current_user.id).order_by(Opportunity.id.desc()).all()
    )
    return _success(
        "Opportunities fetched successfully.",
        data=[opportunity.to_dict() for opportunity in opportunities],
    )


@api_bp.route("/opportunities", methods=["POST"])
@api_bp.route("/api/opportunities", methods=["POST"])
@login_required
def create_opportunity():
    data, err = _validate_opportunity_data(_payload())
    if err:
        return _error(err)

    opportunity = Opportunity(
        name=data["name"],
        duration=data["duration"],
        start_date=data["start_date"],
        description=data["description"],
        skills=data["skills"],
        category=data["category"],
        future_opportunities=data["future_opportunities"],
        max_applicants=data["max_applicants"],
        admin_id=current_user.id,
    )
    db.session.add(opportunity)
    db.session.commit()
    return _success("Opportunity created successfully.", data=opportunity.to_dict(), status=201)


def _owned_opportunity_or_404(opportunity_id):
    opportunity = Opportunity.query.filter_by(id=opportunity_id, admin_id=current_user.id).first()
    if not opportunity:
        return None
    return opportunity


@api_bp.route("/opportunities/<int:opportunity_id>", methods=["GET"])
@api_bp.route("/api/opportunities/<int:opportunity_id>", methods=["GET"])
@login_required
def get_opportunity(opportunity_id):
    opportunity = _owned_opportunity_or_404(opportunity_id)
    if not opportunity:
        return _error("Opportunity not found.", 404)
    return _success("Opportunity fetched successfully.", data=opportunity.to_dict())


@api_bp.route("/opportunities/<int:opportunity_id>", methods=["PUT", "POST"])
@api_bp.route("/api/opportunities/<int:opportunity_id>", methods=["PUT", "POST"])
@api_bp.route("/opportunities/<int:opportunity_id>/edit", methods=["POST"])
@api_bp.route("/api/opportunities/<int:opportunity_id>/edit", methods=["POST"])
@login_required
def update_opportunity(opportunity_id):
    opportunity = _owned_opportunity_or_404(opportunity_id)
    if not opportunity:
        return _error("Opportunity not found.", 404)

    data, err = _validate_opportunity_data(_payload())
    if err:
        return _error(err)

    opportunity.name = data["name"]
    opportunity.duration = data["duration"]
    opportunity.start_date = data["start_date"]
    opportunity.description = data["description"]
    opportunity.skills = data["skills"]
    opportunity.category = data["category"]
    opportunity.future_opportunities = data["future_opportunities"]
    opportunity.max_applicants = data["max_applicants"]
    db.session.commit()

    return _success("Opportunity updated successfully.", data=opportunity.to_dict())


@api_bp.route("/opportunities/<int:opportunity_id>", methods=["DELETE"])
@api_bp.route("/api/opportunities/<int:opportunity_id>", methods=["DELETE"])
@login_required
def delete_opportunity(opportunity_id):
    opportunity = _owned_opportunity_or_404(opportunity_id)
    if not opportunity:
        return _error("Opportunity not found.", 404)

    db.session.delete(opportunity)
    db.session.commit()
    return _success("Opportunity deleted successfully.")
