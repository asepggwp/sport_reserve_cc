from flask import Blueprint, render_template

from app.utils import roles_required_page


front_office_bp = Blueprint("front_office", __name__, url_prefix="/fo")


@front_office_bp.route("/", methods=["GET"])
@roles_required_page("front_office")
def dashboard():
    return render_template("front_office/dashboard.html")
