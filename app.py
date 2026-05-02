from flask import Flask, jsonify
from flask_login import LoginManager, current_user

from config import Config
from models import Admin, db
from routes import api_bp


def create_app():
    app = Flask(__name__, static_folder="sky", static_url_path="")
    app.config.from_object(Config)

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = "static"

    @login_manager.user_loader
    def load_user(user_id):
        return Admin.query.get(int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        return jsonify({"status": "error", "message": "Authentication required."}), 401

    app.register_blueprint(api_bp)

    @app.route("/")
    def root():
        return app.send_static_file("admin.html")

    @app.route("/health")
    def health():
        return jsonify({"status": "success", "authenticated": current_user.is_authenticated})

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
